"""Reference-informed room-program calibration; no geometry generation here.

A small ridge-regression ranker is fitted to synthetic, explicitly labeled
room sequences. The labels encode design preferences, not measured developer
performance or a training corpus of real floor-plan drawings.
"""
from itertools import permutations
from functools import lru_cache
from pathlib import Path
import json
import numpy as np

ROOT=Path(__file__).resolve().parent
FEATURES=('bedroom_wall_pairs','living_entry','kitchen_entry','master_depth','bath_buffer_fraction','bedroom_wing_balance')

def features(left,right):
    wings=(left,right)
    pairs=sum(a[1]==b[1]=='bedroom' for seq in wings for a,b in zip(seq,seq[1:]))
    pos={name:i/max(1,len(seq)-1) for seq in wings for i,(name,_) in enumerate(seq)}
    beds=[(seq,i) for seq in wings for i,(_,k) in enumerate(seq) if k=='bedroom']
    buffered=sum(any(seq[j][1]=='bathroom' for j in (i-1,i+1) if 0<=j<len(seq)) for seq,i in beds)/max(1,len(beds))
    counts=[sum(k=='bedroom' for _,k in seq) for seq in wings]
    return np.array([pairs,1-pos['Living & dining'],1-pos['Kitchen'],pos['Bedroom 1'],buffered,1-abs(counts[0]-counts[1])/max(1,sum(counts))],dtype=float)

@lru_cache(maxsize=4)
def programs(n):
    # Preserve the existing room inventory and two-wing planning topology.
    a=[('Living & dining','living'),('Bedroom 1','bedroom')]
    b=[('Kitchen','kitchen'),('Bathroom','bathroom')]
    for i in range(2,n+1): (b if i%2==0 else a).append((f'Bedroom {i}','bedroom'))
    if n>=3: a.append(('Bathroom 2','bathroom'))
    return [(x,y) for x in permutations(a) for y in permutations(b)]

def target(x):
    # Expert-rule proxy labels; priorities are intentionally inspectable.
    # A shared bedroom wall is a penalty, not a universal ban.
    p,l,k,m,b,bal=x
    return 45-22*p+14*l+8*k+14*m+12*b+7*bal

def train():
    X=np.array([features(*p) for n in range(1,5) for p in programs(n)])
    y=np.array([target(x) for x in X]); A=np.column_stack((np.ones(len(X)),X))
    penalty=np.eye(A.shape[1])*.05; penalty[0,0]=0
    w=np.linalg.solve(A.T@A+penalty,A.T@y)
    return {'model_type':'ridge_regression','training_data':'synthetic room sequences with reference-informed heuristic labels','feature_names':list(FEATURES),'intercept':float(w[0]),'weights':w[1:].tolist(),'training_examples':len(X),'training_mae':float(np.mean(abs(A@w-y))),'not_real_plan_training':True}

@lru_cache(maxsize=1)
def model():
    return json.loads((ROOT/'planning_model.json').read_text())

def predict(x):
    m=model(); return float(m['intercept']+np.dot(m['weights'],x))

@lru_cache(maxsize=4)
def ranked(n):
    return sorted(programs(n),key=lambda p: predict(features(*p)),reverse=True)

def select_program(n,variant,unit=0):
    candidates=ranked(n)
    # Prefer the best-scoring sequences with the fewest unnecessary bedroom walls.
    fewest=min(features(*p)[0] for p in candidates)
    candidates=[p for p in candidates if features(*p)[0]==fewest]
    # Keep variety among privacy-compatible alternatives. Mirror by variant.
    left,right=candidates[(variant//2+unit)%min(8,len(candidates))]
    if (variant+unit)%2: left,right=right,left
    return list(left),list(right)

def assess(project):
    """Measure actual shared wall segments and daylight from the canonical model."""
    units=[]
    for level in project['buildings'][0]['plan']['levels']:
        rooms={s['id']:s for s in level['spaces']}; walls={w['id']:w for w in level['walls']}
        windows={sid for a in level['openings'] if a['kind']=='window' or a.get('glazed') for sid in walls[a['wall_id']]['space_ids']}
        for uid in sorted({s['unit_id'] for s in rooms.values() if s['unit_id']}):
            beds=[s for s in rooms.values() if s['unit_id']==uid and s['kind']=='bedroom']; ids={s['id'] for s in beds}
            if not beds: continue
            pairs=set()
            for w in walls.values():
                owners=sorted(ids.intersection(w['space_ids']))
                if len(owners)==2: pairs.add(tuple(owners))
            units.append({'unit_id':uid,'bedrooms':len(beds),'shared_bedroom_wall_pairs':len(pairs),'bedrooms_with_modeled_windows':len(ids & windows)})
    return {'units':units,'shared_bedroom_wall_pairs':sum(u['shared_bedroom_wall_pairs'] for u in units),'bedrooms':sum(u['bedrooms'] for u in units),'bedrooms_with_modeled_windows':sum(u['bedrooms_with_modeled_windows'] for u in units)}

if __name__=='__main__':
    (ROOT/'planning_model.json').write_text(json.dumps(train(),indent=2)+'\n')
