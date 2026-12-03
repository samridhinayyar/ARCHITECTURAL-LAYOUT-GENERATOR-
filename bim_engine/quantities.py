"""Local concept quantities; never a certified bill of quantities."""
from collections import defaultdict
import csv
import io
import math
from layout_engine import poly

METRICS = {
    'modeled_space_area_m2': 'm2',
    'wall_centerline_m': 'm',
    'wall_gross_volume_m3': 'm3',
    'opening_void_volume_m3': 'm3',
    'wall_net_volume_m3': 'm3',
    'door_count': 'count',
    'window_count': 'count',
    'furniture_count': 'count',
}
# Only independent quantities for estimates; do not price both gross and net walls.
RATE_KEYS = {'modeled_space_area_m2','wall_net_volume_m3','door_count','window_count'}


def takeoff(project):
    rows=[]
    totals=defaultdict(float)
    for building in project['buildings']:
        for level in building['plan']['levels']:
            walls={w['id']:w for w in level['walls'] if not w.get('railing')}
            length=gross=void=0.0
            for wall in walls.values():
                a,b=wall['start'],wall['end']
                n=math.hypot(b['x']-a['x'],b['y']-a['y'])/1000
                length+=n
                gross+=n*wall['thickness_mm']*wall['height_mm']/1e6
            for op in level['openings']:
                w=walls.get(op['wall_id'])
                if w is not None:
                    void+=op['width_mm']*op['height_mm']*w['thickness_mm']/1e9
            vals={
                'modeled_space_area_m2':sum(poly(s).area for s in level['spaces'])/1e6,
                'wall_centerline_m':length,'wall_gross_volume_m3':gross,
                'opening_void_volume_m3':void,'wall_net_volume_m3':max(0,gross-void),
                'door_count':sum(o['kind']=='door' for o in level['openings']),
                'window_count':sum(o['kind']=='window' for o in level['openings']),
                'furniture_count':len(level['objects']),
            }
            for k,v in vals.items(): totals[k]+=v
            rows.append({'building_id':building['id'],'level_id':level['id'],
                         'quantities':{k:round(v,4) for k,v in vals.items()}})
    return {'units':METRICS,'levels':rows,'totals':{k:round(totals[k],4) for k in METRICS},
            'limitations':['Modeled space area includes all modeled room polygons, not FAR or saleable area.',
                           'Wall quantities exclude railings and subtract modeled rectangular openings; wall junction overlap is not deducted.',
                           'No slabs, foundation, reinforcement, MEP, finishes, waste, taxes or labor inferred. Concept only.']}


def estimate(project, rates):
    if not isinstance(rates,dict) or not rates or set(rates)-RATE_KEYS:
        raise ValueError('Supply one or more supported rate keys: '+', '.join(sorted(RATE_KEYS)))
    quantities=takeoff(project)
    items=[]
    for key,rate in sorted(rates.items()):
        if isinstance(rate,bool) or not isinstance(rate,(int,float)) or not math.isfinite(rate) or not 0<=rate<=1e9:
            raise ValueError('Rates must be finite nonnegative numbers at most 1e9 INR.')
        qty=quantities['totals'][key]
        items.append({'item':key,'unit':METRICS[key],'quantity':qty,'rate_inr':rate,'amount_inr':round(qty*rate,2)})
    return {'currency':'INR','items':items,'subtotal_inr':round(sum(i['amount_inr'] for i in items),2),
            'limitations':quantities['limitations']+['User-supplied rates only. Partial estimate; avoid overlapping rate scopes.']}


def quantities_csv(project):
    result=takeoff(project)
    out=io.StringIO(); writer=csv.writer(out)
    writer.writerow(['building_id','level_id','item','unit','quantity'])
    def safe(s):
        s=str(s)
        return "'"+s if s.lstrip().startswith(('=','+','-','@')) or s.startswith(('\t','\r','\n')) else s
    for row in result['levels']:
        for k,v in row['quantities'].items():
            writer.writerow([safe(row['building_id']),safe(row['level_id']),k,METRICS[k],v])
    for k,v in result['totals'].items(): writer.writerow(['TOTAL','ALL',k,METRICS[k],v])
    for warning in result['limitations']: writer.writerow(['NOTE','',warning,'',''])
    return out.getvalue()
