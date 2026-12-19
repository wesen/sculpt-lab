#!/usr/bin/env python3
"""Walk one retained history window without polling the next tick. Source root."""
import argparse
import json
from pathlib import Path
import statistics
import sys

sys.path.insert(0, str(Path('repos/gems/experiments/workspace/studio').resolve()))
from deploy import exchange

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('guest')
socket = Path('../'+parser.parse_args().guest+'.operator')


def request(op, **fields):
    data, _ = exchange(socket, dict(op=op, id='pulse', **fields))
    assert 'error' not in data, data
    return data


before = request('inspect')
records = []
intervals = []
for _ in range(60):  # Pulse retains at most 60 entries.
    cursor = records[-1]['seq'] if records else 0
    row = request('call', method='next', args={'after':cursor})['value']
    if row['done']:
        break
    assert row['seq']>cursor
    if records:
        assert row['seq']==cursor+1, 'history gap'
        intervals.append(row['us']-records[-1]['us'])
    records.append(row)
after = request('inspect')
assert before['epoch']==after['epoch'] and before['version']==after['version']
assert intervals and min(intervals)>0
print(json.dumps(dict(epoch=after['epoch'], version=after['version'], records=records,
                      interval_count=len(intervals), min_us=min(intervals),
                      median_us=statistics.median(intervals), max_us=max(intervals),
                      elapsed_us=sum(intervals),
                      excess_us=sum(intervals)-len(intervals)*1000000), indent=2))
