"""Measure launch and storage-to-browser costs in local GENODE-010 captures."""
import argparse
import csv
import json
from collections import defaultdict
from contextlib import closing
from pathlib import Path
import re
import sqlite3
import sys

DATA = next(Path(__file__).resolve().parents[3].glob("17/GENODE-010--*/sources/local/serial"))


def delta(rows, column):
    values = [row[column] for row in rows]
    if len(values) < 2 or None in values or any(y < x for x, y in zip(values, values[1:])):
        return None
    return values[-1] - values[0]


def union(intervals, start, end):
    covered, cursor = 0, start
    for a, b in sorted(intervals):
        covered += max(0, min(b, end) - max(a, cursor))
        cursor = max(b, cursor)
    return covered


def transfers(db):
    active = {}
    seen = set()
    for us, line in db.execute("""select us,line from events where component='depot_rom'
                                   and instr(line,'PERF rom=') order by id"""):
        fields = dict(re.findall(r'(\w+)=(\w+)', line))
        key = int(fields['transfer'])
        if fields['rom'] == 'begin':
            if key in seen:
                raise ValueError("duplicate transfer ID")
            seen.add(key)
            active[key] = us, int(fields['bytes']), int(fields['capacity'])
        elif fields['rom'] == 'end':
            start, size, capacity = active.pop(key)
            if int(fields['copied']) != size or us <= start:
                raise ValueError("inconsistent ROM transfer")
            yield dict(transfer=key, start_us=start, end_us=us, size=size,
                       capacity=capacity, packets=int(fields['packets']),
                       seconds=(us-start)/1e6, mib_s=round(size*1e6/(us-start)/2**20, 2))
    if active:
        raise ValueError("unfinished ROM transfer")


def analyze(db):
    db.row_factory = sqlite3.Row
    conf = json.loads(db.execute("select settings from run").fetchone()[0])
    marks = dict(db.execute("select mark,min(us) from events where mark is not null group by mark"))
    start, end = marks.get('storage_scan'), marks.get('browser_start')
    frames = [marks.get(x) for x in ('browser_frame', 'folio_frame')]
    out = dict(cpus=conf['cpus'], image=Path(conf['image']).name,
               init_us=marks.get('init'), scan_us=start, browser_us=end,
               both_us=max(frames) if None not in frames else None)
    out['map_failures'], out['rom_flushes'] = db.execute("""
        select count(*) filter(where instr(line,'_alloc_and_map failed')),
        count(*) filter(where line like '%mapping cache full%-> depot_rom out of%')
        from events""").fetchone()
    if start is None or end is None:
        return out
    out['phase_us'] = end - start
    def samples(table):
        return list(db.execute(f"select * from {table} where us between ? and ? order by us",(start,end)))
    for table, cols in [('host', ('guest_s','system_s','user_s','majflt','minflt')),
                        ('pressure', ('cpu_us','backup_us'))]:
        rows = samples(table)
        if len(rows) < 2:
            continue
        out[table+'_from'], out[table+'_to'] = rows[0]['us'], rows[-1]['us']
        for col in cols:
            value = delta(rows, col)
            if value is not None:
                out[col] = round(value, 6)
    snapshots = defaultdict(dict)
    for r in samples('kvm'):
        snapshots[r['us']][r['cpu']] = r
    if len(snapshots) >= 2:
        devices = sorted(next(iter(snapshots.values())))
        if len(devices) == conf['cpus'] and all(sorted(s)==devices for s in snapshots.values()):
            out['kvm_from'], out['kvm_to'] = min(snapshots), max(snapshots)
            counts = []
            for cpu in devices:
                series = [s[cpu] for s in snapshots.values()]
                count = delta(series, 'exits')
                if count is not None:
                    out[cpu.split('/')[-1]+'_exits'] = count
                    counts.append(count)
            if len(counts) == len(devices) and sum(counts):
                out['exits'] = sum(counts)
                out['max_pct'] = round(max(counts)*100/sum(counts), 2)
    try:
        spans = list(transfers(db))
    except (KeyError, ValueError) as error:
        out['rom_error'] = str(error)
    else:
        if spans:
            out['rom_union_us'] = union([(s['start_us'],s['end_us']) for s in spans],start,end)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('runs', nargs='+')
    ap.add_argument('--transfers', action='store_true')
    args = ap.parse_args()
    rows = []
    for name in args.runs:
        path = DATA / (name + '.db')
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
            db.execute("begin")
            results = transfers(db) if args.transfers else [analyze(db)]
            rows.extend(dict(run=name, **r) for r in results)
    writer = csv.DictWriter(sys.stdout, fieldnames=list(dict.fromkeys(k for r in rows for k in r)),
                            lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)


if __name__ == '__main__':
    main()
