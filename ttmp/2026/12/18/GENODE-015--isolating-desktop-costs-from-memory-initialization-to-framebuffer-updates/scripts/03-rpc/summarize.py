"""Convert serial observations to ticks per operation. No timestamp correction."""
import csv
from pathlib import Path
import sys

ticket = Path(__file__).resolve().parents[2]
raw = ticket / 'sources/local/rpc'


def read(tag, kernel, lines):
    by_operation = {}
    completed = False
    faults = None
    for line in lines:
        if 'RPC15 ' not in line:
            continue
        kind, *fields = line.split('RPC15 ', 1)[1].split()
        if kind == 'server':
            continue
        if kind == 'done':
            completed = True
            continue
        if kind == 'FAIL':
            raise ValueError(f'{tag} failed')
        values = {k: int(v) for k, v in (pair.split('=') for pair in fields)}
        if kind == 'faults':
            faults = values['count']
        elif kind == 'quota':
            by_operation.update(values)
        elif kind in ('map', 'ipc'):
            size = values.pop('bytes', None)
            prefix = f'b{size}_' if size else ''
            n = values.pop('n')
            if by_operation.setdefault('n', n) != n:
                raise ValueError(f'{tag} inconsistent counts')
            for key, value in values.items():
                by_operation[prefix + key] = round(value / n, 2)
            if size:
                if kernel.endswith('-fault') != (faults is not None):
                    raise ValueError(f'{tag} missing or unexpected pager counter')
                by_operation[prefix + 'pager_events'] = faults
                faults = None
    required = {'reader','empty','echo','repeat','fresh','released',
                'b4096_detach','b2097152_detach'}
    if not completed or not required <= by_operation.keys():
        raise ValueError(f'{tag} incomplete')
    return dict(run=tag, kernel=kernel, **by_operation)


def main():
    rows = []
    if sys.argv[1:]:
        for spec in sys.argv[1:]:
            kernel, tag = spec.split(':')
            lines = (raw / (tag+'.serial')).read_text().splitlines()
            rows.append(read(tag, kernel, lines))
    else:
        evidence = ticket / 'sources/03-rpc/observations.txt'
        for sample in evidence.read_text().strip().split('\n\n'):
            header, *lines = sample.splitlines()
            kernel, tag = header.split(':')
            rows.append(read(tag, kernel, lines))
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)


if __name__ == '__main__':
    main()
