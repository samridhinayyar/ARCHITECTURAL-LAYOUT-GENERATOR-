"""Secondary geometry ranker fitted to synthetic generated plans, never developer drawings.
Hard suite requirements are enforced by audit(), independently of this ranker.
"""
import json, math
from pathlib import Path
from functools import lru_cache
import numpy as np
ROOT=Path(__file__).resolve().parent
FEATURES=['bedroom_area_fit','balcony_area_fit','living_area_fit','circulation_efficiency','master_depth','compact_service_rooms']
def fit_area(a,lo,hi):
    return min(a/lo,1,hi/max(a,.01))
def area(s):
    pts=s['polygon']; return abs(sum(a['x']*b['y']-b['x']*a['y'] for a,b in zip(pts,pts[1:]+pts[:1])))/2e6
def mean(xs,default=1): return float(np.mean(xs)) if xs else default
def features(p):
    beds=[]; decks=[]; living=[]; circ=[]; master=[]; wet=[]
    for l in p['buildings'][0]['plan']['levels']:
        rooms=l['spaces']; residential=[s for s in rooms if s.get('unit_id')]
        if not any(s['kind']=='bedroom' for s in rooms): continue
        for s in residential:
            a=area(s); k=s['kind']
            if k=='bedroom':
                beds.append(fit_area(a,13,25))
                if s['name'].startswith('Master bedroom'):
                    yy=[q['y'] for q in s['polygon']]; all_y=[q['y'] for t in rooms for q in t['polygon']]; master.append((mean(yy)-min(all_y))/max(1,max(all_y)-min(all_y)))
            elif s.get('suite_role')=='balcony': decks.append(fit_area(a,5,10))
            elif k=='living': living.append(fit_area(a,20,55))
            elif k=='bathroom': wet.append(fit_area(a,3.5 if s.get('suite_role')=='ensuite' else 2.2,7 if s.get('suite_role')=='ensuite' else 5))
        indoor=[s for s in rooms if s['kind'] not in ('balcony','terrace','stairs','shaft','lift')]; total=sum(area(s) for s in indoor)
        circ.append(fit_area(sum(area(s) for s in indoor if s['kind']=='circulation')/max(total,.01),.08,.17))
    return np.array([mean(beds),mean(decks),mean(living),mean(circ),mean(master),mean(wet)])
def train(projects):
    X=np.array([features(p) for p in projects]); A=np.column_stack((np.ones(len(X)),X))
    # Explicit design preference proxy labels; not expert-rated or sale data.
    y=10+X@np.array([24,16,17,15,8,10]); penalty=np.eye(A.shape[1])*.001;penalty[0,0]=0
    w=np.linalg.solve(A.T@A+penalty,A.T@y)
    return {'model_type':'ridge_regression','feature_names':FEATURES,'training_examples':len(X),'training_data':'synthetic generated valid floor plans, heuristic quality labels','intercept':float(w[0]),'weights':w[1:].tolist(),'training_mae':float(np.mean(abs(A@w-y))),'not_real_plan_training':True}
@lru_cache(maxsize=1)
def model(): return json.loads((ROOT/'suite_quality_model.json').read_text())
def score(p):
    m=model(); return float(np.clip(m['intercept']+features(p)@m['weights'],0,100))
if __name__=='__main__':
    from layout_engine import PropertyRequest,generate,audit,PlanningError
    data=[]
    for typ,floors,units,width in [('villa',1,1,25000),('apartment',2,2,35000),('duplex',2,1,25000),('triplex',3,1,25000)]:
        for n in range(1,5):
            for v in range(10):
                try:
                    p=generate(PropertyRequest(property_type=typ,floors=floors,units_per_floor=units,plot_width_mm=width,bedrooms_per_unit=n),v)
                    if audit(p)['valid']: data.append(p)
                except PlanningError: pass
    m=train(data); (ROOT/'suite_quality_model.json').write_text(json.dumps(m,indent=2)+'\n'); print(m)
