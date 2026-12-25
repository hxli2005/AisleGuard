"""Small public-support planner. No access to a world, test or score."""
from .domain import assignments, fits, latest, available

def choose(c,s,depth=2,static=False):
    facts=latest(s)
    support=[dict(facts,**x) for x in assignments([k for k in c['fields'] if k not in facts])]
    plans=c['plans']
    def lower(w):
        return min((p['cost'] for p in plans.values() if fits(p,c['start'],c['deadline'],w)),
                   default=c['escalation'] or 0) if c['objective']=='regret' else 0
    def visit(known,worlds,t,budget,candidates,n):
        choices=[(p['cost']-min(lower(w) for w in worlds),0,k)
                 for k,p in plans.items() if fits(p,t,c['deadline'],known)]
        if c['escalation'] is not None:
            choices.append((c['escalation']-min(lower(w) for w in worlds),0,'escalate'))
        if n>0:
            for k in candidates:
                f=c['fields'][k]
                if k in known or f['fee']>budget:
                    continue
                branches=[visit(dict(known,**{k:b}),[w for w in worlds if w[k]==b],
                                t+(0 if static else f['delay']),budget-f['fee'],
                                [j for j in candidates if j!=k],n-1)[0] for b in (False,True)]
                choices.append((max(branches)+f['fee'],1,k))
        return min(choices,default=(float('inf'),0,None))
    return visit(facts,support,s['t'],s['budget'],available(c,s),min(depth,s['steps']-1))[2]
