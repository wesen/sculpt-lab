"""Check the saved launch series and bootstrap series, then report sample medians."""
from pathlib import Path
import json
from statistics import median
import sys
from PIL import Image

directory = Path(__file__).resolve().parents[1] / "sources"
groups = {}
for dataset in sys.argv[1:]:
    for line in (directory / (dataset + '.jsonl')).read_text().splitlines():
        row = json.loads(line)
        name = row['name']
        with Image.open(directory / 'screenshots' / (name + '.png')) as shot:
            assert list(shot.size) == row['size']
        low = row['last_negative_start']
        high = row['menu_by']
        if 'entry_pc' in row:
            assert row['detach_start'] <= row['detach_end'] < low
            low -= row['detach_end']
            high -= row['detach_start']
        assert 0 < low < high
        group = dataset + '/' + name.split('-')[-1]
        groups.setdefault(group, []).append((low,high))
for group, samples in groups.items():
    lower, upper = zip(*samples)
    print(f'{group:24} n={len(samples)} median [{median(lower):.3f}, {median(upper):.3f}] s',
          'first matches', *(f'{v:.3f}' for v in upper))
