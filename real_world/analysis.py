"""Concept-stage metrics and checks. No statutory or engineering certification."""
from datetime import date, datetime, timezone
import math
from shapely.geometry import box
from shapely.ops import unary_union
from layout_engine import poly, opening_line

SOURCES = {
    'Haryana municipal': 'https://obpas.ulbharyana.gov.in/',
    'HSVP': 'https://obpas.hsvphry.org.in/',
    'Delhi DDA': 'https://dda.gov.in/building-laws',
    'Rajasthan UDH': 'https://www.udh.rajasthan.gov.in/content/raj/udh/udh-department/en/building-bye-laws0.html',
}

def number(value, name, lo=0, hi=1e12):
    if isinstance(value,bool) or not isinstance(value,(float,int)) or not math.isfinite(value) or not lo<=value<=hi:
        raise ValueError(f'{name} must be a finite number between {lo} and {hi}')
    return float(value)

def levels(project):
    return [l for b in project['buildings'] for l in b['plan']['levels']]

def metrics(project):
    r=project['request']; site=r['plot_width_mm']*r['plot_depth_mm']/1e6
    floor_rows=[]
    for l in levels(project):
        shapes=[poly(s) for s in l['spaces'] if s['kind'] not in ('balcony','terrace','shaft')]
        footprint=unary_union(shapes).area/1e6
        floor_rows.append({'level':l['id'],'enclosed_nominal_area_m2':round(footprint,4),'bedrooms':sum(s['kind']=='bedroom' for s in l['spaces'])})
    envelope=unary_union([poly(s) for s in project['site_areas'] if s['kind']=='building'])
    total=sum(l['enclosed_nominal_area_m2'] for l in floor_rows)
    return {'plot_m2':site,'planning_envelope_m2':envelope.area/1e6,'nominal_enclosed_floor_area_m2':total,
            'envelope_coverage_percent':100*envelope.area/1e6/site,'nominal_floor_area_ratio':total/site,
            'modeled_height_m':max(l['elevation_mm']+max([s['ceiling_height_mm'] for s in l['spaces']]+[0]) for l in levels(project))/1000,
            'modeled_open_parking':sum(s['kind']=='parking' for s in project['site_areas']),'levels':floor_rows,
            'limitations':['Centerline room polygons; not statutory FAR, coverage, carpet or saleable area. Roof, parapets, slabs, exemptions and other rules not modeled.']}

def regulations(project, profile=None):
    m=metrics(project); profile=profile or {}
    if not isinstance(profile,dict): raise ValueError('profile must be an object')
    checks=[]; r=project['request']; w=r['plot_width_mm']; d=r['plot_depth_mm']
    def check(name,value,limit,ok): checks.append({'check':name,'value':value,'limit':limit,'status':'within_supplied_limit' if ok else 'exceeds_supplied_limit'})
    if 'max_nominal_far' in profile:
        v=number(profile['max_nominal_far'],'max_nominal_far',0,100); check('nominal FAR proxy',m['nominal_floor_area_ratio'],v,m['nominal_floor_area_ratio']<=v)
    if 'max_envelope_coverage_percent' in profile:
        v=number(profile['max_envelope_coverage_percent'],'coverage',0,100); check('envelope coverage proxy',m['envelope_coverage_percent'],v,m['envelope_coverage_percent']<=v)
    if 'max_modeled_height_m' in profile:
        v=number(profile['max_modeled_height_m'],'height',0,1000); check('modeled height proxy',m['modeled_height_m'],v,m['modeled_height_m']<=v)
    if 'setbacks_mm' in profile:
        s=profile['setbacks_mm']; a,b,c,e=[number(s.get(k),k,0,120000) for k in ('left','front','right','rear')]
        fits=a+c<w and b+e<d and all(box(a,b,w-c,d-e).covers(poly(x)) for x in project['site_areas'] if x['kind']=='building')
        check('rectangular envelope setbacks',fits,s,fits)
    if 'minimum_open_parking' in profile:
        v=number(profile['minimum_open_parking'],'minimum_open_parking',0,1000); check('modeled open parking count',m['modeled_open_parking'],v,m['modeled_open_parking']>=v)
    return {'status':'requires_authority_review','profile_provenance':{k:profile.get(k) for k in ('authority','source_url','effective_date','road_width_mm')},'checks':checks,'metrics':m,'official_sources':SOURCES,
            'unverified':['Applicable jurisdiction and plot zoning','Statutory FAR and exclusions','Road width applicability','Fire and access requirements','Stilt/basement parking','Structural approval'], 'limitations':['Supplied limits are not verified legal rules. Front is the model y=0 edge. No automatic approval.']}

def coordination(project):
    rows=[]; ls=levels(project)
    for l in ls:
        cores=[{'name':s['name'],'kind':s['kind'],'bounds_mm':list(poly(s).bounds)} for s in l['spaces'] if s['kind'] in ('stairs','lift','shaft')]
        wet=[s for s in l['spaces'] if s['kind'] in ('bathroom','kitchen','utility')]
        rows.append({'level':l['id'],'core_allowances':cores,'wet_rooms':[{'name':s['name'],'bounds_mm':list(poly(s).bounds)} for s in wet]})
    stack=[]
    for low,high in zip(ls,ls[1:]):
        lower=[poly(s) for s in low['spaces'] if s['kind'] in ('bathroom','kitchen','utility')]
        for s in high['spaces']:
            if s['kind'] in ('bathroom','kitchen','utility'):
                g=poly(s); share=g.intersection(unary_union(lower)).area/g.area if lower else 0
                stack.append({'level':high['id'],'room':s['name'],'vertical_wet_area_overlap_fraction':round(share,4)})
    return {'levels':rows,'wet_stack_review':stack,'limitations':['Spatial core and wet-zone coordination only. No beams, columns, load analysis, pipe sizing/routing, wiring, HVAC, fire design or MEP clash certification.']}

def daylight_proxy(project):
    rows=[]
    for l in levels(project):
        walls={w['id']:w for w in l['walls']}
        for s in l['spaces']:
            if s['kind'] not in ('bedroom','living','kitchen'): continue
            glazing=sum(o['width_mm']*o['height_mm'] for o in l['openings'] if (o['kind']=='window' or o.get('glazed')) and s['id'] in walls[o['wall_id']]['space_ids'])/1e6
            area=poly(s).area/1e6
            rows.append({'level':l['id'],'room':s['name'],'nominal_glazed_opening_m2':round(glazing,4),'room_area_m2':round(area,4),'opening_to_floor_ratio':round(glazing/area,4)})
    return {'rooms':rows,'limitations':['Opening-area proxy only. No sunlight, daylight factor, ventilation rate, solar shading, weather, energy or compliance simulation.']}

def feasibility(project, inputs):
    if not isinstance(inputs,dict): raise ValueError('inputs must be an object')
    sale=number(inputs.get('saleable_area_m2'),'saleable_area_m2'); rate=number(inputs.get('sale_rate_inr_m2'),'sale_rate_inr_m2')
    land=number(inputs.get('land_cost_inr'),'land_cost_inr'); construction=number(inputs.get('construction_cost_inr'),'construction_cost_inr'); other=number(inputs.get('other_cost_inr'),'other_cost_inr')
    revenue=sale*rate; cost=land+construction+other
    return {'revenue_inr':round(revenue,2),'total_cost_inr':round(cost,2),'profit_inr':round(revenue-cost,2),'roi_percent':round(100*(revenue-cost)/cost,4) if cost else None,'break_even_rate_inr_m2':round(cost/sale,2) if sale else None,
            'modeled_unit_mix':{str(project['request']['bedrooms_per_unit'])+' BHK':sum(u['kind']=='residence' for b in project['buildings'] for u in b['units'] if u.get('level_id'))},'limitations':['User-supplied area and rates; no market database or RERA saleable area verification. Unit mix counts modeled residence-level records, not unique homes. No cash-flow timing, debt, tax or financing unless included in other costs.']}
