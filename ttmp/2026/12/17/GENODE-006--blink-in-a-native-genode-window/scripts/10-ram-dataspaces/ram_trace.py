#!/usr/bin/env python3
"""Account page-rounded RAM dataspaces in an opt-in Genode RDS serial trace."""
import argparse
from collections import Counter
from dataclasses import dataclass, field
import json
from pathlib import Path
import re

SUBJECTS = {
    "browser", "panel", "renderer", "content_browser", "content_renderer",
    "html_alpha", "html_beta", "depot_rom",
    "js_bus", "js_store", "js_monitor", "js_notices", "js_console",
}
# Core prints unprefixed lines. A child printing similar text has a LOG prefix.
EVENT = re.compile(r"RDS (\w+) ([0-9]+) (open|alloc|free|close) ([0-9]+)", re.ASCII)
REPORT = re.compile(r"\[init -> runtime -> leitzentrale -> manager\] duo (\w+) bytes=([0-9]+) caps=[0-9]+")
POOL = 512 << 20


@dataclass
class Session:
    name: str
    generation: int
    start: int
    seq: int = 0
    end: int | None = None
    live: int = 0
    peak: int = 0
    allocated: Counter = field(default_factory=Counter)
    freed: Counter = field(default_factory=Counter)
    first: dict = field(default_factory=dict)
    last: dict = field(default_factory=dict)
    report: dict | None = None

    def observe(self, line, seq, action, size):
        if seq != self.seq + 1:
            raise ValueError(f"line {line}: {self.name} expected sequence {self.seq + 1}, got {seq}")
        self.seq = seq
        if action in ("open", "close"):
            if size or self.live:
                raise ValueError(f"line {line}: inconsistent {action} accounting for {self.name}")
            if action == "close":
                self.end = line
            return
        if not size or size % 4096:
            raise ValueError(f"line {line}: invalid x86-64 page-rounded size")
        if action == "alloc":
            self.allocated[size] += 1
            self.live += size
            self.peak = max(self.peak, self.live)
        else:
            if self.freed[size] == self.allocated[size]:
                raise ValueError(f"line {line}: unmatched {self.name} free of {size} bytes")
            self.freed[size] += 1
            self.live -= size
        self.first.setdefault(size, line)
        self.last[size] = line

    def summary(self):
        rows = []
        for size in self.allocated:
            n = self.allocated[size] - self.freed[size]
            rows.append(dict(size=size, allocated=self.allocated[size], freed=self.freed[size],
                             live=n, bytes=n * size, first=self.first[size], last=self.last[size]))
        rows.sort(key=lambda r: (r["bytes"], r["size"]), reverse=True)
        big = (self.allocated[POOL] - self.freed[POOL]) * POOL
        return dict(pd=self.name, generation=self.generation, start=self.start, end=self.end,
                    sequence=self.seq, live_bytes=self.live, peak_bytes=self.peak,
                    live_512_mib_bytes=big, other_live_bytes=self.live - big,
                    latest_report=self.report, sizes=rows)


def parse(lines, *, through=None, at_line=None):
    sessions, active, counts = [], {}, Counter()
    number = 0
    for number, raw in enumerate(lines, 1):
        line = raw.rstrip("\r\n")
        if through is not None and through in line:
            break
        if line.startswith("RDS "):
            event = EVENT.fullmatch(line)
            if not event or event[1] not in SUBJECTS:
                raise ValueError(f"line {number}: malformed or unknown RDS event")
            name, seq, action, size = event.groups()
            if action == "open":
                if name in active:
                    raise ValueError(f"line {number}: overlapping {name} sessions")
                counts[name] += 1
                active[name] = Session(name, counts[name], number)
                sessions.append(active[name])
            if name not in active:
                raise ValueError(f"line {number}: missing open for {name}")
            active[name].observe(number, int(seq), action, int(size))
            if action == "close":
                del active[name]
        elif (report := REPORT.fullmatch(line)) and report[1] in active:
            session = active[report[1]]
            used = int(report[2])
            session.report = dict(line=number, used_bytes=used, live_at_report=session.live,
                                  difference=used - session.live)
        if number == at_line:
            break
    else:
        if through is not None or at_line is not None:
            raise ValueError("Requested trace boundary was not found")
    if not sessions:
        raise ValueError("No core RDS events in this trace interval")
    return [s.summary() for s in sessions]


def display(item, summary):
    print(f"{item['pd']} #{item['generation']} lines {item['start']}..{item['end'] or 'active'}"
          f" live={item['live_bytes']} peak={item['peak_bytes']}"
          f" size_512MiB={item['live_512_mib_bytes']} other={item['other_live_bytes']}")
    if (r := item["latest_report"]) is not None:
        print(f"  async report line {r['line']} used={r['used_bytes']} live={r['live_at_report']}"
              f" difference={r['difference']}")
    if summary:
        return
    print("       size   alloc    free    live   live_bytes   first    last")
    for r in item["sizes"]:
        print(f"{r['size']:11} {r['allocated']:7} {r['freed']:7} {r['live']:7}"
              f" {r['bytes']:12} {r['first']:7} {r['last']:7}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    boundary = parser.add_mutually_exclusive_group()
    boundary.add_argument("--through", help="stop before the first line containing this literal")
    boundary.add_argument("--at-line", type=int, help="include this LF-delimited line, counting from 1")
    parser.add_argument("--pd", choices=sorted(SUBJECTS), action="append", help="repeat to select subjects")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true")
    output.add_argument("--summary", action="store_true", help="omit per-size table")
    args = parser.parse_args()
    try:
        # QEMU can emit CR CR LF. Keep physical LF numbers consistent with grep -n.
        with args.log.open(encoding="utf-8", errors="replace", newline="\n") as lines:
            result = parse(lines, through=args.through, at_line=args.at_line)
        if args.pd:
            result = [s for s in result if s["pd"] in args.pd]
            if set(args.pd) - {s["pd"] for s in result}:
                raise ValueError("Requested PD was not observed")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        for item in result:
            display(item, args.summary)


if __name__ == "__main__":
    main()
