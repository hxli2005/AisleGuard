"""Private simulator. Only serialised c,s cross the policy boundary."""
from copy import deepcopy
from .domain import available, latest, fits

def initial(c):
    return dict(t=c['start'],spent=0,budget=c['budget'],steps=c['steps'],counts={},evidence=[],terminal=None)

def apply(c,s,action,world):
    out=deepcopy(s)
    out['steps']-=1
    if action in available(c,s):
        f=c['fields'][action]
        out['t']+=f['delay']
        out['budget']-=f['fee']
        out['spent']+=f['fee']
        out['counts'][action]=s['counts'].get(action,0)+1
        out['evidence'].append(dict(id='E'+str(len(out['evidence'])+1),key=action,value=world[action],
            source=f['source'],as_of=s['t'],received_at=out['t'],valid=True))
    elif action in c['plans'] and fits(c['plans'][action],s['t'],c['deadline'],latest(s)):
        p=c['plans'][action]
        out['t']+=p['duration']
        out['spent']+=p['cost']
        out['terminal']='completed'
    else:
        out['terminal']='rejected'
    return out
