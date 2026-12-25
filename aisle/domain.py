"""Public contracts. Everything here is safe for a policy to see."""
from itertools import product
from hashlib import sha256
import json

def dump(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)

def digest(value):
    return sha256(dump(value).encode()).hexdigest()

def field(label, fee=1, delay=1, limit=1, source='WMS', **changes):
    return dict(label=label,fee=fee,delay=delay,limit=limit,source=source,**changes)

def plan(label, duration, cost, **needs):
    return dict(label=label,duration=duration,cost=cost,needs=needs)

def gold(deadline=10,fee=1,objective='regret'):
    return dict(title='自动线与人工兜底',deadline=deadline,objective=objective,start=0,
                budget=fee*2,steps=3,known={},windows=[],escalation=None,waits=[],
                fields={'X':field('可用库存充足',fee),'Y':field('自动工位可用',fee,source='WCS')},
                plans={'auto':plan('自动线',6,0,X=True,Y=True),'manual':plan('人工兜底',8,10)})

def fits(p,t,deadline,facts):
    return t+p['duration']<=deadline and all(facts.get(k)==b for k,b in p['needs'].items())

def assignments(keys):
    for values in product([False,True],repeat=len(keys)):
        yield dict(zip(keys,values))

def latest(state):
    return {e['key']:e['value'] for e in state['evidence'] if e['valid']}

def available(c,s):
    if s['steps']<=1:
        return []
    return [k for k,f in c['fields'].items() if f['fee']<=s['budget']
            and s['counts'].get(k,0)<f['limit'] and s['t']+f['delay']<=c['deadline']]
