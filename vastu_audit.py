"""Transparent, optional eight-sector traditional preference audit. Not a compliance certificate."""
import math
from shapely.geometry import box
from layout_engine import poly, opening_line

DIRECTIONS=('N','NE','E','SE','S','SW','W','NW')
# A deliberately simplified, configurable-in-code convention, not a universal Vastu standard.
RULES={
 'kitchen':('Kitchen / Agni',('SE',),('NW',),'Locate the kitchen toward the south-east where practicable; north-west is an alternative in this profile.'),
 'master':('Master bedroom / Nairrutya',('SW',),('S','W'),'Consider a south-west master suite; retain safe access, daylight and private facilities.'),
 'bedroom':('Other bedroom',('NW','W'),('S','SW','N'),'Consider west or north-west sleeping space; evaluate occupant needs.'),
 'living':('Living / dining / lounge',('N','NE','E'),('NW','W'),'Consider north or east social areas; maintain useful daylight and circulation.'),
 'bathroom':('Bathroom / WC / powder',('W','NW'),('S','SE'),'Consider west or north-west wet areas; verify drainage and ventilation independently.'),
 'puja':('Puja / Ishanya',('NE',),('N','E'),'Consider a north-east prayer space; never claim an unmodeled room exists.'),
 'stairs':('Staircase',('S','SW','W'),('SE','NW'),'Consider south or west stairs, subject to egress and structural requirements.'),
 'entrance':('Entrance position',('N','NE','E'),('NW','SE'),'Review entrance placement and approach; this is a position check, not door-facing or pada analysis.'),
}
SOURCES=[
 'https://www.aparnaenterprisesltd.com/blog/vastu/vastu-for-flats-apartments/',
 'https://www.kusharchitects.com/blog/vastu-shastra-room-directions',
 'https://www.iiag.co.in/consultancy/vastu-shastra/vastu-vidya/how-to-find-brahm-sthan',
]

def angle_value(a):
    if isinstance(a,bool) or not isinstance(a,(int,float)) or not math.isfinite(a) or not 0<=a<360:
        raise ValueError('Select a north angle from 0 to less than 360 degrees.')
    return float(a)

def center_box(bounds):
    x,y,X,Y=bounds
    return box(x+(X-x)/3,y+(Y-y)/3,X-(X-x)/3,Y-(Y-y)/3)

def sector(x,y,bounds,angle):
    a,b,c,d=bounds; dx=x-(a+c)/2; dy=y-(b+d)/2
    if abs(dx)<=(c-a)/6 and abs(dy)<=(d-b)/6: return 'Centre'
    bearing=(math.degrees(math.atan2(dx,-dy))-angle)%360
    return DIRECTIONS[int((bearing+22.5)//45)%8]

def bounds_for(shapes):
    bs=[g.bounds for g in shapes]
    return min(b[0] for b in bs),min(b[1] for b in bs),max(b[2] for b in bs),max(b[3] for b in bs)

def room_rule(s):
    kind=s['kind']; name=s['name'].lower()
    if kind=='bedroom': return 'master' if 'master' in name else 'bedroom'
    if kind in ('puja','pooja','prayer') or (kind not in ('bathroom','bedroom','kitchen') and any(k in name for k in ('puja','pooja','prayer'))): return 'puja'
    return kind if kind in RULES and kind!='entrance' else None

def vastu_audit(project, north_angle, level_id=None):
    angle=angle_value(north_angle); rows=[]; missing=[]
    def row(l,scope,name,kind,actual,preferred,alternative,recommendation,**extra):
        status='preferred' if actual in preferred else 'alternative' if actual in alternative else 'review'
        rows.append({'level':l['name'],'level_id':l['id'],'scope':scope,'room':name,'rule':kind,'actual_sector':actual,'preferred_sectors':list(preferred),'alternative_sectors':list(alternative),'status':status,'points':{'preferred':1,'alternative':0.5,'review':0}[status],'recommendation':recommendation,**extra})
    for b in project['buildings']:
        levels=b['plan']['levels']
        if level_id is not None and not any(l['id']==level_id for l in levels): raise ValueError('Unknown level')
        for l in levels:
            if level_id is not None and l['id']!=level_id: continue
            spaces=l['spaces']; shapes={s['id']:poly(s) for s in spaces}; by_id={s['id']:s for s in spaces}; walls={w['id']:w for w in l['walls']}
            building_bounds=bounds_for(shapes.values()); units={u['id']:u for u in b['units'] if u['level_id']==l['id'] and u['kind']=='residence'}
            unit_bounds={uid:bounds_for([shapes[s['id']] for s in spaces if s.get('unit_id')==uid]) for uid in units if any(s.get('unit_id')==uid for s in spaces)}
            shared=project['request']['property_type'] in ('apartment','builder_floor','full_floor')
            def ref(s):
                uid=s.get('unit_id')
                if shared and uid in unit_bounds: return units[uid]['name'],unit_bounds[uid]
                return 'Building / floor',building_bounds
            for s in spaces:
                if s.get('unit_id') and s.get('unit_id') not in units: continue # commercial spaces are outside profile
                key=room_rule(s)
                if not key: continue
                scope,bounds=ref(s); g=shapes[s['id']]; c=g.centroid; label,pref,alt,advice=RULES[key]
                row(l,scope,s['name'],label,sector(c.x,c.y,bounds,angle),pref,alt,advice,element_id=s['id'])
            # Check each actual modeled external arrival door or private unit entry.
            for o in l['openings']:
                if o['kind']!='door': continue
                w=walls[o['wall_id']]; s=by_id.get(o.get('space_id'))
                if not s or s['kind']!='circulation': continue
                if len(w['space_ids'])==1 and not s.get('unit_id'): scope,bounds='Building / floor',building_bounds
                elif shared and s.get('private_entry') and s.get('unit_id') in unit_bounds and any(by_id[sid].get('common_area') for sid in w['space_ids']): scope,bounds=ref(s)
                else: continue
                x1,y1,x2,y2=opening_line(w,o); label,pref,alt,advice=RULES['entrance']
                row(l,scope,'Entrance '+o['id'],label,sector((x1+x2)/2,(y1+y2)/2,bounds,angle),pref,alt,advice,element_id=o['id'])
            # Centre rule checks positive-area intersection, not only centroid.
            residential=bool(units)
            if residential:
                refs=[(units[uid]['name'],bounds,[s for s in spaces if s.get('unit_id')==uid]) for uid,bounds in unit_bounds.items()] if shared else [('Building / floor',building_bounds,spaces)]
                if shared: refs.append(('Building common areas',building_bounds,[s for s in spaces if not s.get('unit_id')]))
                for scope,bounds,ss in refs:
                    zone=center_box(bounds); blockers=[s['name'] for s in ss if s['kind'] in ('kitchen','bathroom','stairs','lift','shaft') and shapes[s['id']].intersection(zone).area>100]
                    row(l,scope,'Central zone','Brahmasthan screening','Clear of selected functions' if not blockers else 'Selected functions overlap',('Clear of selected functions',),(), 'Review central-zone placement of wet rooms and service cores; open/structural condition is not certified.',overlapping_rooms=blockers)
            if residential and not any(room_rule(s)=='puja' for s in spaces): missing.append(l['name']+': no dedicated puja room modeled; not scored.')
    n=len(rows); counts={k:sum(r['status']==k for r in rows) for k in ('preferred','alternative','review')}
    report = {'profile':'Traditional eight-sector preference screening v1','north_angle_degrees':angle,'score':round(100*sum(r['points'] for r in rows)/n,1) if n else None,'checks':n,'counts':counts,'audit':rows,'not_assessed':missing+['Actual surveyed north, door-facing/pada, stove and bed facing, water tanks, structural openness, religious or astrological outcomes are not verified.'], 'method':'North angle clockwise from drawing top. Eight 45-degree sectors from the reference bounding-box center; middle third in both axes is Centre. Separate residence bounds for shared apartments; floor bounds otherwise. Centroid screening except central overlap and entrance midpoint. Preferred=1, alternative=0.5, review=0; equal weights. Not a building-code or scientific safety assessment.','sources':list(SOURCES)}
    return _explain(report,project,angle,level_id)

# Explanation layer: the original scoring profile and geometry remain unchanged.
DIRECTION_NAMES={'N':'North','NE':'North-East','E':'East','SE':'South-East','S':'South','SW':'South-West','W':'West','NW':'North-West','Centre':'Centre'}
DIRECTION_GUIDE={
 'N':'Often associated with reception and social spaces in modern residential Vastu.',
 'NE':'Ishanya: traditionally associated with prayer and quiet or open space.',
 'E':'Traditionally preferred for some entrances and social spaces.',
 'SE':'Agni: traditionally associated with fire and cooking.',
 'S':'Often used for private rooms and service circulation in this profile.',
 'SW':'Nairrutya: traditionally associated with stability and the principal bedroom.',
 'W':'Commonly used for bedrooms, wet rooms and stairs in this profile.',
 'NW':'Vayu: often associated with guest rooms and some service functions.',
 'Centre':'Brahmasthan: the central zone, traditionally kept relatively unobstructed.'}
RATIONALE={
 'Kitchen / Agni':('The traditional Agni association explains the south-east kitchen preference; north-west is an accepted alternative in this chosen profile.','This is a room-position test only. Confirm the cooking appliance, sink, cook-facing direction, exhaust and safe gas/electrical services separately.','If redesigning, compare a south-east or north-west kitchen location while retaining the utility connection, ventilation and safe circulation.'),
 'Master bedroom / Nairrutya':('South-west is traditionally associated with stability and the principal household bedroom. South and west are alternatives in this profile.','A room centroid does not establish the direction of the headboard or sleeping person.','Consider relocating the entire private suite rather than detaching its bathroom, dressing room or balcony. Preserve privacy, access and external openings.'),
 'Other bedroom':('West and north-west are selected for secondary sleeping rooms; south, south-west and north are alternatives in this profile. The model does not infer the age or identity of occupants.','Guest/child use and bed-head direction are not inferred from a generic bedroom.','If possible compare alternate bedroom-suite positions without sacrificing room size, private amenities, access or daylight.'),
 'Living / dining / lounge':('North, north-east and east are traditional preferences for social spaces in this profile; west and north-west are alternatives.','A combined living/dining room is scored once; furniture-facing and actual daylight are not determined.','Compare a social zone in a preferred sector, preserving an efficient connection to the entrance and kitchen.'),
 'Bathroom / WC / powder':('This profile places wet functions in west or north-west, with south and south-east as alternatives; other Vastu traditions differ.','Position is not toilet-seat direction, plumbing slope, waterproofing or ventilation compliance.','Consider alternative wet-room placement only if the private suite connection, plumbing and ventilation remain feasible.'),
 'Puja / Ishanya':('North-east is traditionally associated with worship and quiet space; north or east are alternatives in this profile.','The audit checks a modeled prayer room, not altar orientation, ritual practice or spiritual outcomes.','Consider a dedicated quiet prayer zone in a preferred sector if the household requests one.'),
 'Staircase':('South, south-west and west are selected for stairs in this traditional profile, with south-east and north-west as alternatives.','A stair core is only a spatial allowance; tread design, rise, turning direction, headroom, egress and structural support need independent review.','Compare core positions only in coordination with vertical access and structural design across every floor.'),
 'Entrance position':('North, north-east and east are preferred entrance locations in this profile; north-west and south-east are alternatives. Other traditions use finer doorway subdivisions.','The measured point is the opening midpoint, not the direction a person faces when entering, a facade normal or a 32-pada analysis.','Compare safe entrance positions with the real road, approach and lobby; never relocate a door solely on this score.'),
 'Brahmasthan screening':('The central zone is traditionally treated as a relatively open space. This implementation screens only kitchen, bathroom, stair, lift and shaft intersections.','A clear screening result does not establish an open-to-sky courtyard, absence of columns or structural compliance.','Review the central service overlap during design development. Keep necessary services and structure safe; do not remove them based on the audit.')}
UNSCORED={
 'balcony':('Balcony / terrace exposure','North, east or north-east exposure is a common traditional preference for open spaces; this is an advisory reference, not a scored rule.','Review the actual outward facade direction, privacy, weather protection, guardrails and direct room access. A centroid alone is not facade orientation.'),
 'terrace':('Terrace','Open-space orientation is a traditional consideration; no terrace rule is scored.','Review access, drainage, guardrails and actual exposure separately.'),
 'dressing':('Dressing / wardrobe','Storage placement is sometimes interpreted through the parent bedroom and heavy-storage zones. No independent dressing score is defined.','Keep dressing access private and review wardrobe orientation and door clearance.'),
 'utility':('Utility / store','Service and storage arrangements depend on their use and the chosen traditional profile. No separate rule is defined.','Review laundry, storage, drainage, ventilation and relationship to the kitchen or terrace.'),
 'circulation':('Foyer / passage','Circulation supports access; the entrance opening and central-zone screening are separate scored checks.','Keep routes clear and preserve door access, privacy and egress; do not reduce safe circulation to improve a score.'),
 'lift':('Lift','Lift placement is included only in the central overlap screen; no independent compass score is assigned.','Coordinate the shaft and landing with the lift vendor, structure and accessibility requirements.'),
 'shaft':('Service shaft','Shaft placement contributes only to the central overlap screen.','Review vertical service continuity, fire separation and maintenance access separately.'),
 'commercial':('Commercial premises','The residential Vastu profile does not evaluate commercial use.','Select a separate commercial brief and appropriate traditional guidance if required.')}
MANUAL=[
 ('Site and approach','Surveyed true north; plot shape, road approach, gates, slopes and surrounding site conditions.'),
 ('Entrance facing and padas','Actual approach/facing, selected doorway subdivision convention and threshold details.'),
 ('Kitchen internals','Hob position, cooking-facing direction, sink and water/fire separation; safe ventilation and services.'),
 ('Sleeping and study','Headboard direction, desk-facing direction, occupants’ requirements; generic furniture rotation is not proof of facing.'),
 ('Toilet internals','WC-facing direction, drain location, floor slope and ventilation; fixture rotation alone is insufficient.'),
 ('Prayer and furnishings','Altar or deity-facing direction, mirrors, safe/locker, colours and finishes; only evaluate if explicitly modeled.'),
 ('Water and electrical systems','Underground/overhead tanks, borewell, septic system, electrical panels, meters and equipment are not modeled as verified directional features.'),
 ('Stairs and structure','Actual stair travel/turning, columns, beams, roof and centre openness are not certified by core outlines.'),
 ('Environmental performance','Measured sunlight, ventilation, acoustics, fire safety, accessibility, building code and structural safety require separate analysis.')]

def _full_direction(value):
    return DIRECTION_NAMES.get(value,value)

def _location(g,bounds,angle):
    c=g.centroid; x,y,X,Y=bounds; dx=c.x-(x+X)/2; dy=c.y-(y+Y)/2
    actual=sector(c.x,c.y,bounds,angle)
    return {'actual_sector':actual,'actual_direction':_full_direction(actual),'centroid_mm':[round(c.x,1),round(c.y,1)],'reference_bounds_mm':[round(v,1) for v in bounds], 'bearing_degrees':round((math.degrees(math.atan2(dx,-dy))-angle)%360,1) if actual!='Centre' else None,'area_m2':round(g.area/1e6,2)}

def _explain(report,project,angle,level_id):
    # Every modeled room is listed once in the room inventory. Extra entrance and centre
    # checks are preserved separately; unscored rows never alter score or denominator.
    indexed={(r['level_id'],r.get('element_id')):r for r in report['audit'] if r.get('element_id')}
    inventory=[]; site=[]; summaries=[]
    for b in project['buildings']:
        for l in b['plan']['levels']:
            if level_id is not None and l['id']!=level_id: continue
            shapes={s['id']:poly(s) for s in l['spaces']}; bounds=bounds_for(shapes.values()); units={u['id']:u for u in b['units'] if u['level_id']==l['id'] and u['kind']=='residence'}
            shared=project['request']['property_type'] in ('apartment','builder_floor','full_floor')
            ub={uid:bounds_for([shapes[s['id']] for s in l['spaces'] if s.get('unit_id')==uid]) for uid in units if any(s.get('unit_id')==uid for s in l['spaces'])}
            walls={w['id']:w for w in l['walls']}
            for s in l['spaces']:
                uid=s.get('unit_id'); rb=ub[uid] if shared and uid in ub else bounds; scope=units[uid]['name'] if shared and uid in ub else 'Building / floor'
                row=indexed.get((l['id'],s['id'])); loc=_location(shapes[s['id']],rb,angle)
                openings=[o for o in l['openings'] if s['id'] in walls[o['wall_id']]['space_ids']]
                facts={'modeled_door_count':sum(o['kind']=='door' for o in openings),'modeled_window_count':sum(o['kind']=='window' for o in openings),'modeled_furniture':[o['name'] for o in l['objects'] if o['space_id']==s['id']], 'suite_role':s.get('suite_role')}
                record={'level':l['name'],'level_id':l['id'],'scope':scope,'room':s['name'],'element_id':s['id'],'kind':s['kind'],**loc,**facts}
                if row:
                    row.update(loc,**facts); record.update(status=row['status'],points=row['points'],rule=row['rule'])
                else:
                    label,why,advice=UNSCORED.get(s['kind'],('Unclassified function','No independent directional rule exists for this function in the selected profile.','Review with the architect and an appropriate traditional adviser if required.'))
                    record.update(status='not_scored',points=None,rule=label,rationale=why,recommendation=advice,limitation='Location is measured, but no numerical directional verdict is assigned.')
                inventory.append(record)
            # An absent prayer space is reported per independent dwelling, not inferred from another apartment.
            for uid,u in units.items():
                if not any(s.get('unit_id')==uid and room_rule(s)=='puja' for s in l['spaces']):
                    summaries.append(f"{l['name']} · {u['name']}: no dedicated prayer room modeled; no penalty assigned.")
    for r in report['audit']:
        why,limit,advice=RATIONALE[r['rule']]
        r['actual_direction']=_full_direction(r['actual_sector'])
        r['preferred_directions']=[_full_direction(x) for x in r['preferred_sectors']]
        r['alternative_directions']=[_full_direction(x) for x in r['alternative_sectors']]
        r['rationale']=why; r['limitation']=limit; r['design_action']=advice
        if r['status']=='preferred': r['explanation']=f"{r['actual_direction']} matches a preferred placement in this profile. Awarded 1 of 1 point. Retain if practical."
        elif r['status']=='alternative': r['explanation']=f"{r['actual_direction']} is an accepted alternative, not the first preference. Awarded 0.5 of 1 point."
        else: r['explanation']=f"{r['actual_direction']} is outside the preferred/alternative set for this check. Awarded 0 of 1 point. Review is advisory, not a safety failure."
        if r['rule']=='Brahmasthan screening':
            r['explanation']+=' '+('Selected overlapping functions: '+', '.join(r['overlapping_rooms'])+'.' if r['overlapping_rooms'] else 'No selected service or wet function overlaps the screened central zone.')
    for record in inventory:
        scored=indexed.get((record['level_id'],record['element_id']))
        if scored:
            for key in ('rationale','limitation','recommendation','design_action','explanation','preferred_directions','alternative_directions'):
                record[key]=scored[key]
    plot=(0,0,project['request']['plot_width_mm'],project['request']['plot_depth_mm'])
    for s in project.get('site_areas',[]):
        site.append({'room':s['name'],'kind':s['kind'],**_location(poly(s),plot,angle),'status':'not_scored','recommendation':'Concept site location relative to the plot center; road, gate, slope, drainage, and surveyed site conditions need independent review.'})
    groups={}
    for r in report['audit']:
        key=(r['level_id'],r['scope']); g=groups.setdefault(key,{'level':r['level'],'scope':r['scope'],'checks':0,'points':0,'preferred':0,'alternative':0,'review':0});g['checks']+=1;g['points']+=r['points'];g[r['status']]+=1
    for g in groups.values(): g['score']=round(g['points']/g['checks']*100,1)
    report.update(room_inventory=inventory,site_inventory=site,scope_summaries=list(groups.values()),room_coverage={'modeled':len(inventory),'scored':sum(r['status']!='not_scored' for r in inventory),'not_scored':sum(r['status']=='not_scored' for r in inventory)},direction_guide=[{'direction':_full_direction(k),'meaning':v} for k,v in DIRECTION_GUIDE.items()],manual_checks=[{'topic':a,'review':b} for a,b in MANUAL],missing_features=summaries,score_explanation='The existing score is an equal-weight percentage over applicable checks only. Room inventory, site inventory and manual checks are informational and excluded. It is not a probability of success, a comprehensive Vastu certificate or a measure of architectural safety.')
    report['sources'] += ['https://www.architecturaldigest.in/story/we-answer-the-10-most-frequently-asked-questions-about-vastu-shastra/', 'https://www.kusharchitects.com/blog/vastu-house-plan-room-directions']
    return report
