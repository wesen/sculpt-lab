#!/usr/bin/env python3
"""Inspect an active Pulse and Web on the GENODE-040 guest from the source root."""
import argparse
import json
import re
import sys
from http.client import HTTPConnection
from pathlib import Path

sys.path.insert(0, str(Path('repos/gems/experiments/workspace/studio').resolve()))
from deploy import exchange

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('guest')
args = parser.parse_args()
socket = Path('../'+args.guest+'.operator')


def ask(op, id='pulse', **fields):
    reply, _ = exchange(socket, dict(op=op, id=id, **fields))
    print(op, id, json.dumps({k:v for k,v in reply.items() if k!='report'}))
    return reply


def get(path, status=200):
    # Match the Studio operator timeout for this development VM.
    client = HTTPConnection('127.0.0.1', 8082, timeout=30)
    try:
        client.request('GET', path)
        response = client.getresponse()
        body = json.loads(response.read())
        print('GET', path, response.status, json.dumps(body))
        assert response.status == status
        return body
    finally:
        client.close()


pulse = ask('inspect')
assert pulse['state']=='ready' and not pulse['network'] and not pulse['window']
assert not pulse['imports'] and pulse['database']=='none'
assert ask('discover', 'web')['pulse.next']==pulse['exports']['next']
children = {name:int(n) for name,n in re.findall(r'\+ child (\w+)\s*\|[^\n]*?\bid: (\d+)', pulse['report'])}
print('init child identifiers', children)
assert children['web']!=children['pulse'] and 'pulse_ui' not in children
assert ask('call', method='next', args={'after':'0'}).get('error')=='argument type'
first = ask('call', method='next', args={'after':0})['value']
assert not first['done']
summary = get('/')
assert summary['id']=='web' and set(summary['state'])=={'tasks','notebook'}
get('/unregistered', 404)
before = ask('profile')
samples = get('/samples')['samples']
after = ask('profile')
assert after['completed']-before['completed']==3
assert len(samples)==3 and all(not row['done'] for row in samples)
assert samples[0]['seq']>=first['seq']
intervals = []
for a,b in zip(samples, samples[1:]):
    assert b['seq']>a['seq'] and b['us']>a['us']
    intervals.append(b['us']-a['us'])
print('Intervals (us)', intervals, 'Broker time for three calls (us)', after['totalUs']-before['totalUs'])
print('PASS guest Pulse child, record grant, application summary, exact routes and three pulls')
