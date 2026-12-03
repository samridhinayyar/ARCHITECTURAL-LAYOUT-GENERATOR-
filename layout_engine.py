"""Independent schematic rectangular planning engine; all coordinates in mm."""
import math, random, html, re
from collections import defaultdict
from pydantic import BaseModel, Field, model_validator
from typing import Literal
from shapely.geometry import Polygon, box, LineString
from shapely.affinity import rotate
from planning_preferences import select_program, assess
from suite_quality import score as suite_quality_score

Feature=Literal['auto','required','forbidden']
class PropertyRequest(BaseModel):
    property_type:Literal['villa','apartment','builder_floor','full_floor','simplex','duplex','triplex','penthouse','townhouse','mixed_use']='villa'
    plot_width_mm:int=Field(25000,ge=12000,le=120000)
    plot_depth_mm:int=Field(28000,ge=12500,le=120000)
    floors:int=Field(1,ge=1,le=6)
    units_per_floor:int=Field(1,ge=1,le=4)
    bedrooms_per_unit:int=Field(3,ge=1,le=4)
    alternatives:int=Field(3,ge=1,le=5)
    layout_strategy:Literal['auto','linear','opposed','wing','irregular','corner_core']='auto'
    stairs:Feature='auto'; lift:Feature='auto'; garage:Feature='auto'; lawn:Feature='auto'; shaft:Feature='auto'
    home_office:Feature='auto'; puja_room:Feature='auto'; family_lounge:Feature='auto'; servant_suite:Feature='auto'; private_terrace:Feature='auto'; swimming_pool:Feature='auto'
    parking_spaces:int=Field(0,ge=0,le=12)
    seed:int=Field(42,ge=0,le=1000000)
    concept_margin_mm:int=Field(800,ge=0,le=5000)
    accessibility_priority:bool=False
    north_angle_degrees:float|None=Field(default=None,ge=0,lt=360)
    @model_validator(mode='after')
    def check_program(self):
        if self.property_type in ('villa','simplex','duplex','triplex','penthouse','townhouse','builder_floor','full_floor') and self.units_per_floor!=1: raise ValueError('This category requires one residence per level')
        if self.property_type=='simplex' and self.floors!=1: raise ValueError('Simplex requires one level')
        if self.property_type in ('duplex','townhouse') and self.floors!=2: raise ValueError('Duplex and townhouse require exactly two levels')
        if self.property_type=='triplex' and self.floors!=3: raise ValueError('Triplex requires exactly three levels')
        if self.property_type=='mixed_use' and self.floors<2: raise ValueError('Mixed use requires at least two floors')
        if self.property_type=='penthouse' and self.floors>3: raise ValueError('Penthouse supports one to three levels')
        if self.floors>1 and self.stairs=='forbidden': raise ValueError('Multi-level projects require stairs')
        return self

class PlanningError(ValueError): pass
LIMITATIONS=['Schematic rectangular concept engine with private suite modules; no construction or code certification.', 'Reference-informed synthetic room-order ranker retained; suite adjacency and floor allocation are explicit geometric rules, not training on developer drawings.', 'Nominal dimensions include wall centerlines. Verify clearances, wet-service stacks, drainage, facade, actual setbacks, structure and fire egress separately.', 'Multi-level homes have vertically aligned stair allowances, not engineered stairs, double-height voids or full tower common cores. Apartment wings are separated by conceptual open-air gaps; verify actual light courts and facade geometry.']
SHARED={'apartment','builder_floor','full_floor'}
MULTI={'duplex','triplex','townhouse','penthouse','villa'}
def multi_home(r): return r.property_type in MULTI and r.floors>1

def floor_beds(r,f):
    n=r.bedrooms_per_unit
    if not multi_home(r): return list(range(1,n+1))
    # Guest suite on entry level for larger programmes; master upstairs.
    if r.floors==2:
        lower=[n] if n>=3 else []
        return lower if f==0 else [i for i in range(1,n+1) if i not in lower]
    if r.floors>=3:
        lower=[n] if n>=3 else []
        return lower if f==0 else ([i for i in range(1,n+1) if i not in lower] if f==1 else [])

def floor_program(r,f,variant,u):
    beds=floor_beds(r,f)
    if not multi_home(r):
        a,b=select_program(len(beds),variant,u)
        # Retain calibrated ranking for bedroom placement, replace standalone baths
        # with real ensuite modules. Put social functions first, master last.
        wings=[]
        for seq in (a,b):
            public=[(n,k) for n,k in seq if k in ('living','kitchen')]
            private=sorted([(n,k) for n,k in seq if k=='bedroom'],key=lambda t:t[0]=='Bedroom 1')
            wings.append(public+private)
        # Public powder room separate from private suites.
        j=next(i for i,w in enumerate(wings) if any(k=='kitchen' for _,k in w))
        wings[j].insert(1,('Powder room','powder'))
        return wings
    if f==0: wings=[[('Living & dining','living')],[('Kitchen','kitchen'),('Powder room','powder')]]
    elif f==1: wings=[[('Family lounge','living')],[]]
    else: wings=[[('Sky lounge','living')],[*([('Private terrace','terrace')] if r.private_terrace!='forbidden' else []),('Powder room','powder')]]
    for i,b in enumerate(reversed(beds)):
        # One family lounge only; balance the private wing with it.
        target=(i+1)%2 if f==1 else i%2
        wings[target].append((f'Bedroom {b}','bedroom'))
    if variant%2: wings.reverse()
    return wings

MIN_DEPTH={'living':4000,'bedroom':5800,'kitchen':3000,'powder':1900,'terrace':3500,'office':2800,'puja':1800,'family_lounge':3400,'servant_suite':3600,'terrace_reserve':3500}
PREFERRED_DEPTH={'living':5200,'bedroom':6100,'kitchen':3400,'powder':1900,'terrace':4500,'office':3200,'puja':2100,'family_lounge':4200,'servant_suite':4000,'terrace_reserve':4500}
AMENITIES={'home_office':('Home office','office'),'puja_room':('Puja room','puja'),'family_lounge':('Separate family lounge','family_lounge'),'servant_suite':('Servant room','servant_suite'),'private_terrace':('Private terrace','terrace')}

def add_amenities(r,f,wings,corner=False):
    # Shared floors repeat the same reserved depth for vertical service alignment.
    # A private open terrace is only drawn at the top; lower levels model a flex-room footprint beneath it.
    wings=[list(w) for w in wings]
    for key,(name,kind) in AMENITIES.items():
        if getattr(r,key)!='required': continue
        if multi_home(r) and key!='private_terrace' and f!=0: continue
        if key=='private_terrace':
            if multi_home(r) and f!=r.floors-1: continue
            if any(k=='terrace' for w in wings for _,k in w): continue
            if f!=r.floors-1: kind='terrace_reserve'
        def burden(i): return sum(5550 if corner and k=='bedroom' else MIN_DEPTH[k] for _,k in wings[i])+(3900 if corner and i==0 else 0)
        j=min(range(2),key=burden); wings[j].append((name,kind))
    return wings


def compact_depths(items, available, variant):
    # Allocate modest, bounded room lengths; no filler rooms just to occupy the plot.
    minimum=[MIN_DEPTH[k] for _,k in items]
    preferred=[PREFERRED_DEPTH[k]+(variant%5)*50*(k!='powder') for _,k in items]
    required=sum(minimum)
    if available<required-0.01: raise PlanningError(f'Need at least {required/1000:.1f} m residential depth for private bedroom suites; enlarge the plot')
    slack=sum(preferred)-required
    t=min(1,max(0,(available-required)/max(1,slack)))
    return [a+(b-a)*t for a,b in zip(minimum,preferred)]

def pt(x,y): return {'x':round(x,3),'y':round(y,3)}
def rect(x,y,w,d): return [pt(x,y),pt(x+w,y),pt(x+w,y+d),pt(x,y+d)]
def poly(s): return Polygon([(p['x'],p['y']) for p in s['polygon']], [[(p['x'],p['y']) for p in h] for h in s.get('holes',[])])
def ft(mm):
    i=round(mm/25.4); return f"{i//12}′ {i%12}″"

def generate(r,variant,compact_corner=False):
    rng=random.Random(r.seed+variant*997); W,D=r.plot_width_mm,r.plot_depth_mm
    shared=r.property_type in SHARED
    m=max(r.concept_margin_mm,500); stairs=r.floors>1 or r.stairs=='required'; lift=r.lift=='required' or (r.lift=='auto' and (r.floors>=4 or shared and r.floors>1)); shaft=r.shaft=='required' or (shared and r.shaft=='auto'); garage=r.garage=='required'; lawn=r.lawn=='required'
    park=r.parking_spaces; garage_w=3200 if garage else 0; lawn_w=2200 if lawn else 0; pool=r.swimming_pool=='required'; pool_w=5000 if pool else 0
    if park*2600+garage_w+lawn_w+pool_w>W-2*m: raise PlanningError('Requested parking, garage, lawn and pool allowance cannot fit in one frontage row')
    front=6000 if park or garage or lawn or pool else m
    x0,y0=m,front; bw,bd=W-2*m,D-front-m
    if not compact_corner and (r.units_per_floor==1 or shared):
        core_allow=(3200 if stairs else 0)+(2000 if lift else 0)+(1000 if shaft else 0)
        bw=min(bw,((13800 if r.property_type=='full_floor' else 11800)+variant%5*150)*r.units_per_floor+3000*(r.units_per_floor-1)+core_allow+(2400 if core_allow else 0))
        program_depth=max(sum(PREFERRED_DEPTH[k]+(variant%5)*50*(k!='powder') for _,k in wing) for f in range(r.floors) for u in range(r.units_per_floor) for wing in add_amenities(r,f,floor_program(r,f,variant,u)))
        if r.property_type!='mixed_use': bd=min(bd,program_depth+(2000 if r.accessibility_priority else 1600))
    if min(bw,bd)<6000: raise PlanningError('Insufficient buildable footprint after site allowances')
    site=[]
    def area(id,label,kind,x,y,w,d): site.append({'id':id,'label':label,'name':label,'kind':kind,'polygon':rect(x,y,w,d)})
    area('footprint','Building planning envelope','building',x0,y0,bw,bd)
    for i in range(park): area(f'parking{i+1}',f'Parking {i+1}','parking',m+i*2600,0,2600,5200)
    if garage: area('garage','Garage allowance (open footprint)','garage',m+park*2600,0,garage_w,5500)
    if lawn: area('lawn','Garden', 'lawn',m+park*2600+garage_w,0,lawn_w,5000)
    if pool: area('pool','Outdoor swimming pool allowance (5 x 3 m)','pool',m+park*2600+garage_w+lawn_w,1000,5000,3000)
    core=(3200 if stairs else 0)+(2000 if lift else 0)+(1000 if shaft else 0)
    hall=2000 if r.accessibility_priority else 1600
    cw=1500 if r.accessibility_priority else 1250
    gap=3000; core_gap=2400 if core else 0
    residential_w=bw-core-core_gap; unitw=(residential_w-gap*(r.units_per_floor-1))/r.units_per_floor; unitd=bd-hall
    if compact_corner:
        if not shared or r.units_per_floor!=1 or r.bedrooms_per_unit!=3 or not stairs or not lift or r.accessibility_priority:
            raise PlanningError('Compact corner core currently supports one 3 BHK residence per floor with stair and lift allowances, not accessibility-certified design')
        residential_w=bw; unitw=bw; core_gap=0
    if unitw<2*4500+cw or unitd<6500: raise PlanningError('Units are too narrow or shallow for the requested circulation and rooms; enlarge the plot or reduce homes per floor')
    levels=[]; units=[]
    # Retain the same rectangular suite modules; move the shared vertical core
    # between banks of units, instead of at the far end of a wide frontage.
    split=(r.units_per_floor+1)//2 if shared else r.units_per_floor
    corex0=x0+split*unitw+(split-1)*gap+(gap/2+core_gap/2 if split<r.units_per_floor else core_gap)
    def unit_x(u): return x0+u*(unitw+gap)+(core+core_gap if u>=split and core else 0)
    for floor in range(r.floors):
        lid=f'L{floor}'; spaces=[]; objects=[]; opening_specs=[]
        def room(name,kind,x,y,w,d,unit=None):
            id=f'{lid}-s{len(spaces)+1}'; s={'id':id,'name':name,'kind':kind,'polygon':rect(x,y,w,d),'holes':[],'ceiling_height_mm':3000,'unit_id':unit}; spaces.append(s); return s
        def door(s,a,b,width=900,kind='door'):
            opening_specs.append((s['id'],a,b,width,kind))
        def furniture(s,name,kind,x,y,w,d,h):
            objects.append({'id':f'{lid}-o{len(objects)+1}','name':name,'kind':kind,'space_id':s['id'],'center':pt(x+w/2,y+d/2),'width_mm':w,'depth_mm':d,'height_mm':h,'rotation_degrees':0})
        # A single home does not need a frontage-wide common hall.
        ratio=[.5,.49,.51,.48,.52][variant%5]
        foyer_w=min(bw,2600) if r.units_per_floor==1 and not core else bw
        foyer_x=x0+(unitw-cw)*ratio+cw/2-foyer_w/2 if foyer_w<bw else x0
        if r.units_per_floor==1 and core:
            foyer_x=x0+(unitw-cw)*ratio-600
            foyer_w=x0+bw-foyer_x
        if shared:
            # Trim the hall to the first and last unit entrance/core.
            centers=[unit_x(u)+(unitw-cw)*ratio+cw/2 for u in range(r.units_per_floor)]
            lo=min(centers)-max(cw/2,900); hi=max(centers)+max(cw/2,900)
            if core: lo=min(lo,corex0); hi=max(hi,corex0+core)
            foyer_x=max(x0,lo); foyer_w=min(x0+bw,hi)-foyer_x
        if compact_corner:
            foyer_x=x0; foyer_w=bw
        common=room(('Private floor lobby' if r.units_per_floor==1 else 'Common arrival lobby') if shared else 'Private stair lobby' if multi_home(r) and floor>0 else ('Entry foyer' if not core and foyer_w<bw else 'Entrance / common hall'),'circulation',foyer_x,y0,foyer_w,hall)
        if shared: common['common_area']=True
        if floor==0 or (not shared and not multi_home(r)): door(common,(foyer_x,y0),(foyer_x+foyer_w,y0),1200)
        corex=corex0 if shared else x0+residential_w+core_gap
        if compact_corner:
            corex=x0
        for enabled,name,kind,width in [(stairs,'Stair core','stairs',3200),(lift,'Lift core','lift',2000),(shaft,'Service shaft','shaft',1000)]:
            if enabled:
                if compact_corner and kind=='shaft':
                    s=room(name,kind,x0+3200,y0+hall+2400,1000,1500)
                else:
                    s=room(name,kind,corex,y0+hall,width,min(unitd,3900 if compact_corner and kind=='stairs' else 5500 if kind=='stairs' else 2400))
                if shared: s['common_area']=True
                if kind!='shaft': door(s,(corex,y0+hall),(corex+width,y0+hall),1000 if kind=='stairs' else 900)
                corex+=width
        for u in range(r.units_per_floor):
            ux=unit_x(u); uy=y0+hall; uid=f'{lid}-u{u+1}'
            commercial=r.property_type=='mixed_use' and floor==0
            units.append({'id':uid,'level_id':lid,'kind':'commercial' if commercial else 'residence','home_id':'home-1' if multi_home(r) else uid,'name':f'{"Shop" if commercial else "Home"} {u+1}' if not shared else f'Residence {floor+1:02d}{u+1:02d}'})
            if commercial:
                s=room(f'Shop {u+1}','commercial',ux,uy,unitw,unitd,uid); door(s,(ux,uy),(ux+unitw,uy),1200); door(s,(ux,uy+unitd),(ux+unitw,uy+unitd),1600,'window'); continue
            left,right=floor_program(r,floor,variant,u)
            ratio=[.5,.49,.51,.48,.52][variant%5]
            lw=(unitw-cw)*ratio; rw=unitw-cw-lw
            if compact_corner:
                # Keep stair/lift beside each other in a corner, not a full-depth strip.
                lw=max(5200,lw); rw=unitw-cw-lw
                left=[('Bedroom 2','bedroom'),('Bedroom 1','bedroom')]
                right=[('Living & dining','living'),('Kitchen','kitchen'),('Powder room','powder'),('Bedroom 3','bedroom')]
            left,right=add_amenities(r,floor,(left,right),compact_corner)
            if min(lw,rw)<4500: raise PlanningError('Need wider wings for 3 m bedrooms and 1.5 m private balconies')
            cx=ux+lw
            if compact_corner:
                def allocate(items,available):
                    mins=[5550 if k=='bedroom' else MIN_DEPTH[k] for _,k in items]
                    prefs=[max(a,PREFERRED_DEPTH[k]+(variant%5)*50) for a,(_,k) in zip(mins,items)]
                    if sum(mins)>available: raise PlanningError('Compact corner arrangement cannot fit all nominal room dimensions')
                    t=min(1,(available-sum(mins))/max(1,sum(prefs)-sum(mins)))
                    return [a+(b-a)*t for a,b in zip(mins,prefs)]
                depths=[allocate(left,unitd-3900),allocate(right,unitd)]
            else: depths=[compact_depths(items,unitd,variant) for items in (left,right)]
            # Stop the passage after the last entrance zone instead of the rear wall.
            # Keep enough length for every bedroom door and other room entrance.
            access_ends=[]
            for index,(items, ds) in enumerate(zip((left,right),depths)):
                off=3900 if compact_corner and index==0 else 0
                for (_,k),dd in zip(items,ds):
                    access_ends.append(off+(3800 if k=='bedroom' else min(dd,2200)))
                    off+=dd
            passage_depth=min(unitd,max(access_ends)+150)
            c=room(f'Home {u+1} passage','circulation',cx,uy,cw,passage_depth,uid);
            if shared: c['private_entry']=True
            door(c,(cx,uy),(cx+cw,uy),min(cw-200,1000))
            for side,items,sx,sw,ds in [('left',left,ux,lw,depths[0]),('right',right,cx+cw,rw,depths[1])]:
                yy=uy+(3900 if compact_corner and side=='left' else 0)
                edge=cx if side=='left' else cx+cw; outer=sx if side=='left' else sx+sw
                for j,(name,kind) in enumerate(items):
                    dd=ds[j]
                    suffix='' if r.units_per_floor==1 else f' · {u+1}'
                    if kind=='terrace_reserve':
                        rr=room('Flex room below terrace'+suffix,'flex_space',sx,yy,sw,dd,uid)
                        door(rr,(edge,yy),(edge,min(yy+dd,uy+passage_depth)),900)
                        door(rr,(outer,yy),(outer,yy+dd),1500,'window')
                    elif kind=='servant_suite':
                        # Separate staff sleeping room, not counted as a BHK bedroom.
                        bathw=1800; bathx=sx if side=='left' else sx+sw-bathw
                        roomx=sx+bathw if side=='left' else sx
                        staff=room('Servant room'+suffix,'servant_room',roomx,yy,sw-bathw,dd,uid); staff['amenity']='servant_suite'
                        bath=room('Servant ensuite'+suffix,'bathroom',bathx,yy,bathw,dd,uid); bath['amenity']='servant_bath'
                        door(staff,(edge,yy),(edge,min(yy+dd,uy+passage_depth)),900)
                        wetedge=sx+bathw if side=='left' else sx+sw-bathw
                        door(bath,(wetedge,yy),(wetedge,yy+dd),800,'sliding_door')
                        furniture(staff,'Single bed','bed',roomx+150,yy+dd-2150,900,2000,650)
                        furniture(bath,'WC','wc',bathx+100,yy+100,500,700,750)
                    elif kind=='bedroom':
                        # A private wet/dress band separates successive sleeping rooms.
                        # The sleeping rectangle has its own facade balcony, never a corridor balcony.
                        band=2000; bwet=2200; balw=1500; bedy=yy+band; bedd=dd-band
                        bedx=sx+balw if side=='left' else sx; bedw=sw-balw
                        bathx=sx+sw-bwet if side=='left' else sx
                        dressx=sx if side=='left' else sx+bwet
                        balconyx=sx if side=='left' else sx+sw-balw
                        title='Master bedroom' if name=='Bedroom 1' else name
                        bed=room(title+suffix,'bedroom',bedx,bedy,bedw,bedd,uid)
                        bath=room(title+' ensuite'+suffix,'bathroom',bathx,yy,bwet,band,uid)
                        dress=room(title+' dress'+suffix,'dressing',dressx,yy,sw-bwet,band,uid)
                        bal=room(title+' balcony'+suffix,'balcony',balconyx,bedy,balw,bedd,uid)
                        for child,role in [(bath,'ensuite'),(dress,'dress'),(bal,'balcony')]: child.update(suite_id=bed['id'],suite_role=role)
                        bed['suite_id']=bed['id']; bed['suite_role']='bedroom'
                        door(bed,(edge,bedy+200),(edge,bedy+1800),900)
                        door(bath,(bathx,bedy),(bathx+bwet,bedy),800,'sliding_door')
                        # restrict dress opening to actual shared bedroom wall
                        lo=max(dressx,bedx); hi=min(dressx+sw-bwet,bedx+bedw)
                        door(dress,(lo,bedy),(hi,bedy),800,'sliding_door')
                        baredge=bedx if side=='left' else bedx+bedw
                        door(bal,(baredge,bedy+100),(baredge,bedy+1900),1600,'glazed_door')
                        # Keep bed away from the mid-room entry/deck line, head at far end.
                        furniture(bed,'Double bed','bed',bedx+(bedw-1600)/2,bedy+bedd-2180,1600,2000,650)
                        furniture(bath,'Vanity','vanity',bathx+100,yy+100,800,500,850)
                        furniture(bath,'WC','wc',bathx+bwet-750,yy+100,500,700,750)
                        furniture(bath,'Shower','shower',bathx+100,yy+950,900,900,2100)
                        furniture(dress,'Wardrobe','wardrobe',dressx+100,yy+100,min(2200,sw-bwet-200),600,2200)
                    else:
                        # Social deck is open to the facade and accessed from living.
                        if kind=='living':
                            balw=1500; rx=sx+balw if side=='left' else sx; ww=sw-balw; bx=sx if side=='left' else sx+ww
                            rr=room(name+suffix,'living',rx,yy,ww,dd,uid); bb=room(name+' deck'+suffix,'balcony',bx,yy,balw,dd,uid)
                            be=rx if side=='left' else rx+ww
                            door(bb,(be,yy),(be,yy+dd),1600,'glazed_door')
                            furniture(rr,'Sofa','sofa',rx+180,yy+180,2100,850,850)
                            if dd>=4500: furniture(rr,'Dining table','table',rx+180,yy+dd-1350,1600,1000,750)
                        elif kind=='powder':
                            ww=2000; rx=sx+sw-ww if side=='left' else sx; xx=sx if side=='left' else sx+ww
                            rr=room(name+suffix,'bathroom',rx,yy,ww,dd,uid)
                            prev=items[j-1][1] if j else None
                            utility=room(('Kitchen utility' if prev=='kitchen' else 'Terrace store')+suffix,'utility',xx,yy,sw-ww,dd,uid)
                            door(utility,(xx,yy),(xx+sw-ww,yy),800,'sliding_door')
                            furniture(rr,'Vanity','vanity',rx+120,yy+120,750,500,850)
                            furniture(rr,'WC','wc',rx+120,yy+dd-850,500,700,750)
                        else:
                            rr=room(name+suffix,kind,sx,yy,sw,dd,uid)
                            if kind in ('office','puja','family_lounge','terrace'):
                                rr['amenity']=next(k for k,v in AMENITIES.items() if v[1]==kind)
                            if kind=='office': furniture(rr,'Desk','table',sx+150,yy+dd-850,1200,650,750)
                            if kind=='puja': furniture(rr,'Puja cabinet','cabinet',sx+150,yy+150,900,450,1200)
                            if kind=='family_lounge': furniture(rr,'Sofa','sofa',sx+150,yy+dd-1050,2100,850,850)
                            if kind=='kitchen': furniture(rr,'Kitchen counter','counter',sx+180,yy+180,2200,600,900)
                        door(rr,(edge,yy),(edge,min(yy+dd,uy+passage_depth)),900 if kind!='powder' else 800)
                        if kind in ('kitchen','office','family_lounge'): door(rr,(outer,yy),(outer,yy+dd),min(1500,dd-300),'window')
                    yy+=dd
        # Split every rectangle edge at all collinear vertices to create shared walls exactly once.
        edgegroups=defaultdict(list)
        for s in spaces:
            p=s['polygon']
            for a,b in zip(p,p[1:]+p[:1]):
                vertical=abs(a['x']-b['x'])<.01; fixed=round(a['x'] if vertical else a['y'],3); lo,hi=sorted([a['y'] if vertical else a['x'],b['y'] if vertical else b['x']]); edgegroups[(vertical,fixed)].append((lo,hi,s['id']))
        walls=[]; openings=[]
        for (v,fixed),edges in edgegroups.items():
            cuts=sorted({z for a,b,_ in edges for z in (a,b)})
            for a,b in zip(cuts,cuts[1:]):
                owners=[s for lo,hi,s in edges if lo-.01<=(a+b)/2<=hi+.01]
                if not owners or b-a<1: continue
                outdoor={q['id'] for q in spaces if q['kind'] in ('balcony','terrace')}
                rail=all(q in outdoor for q in owners)
                wall={'id':f'{lid}-w{len(walls)+1}','start':pt(fixed,a) if v else pt(a,fixed),'end':pt(fixed,b) if v else pt(b,fixed),'thickness_mm':120 if rail else (150 if len(owners)>1 else 230),'height_mm':1200 if rail else 3000,'structural':False,'space_ids':owners,'railing':rail}; walls.append(wall)
        for sid,a,b,width,kind in opening_specs:
            v=abs(a[0]-b[0])<.01; fixed=a[0] if v else a[1]; lo,hi=sorted([a[1] if v else a[0],b[1] if v else b[0]])
            choices=[]
            for w in walls:
                if sid not in w['space_ids']: continue
                s,e=w['start'],w['end']; wv=abs(s['x']-e['x'])<.01
                if v!=wv or abs((s['x'] if v else s['y'])-fixed)>.01: continue
                start=s['y'] if v else s['x']; end=e['y'] if v else e['x']; a1,b1=max(lo,start),min(hi,end)
                if b1-a1>=width+100 and (kind!='window' or len(w['space_ids'])==1) and (kind not in ('door','glazed_door','sliding_door') or sid==common['id'] or len(w['space_ids'])==2): choices.append((b1-a1,w,a1-start,b1-start))
            if choices:
                _,w,a1,b1=max(choices,key=lambda z:z[0]); offset=(a1+b1-width)/2
                if kind=='door' and len(w['space_ids'])==1 and sid!=common['id']: pass
                openings.append({'id':f'{lid}-a{len(openings)+1}','name':'Sliding glazed door' if kind=='glazed_door' else 'Sliding door' if kind=='sliding_door' else kind.title(), 'kind':'door' if kind in ('glazed_door','sliding_door') else kind,'glazed':kind=='glazed_door','sliding':kind in ('glazed_door','sliding_door'),'wall_id':w['id'],'width_mm':width,'height_mm':2100 if kind in ('door','glazed_door','sliding_door') else 1200,'offset_mm':round(offset,3),'sill_mm':0 if kind in ('door','glazed_door','sliding_door') else 900,'hinge':'start','swing':('left' if (poly(next(q for q in spaces if q['id']==sid)).centroid.x<fixed if v else poly(next(q for q in spaces if q['id']==sid)).centroid.y>fixed) else 'right'),'space_id':sid})
            elif kind in ('door','glazed_door','sliding_door'): raise PlanningError(f'Cannot fit door in {sid}')
        levels.append({'id':lid,'name':('Entry / entertaining' if floor==0 else 'Private residential' if floor==1 else 'Sky lounge / terrace') if multi_home(r) else ('Ground floor' if floor==0 else f'Floor {floor}'),'elevation_mm':floor*3200,'spaces':spaces,'walls':walls,'openings':openings,'objects':objects})
    return {'schema_version':'standalone-1','suite_policy':'private-ensuite-balcony-v1','planning_profile':'corner-core-concept-v1' if compact_corner else 'shared-residential-v1' if shared else 'compact-v1','request':r.model_dump(),'buildings':[{'id':'main','name':'Main building','units':units,'plan':{'levels':levels}}],'site_areas':site,'feature_decisions':[{'name':k,'included':v,'reason':'Concept allowance included' if v else 'Not requested / auto omitted'} for k,v in [('stairs',stairs),('lift',lift),('shaft',shaft),('garage',garage),('lawn',lawn),('swimming_pool',pool),*((k,any(s['kind']==('servant_room' if v[1]=='servant_suite' else v[1]) for l in levels for s in l['spaces'])) for k,v in AMENITIES.items())]], 'design_notes':(['Compact corner stair and lift footprints are nominal reservations only; stair runs, landings and clear widths must be designed and checked independently. No stilt parking or engineering approval implied.'] if compact_corner else [])+['Every bedroom has a dedicated ensuite, dressing area and private glazed-door balcony. Multi-level bedroom count is total per home. Stair and lift cores are spatial allowances, not engineered assemblies. Compact wings and shorter passages can leave unprogrammed recesses inside the site planning envelope; upper-level support and stacking need architectural/structural review.'], 'limitations':LIMITATIONS+(['Outdoor pool is a nominal 5 x 3 m site reservation; no pool engineering, fencing, drainage or excavation design.'] if pool else [])+(['Top-floor terrace and lower flex-room footprints are schematic; verify actual structural support and waterproofing.'] if r.private_terrace=='required' else []), **({'shared_residential_policy':'independent-units-v1'} if shared else {})}


def audit(p):
    issues=[]
    def issue(code,msg,severity='error'): issues.append({'code':code,'message':msg,'severity':severity})
    try:
        r=PropertyRequest.model_validate(p['request']); sitebox=box(0,0,r.plot_width_mm,r.plot_depth_mm)
        if p.get('schema_version')!='standalone-1': raise ValueError('Unsupported project schema')
        buildings=p['buildings']; assert len(buildings)==1, 'One building supported'; b=buildings[0]; levels=b['plan']['levels']; assert len(levels)==r.floors,'Floor count mismatch'
        site_shapes=[]
        for s in p['site_areas']:
            g=poly(s); assert g.is_valid and g.area>0 and sitebox.buffer(1).covers(g),'Invalid site area'; site_shapes.append((s,g))
        for i,(s,g) in enumerate(site_shapes):
            for t,h in site_shapes[:i]:
                if g.intersection(h).area>100: issue('SITE_OVERLAP',f'{s["label"]} overlaps {t["label"]}')
        footprint=next(g for s,g in site_shapes if s['kind']=='building')
        for level_index,l in enumerate(levels):
            shapes={}; rooms=l['spaces']; walls={w['id']:w for w in l['walls']}; seen=set()
            for obj in [*rooms,*l['walls'],*l['objects'],*l['openings']]:
                assert obj['id'] not in seen,'Duplicate element ID'; seen.add(obj['id'])
            for s in rooms:
                g=poly(s); assert g.is_valid and g.area>0 and footprint.buffer(1).covers(g),f'Invalid or out-of-footprint room {s["name"]}'
                assert 2200<=s['ceiling_height_mm']<=6000,'Unsupported ceiling height'
                if s['kind']=='bedroom' and (g.area<8e6 or min(g.bounds[2]-g.bounds[0],g.bounds[3]-g.bounds[1])<2700): issue('BEDROOM_SIZE',f'{s["name"]} below concept minimum')
                for sid,h in shapes.items():
                    if h.intersection(g).area>100: issue('ROOM_OVERLAP',f'{s["name"]} overlaps {sid}')
                shapes[s['id']]=g
            def length(w): return math.hypot(w['end']['x']-w['start']['x'],w['end']['y']-w['start']['y'])
            for w in walls.values():
                assert 60<=w['thickness_mm']<=600 and (1000<=w['height_mm']<=1500 if w.get('railing') else 2200<=w['height_mm']<=6000) and length(w)>0,'Invalid wall dimensions'
                line=LineString([(w[k]['x'],w[k]['y']) for k in ('start','end')]); assert w['space_ids'] and all(sid in shapes and shapes[sid].boundary.buffer(1).covers(line) for sid in w['space_ids']),'Wall must follow room boundary'
            spans=defaultdict(list); connected=defaultdict(set); exterior=set()
            for a in l['openings']:
                w=walls[a['wall_id']]; start=a['offset_mm']; end=start+a['width_mm']; assert a['kind'] in ('door','window') and start>=0 and a['width_mm']>=500 and end<=length(w)+.01 and a['sill_mm']>=0 and a['height_mm']>0 and a['sill_mm']+a['height_mm']<=w['height_mm'],'Opening exceeds wall dimensions'
                assert a['space_id'] in w['space_ids'],'Opening room is not attached to wall'
                for lo,hi in spans[w['id']]:
                    if min(end,hi)-max(start,lo)>.01: issue('OPENING_OVERLAP','Openings overlap on '+w['id'])
                spans[w['id']].append((start,end))
                if a['kind']=='door':
                    owners=w['space_ids'];
                    if len(owners)==1: exterior.add(owners[0])
                    else:
                        for sid in owners: connected[sid].update(set(owners)-{sid})
            anchors=exterior|({s['id'] for s in rooms if s['kind']=='stairs'} if (multi_home(r) or p.get('shared_residential_policy')) and l['elevation_mm']>0 and p.get('suite_policy') else set())
            reachable=set(anchors); queue=list(anchors)
            while queue:
                for sid in connected[queue.pop()]-reachable: reachable.add(sid); queue.append(sid)
            for s in rooms:
                if s['kind']!='shaft' and s['id'] not in reachable: issue('NO_ACCESS',f'{s["name"]} has no modeled door path to an exterior opening')
            if p.get('shared_residential_policy'):
                byid={s['id']:s for s in rooms}
                expected_units=[u for u in b['units'] if u['level_id']==l['id']]
                unit_ids={u['id'] for u in expected_units}
                if len(expected_units)!=r.units_per_floor or len(unit_ids)!=len(expected_units): issue('UNIT_COUNT','Incorrect distinct apartment count')
                if any(s.get('unit_id') not in unit_ids and not s.get('common_area') for s in rooms): issue('UNIT_OWNERSHIP','Unassigned room on residential floor')
                common_ids={s['id'] for s in rooms if s.get('common_area')}
                lobbies={s['id'] for s in rooms if s.get('common_area') and s['kind']=='circulation'}
                if len(lobbies)!=1: issue('COMMON_LOBBY','Expected one shared arrival lobby')
                if level_index and exterior: issue('UPPER_EXTERIOR_DOOR','Upper residence floors must enter from the vertical core')
                if not level_index and exterior!=lobbies: issue('GROUND_ENTRY','Ground arrival must be through the common lobby')
                for sid in common_ids-lobbies:
                    if byid[sid]['kind'] in ('stairs','lift') and not connected[sid]&lobbies: issue('CORE_ACCESS','Vertical core must open to common lobby')
                for uid in unit_ids:
                    own={s['id'] for s in rooms if s.get('unit_id')==uid}
                    entries=[s for s in rooms if s['id'] in own and s.get('private_entry') and s['kind']=='circulation']
                    if len(entries)!=1: issue('PRIVATE_ENTRY','Each residence needs one private entrance'); continue
                    entry=entries[0]['id']
                    crossings={(sid,other) for sid in own for other in connected[sid] if other not in own}
                    if len(crossings)!=1 or not all(sid==entry and other in lobbies for sid,other in crossings): issue('UNIT_PRIVACY','Residence must have one independent entrance from common lobby')
                    reach={entry}; q=[entry]
                    while q:
                        for other in (connected[q.pop()]&own)-reach: reach.add(other); q.append(other)
                    if reach!=own: issue('UNIT_ACCESS','All private rooms must be reachable within their residence')
                    kinds=[byid[sid]['kind'] for sid in own]
                    if kinds.count('bedroom')!=r.bedrooms_per_unit or kinds.count('living')!=1 or kinds.count('kitchen')!=1 or kinds.count('utility')!=1 or not any(byid[sid]['kind']=='bathroom' and not byid[sid].get('suite_role') for sid in own): issue('UNIT_PROGRAM','Every residence requires its own full residential programme')
                    for sid in own:
                        if byid[sid].get('suite_id') and byid[sid]['suite_id'] not in own: issue('SUITE_OWNERSHIP','Private suite cannot cross residence boundaries')
            # Verify geometry and the door graph, not merely room names.
            if p.get('suite_policy')=='private-ensuite-balcony-v1':
                byid={s['id']:s for s in rooms}
                for bed in (s for s in rooms if s['kind']=='bedroom'):
                    bid=bed['id']; children=[s for s in rooms if s.get('suite_id')==bid and s['id']!=bid]
                    for role,kind in [('ensuite','bathroom'),('dress','dressing'),('balcony','balcony')]:
                        matches=[s for s in children if s.get('suite_role')==role and s['kind']==kind]
                        if len(matches)!=1: issue('SUITE_MISSING',f'{bed["name"]}: needs one private {role}'); continue
                        child=matches[0]; cid=child['id']
                        if connected[cid]!={bid} or cid in exterior: issue('SUITE_ACCESS',f'{child["name"]} must be accessible exclusively from its bedroom')
                        if role=='balcony':
                            if min(shapes[cid].bounds[2]-shapes[cid].bounds[0],shapes[cid].bounds[3]-shapes[cid].bounds[1])<1499: issue('BALCONY_DEPTH','Private balcony below nominal 1.5 m')
                            if not any(w.get('railing') and w['space_ids']==[cid] for w in walls.values()): issue('BALCONY_OPEN_AIR','Balcony lacks an exterior railing boundary')
                            if not any(a.get('glazed') and set(walls[a['wall_id']]['space_ids'])=={bid,cid} for a in l['openings']): issue('BALCONY_GLAZING','Missing direct glazed balcony access')
                    if not any(byid[x]['kind']=='circulation' for x in connected[bid]): issue('BEDROOM_ACCESS','Bedroom must open directly to circulation')
                    if any(byid[x]['kind']=='bedroom' for x in connected[bid]): issue('BEDROOM_THROUGH_ACCESS','Bedroom cannot be a route to another bedroom')
            placed=[]
            for f in l['objects']:
                x,y=f['center']['x'],f['center']['y']; w,d,h=f['width_mm'],f['depth_mm'],f['height_mm']; assert min(w,d,h)>0 and max(w,d,h)<12000,'Invalid furniture dimensions'; g=rotate(box(x-w/2,y-d/2,x+w/2,y+d/2),f['rotation_degrees'],origin=(x,y)); assert shapes[f['space_id']].buffer(-75).covers(g),'Furniture outside room or too close to wall'
                for other in placed:
                    if other.intersection(g).area>100: issue('FURNITURE_OVERLAP','Furniture footprints overlap')
                placed.append(g)
            if p.get('suite_policy')=='private-ensuite-balcony-v1':
                for bed in (s for s in rooms if s['kind']=='bedroom'):
                    bid=bed['id']; entries=[]; deck=[]
                    for a in l['openings']:
                        w=walls[a['wall_id']]
                        if a['kind']!='door' or bid not in w['space_ids']: continue
                        x1,y1,x2,y2=opening_line(w,a); point=((x1+x2)/2,(y1+y2)/2)
                        other=[byid[i] for i in w['space_ids'] if i!=bid]
                        if any(q['kind']=='circulation' for q in other): entries.append(point)
                        if any(q.get('suite_role')=='balcony' for q in other): deck.append(point)
                    if entries and deck:
                        route=LineString([entries[0],deck[0]]).buffer(350,cap_style=2).intersection(shapes[bid])
                        for f in l['objects']:
                            if f['space_id']!=bid: continue
                            x,y=f['center']['x'],f['center']['y']; w,d=f['width_mm'],f['depth_mm']
                            obj=rotate(box(x-w/2,y-d/2,x+w/2,y+d/2),f['rotation_degrees'],origin=(x,y))
                            if obj.intersection(route).area>100: issue('BALCONY_ROUTE_BLOCKED',f'{bed["name"]}: furniture obstructs direct balcony route')
            for staff in (s for s in rooms if s.get('amenity')=='servant_suite'):
                baths=[s for s in rooms if s.get('amenity')=='servant_bath' and s.get('unit_id')==staff.get('unit_id')]
                if len(baths)!=1 or connected[baths[0]['id']]!={staff['id']} or baths[0]['id'] in exterior: issue('SERVANT_ACCESS','Servant ensuite must open exclusively into the servant room')
            window_rooms={sid for a in l['openings'] if a['kind']=='window' or a.get('glazed') for sid in walls[a['wall_id']]['space_ids']}
            unlit=[s['name'] for s in rooms if s['kind'] in ('bedroom','living','kitchen') and s['id'] not in window_rooms]
            if unlit: issue('DAYLIGHT_REVIEW',f'{l["name"]}: review daylight/ventilation for '+', '.join(unlit),'warning')
        if r.swimming_pool=='required' and sum(s['kind']=='pool' for s,g in site_shapes)!=1: issue('POOL_MISSING','Required outdoor pool allowance missing')
        for f,l in enumerate(levels):
            if r.property_type=='mixed_use' and f==0: continue
            for key,(_,kind) in AMENITIES.items():
                if getattr(r,key)!='required': continue
                if key=='private_terrace' and f!=r.floors-1: continue
                if multi_home(r) and key!='private_terrace' and f!=0: continue
                for u in (u for u in b['units'] if u['level_id']==l['id'] and u['kind']=='residence'):
                    own=[s for s in l['spaces'] if s.get('unit_id')==u['id']]
                    actual='servant_room' if kind=='servant_suite' else kind
                    if sum(s['kind']==actual for s in own)!=1: issue('AMENITY_MISSING',f'{l["name"]}: required {key} missing or duplicated')
                    if key=='servant_suite' and sum(s.get('amenity')=='servant_bath' for s in own)!=1: issue('AMENITY_MISSING','Required servant ensuite missing')
        if p.get('suite_policy')=='private-ensuite-balcony-v1':
            for f,l in enumerate(levels):
                expected=0 if r.property_type=='mixed_use' and f==0 else len(floor_beds(r,f))*r.units_per_floor
                if sum(s['kind']=='bedroom' for s in l['spaces'])!=expected: issue('BEDROOM_COUNT',f'{l["name"]}: bedroom programme count mismatch')
            if r.floors>1:
                cores=[[poly(s) for s in l['spaces'] if s['kind']=='stairs'] for l in levels]
                if any(len(c)!=1 for c in cores) or any(not c[0].equals(cores[0][0]) for c in cores if c and cores[0]): issue('STAIR_ALIGNMENT','Stair cores must stack on all levels')
        if p.get('shared_residential_policy') and len(levels)>1:
            def stack(l):
                return sorted((s['kind'],tuple(round(x,2) for x in poly(s).bounds)) for s in l['spaces'] if s.get('common_area') or s['kind'] in ('bathroom','kitchen','utility'))
            if any(stack(l)!=stack(levels[0]) for l in levels[1:]): issue('SERVICE_STACK','Common cores and wet-room allowances must stack across independent floors')
        issue('CONCEPT_ONLY','Verify actual setbacks, structure, stair design, daylight, accessibility and local building rules separately.','warning')
    except (KeyError,TypeError,ValueError,AssertionError,IndexError,StopIteration,AttributeError,ArithmeticError) as exc: issue('INVALID_PROJECT',str(exc) or 'Missing or invalid project geometry')
    errors=sum(i['severity']=='error' for i in issues); return {'valid':errors==0,'errors':errors,'warnings':len(issues)-errors,'issues':issues}

def alternatives(r):
    order={'auto':[0,1,2,3,4,5,6,7,8,9],'linear':[0,4,8,12,16], 'opposed':[1,5,9,13,17], 'wing':[2,6,10,14,18], 'irregular':[3,7,11,15,19], 'corner_core':list(range(5))}[r.layout_strategy]
    out=[]; failures=[]; signatures=set(); attempts=0
    candidates=[(v,r.layout_strategy=='corner_core') for v in order]
    if r.layout_strategy=='auto' and r.property_type in SHARED and r.units_per_floor==1 and r.bedrooms_per_unit==3:
        candidates += [(v,True) for v in range(5)]
    for variant,corner in candidates:
        if corner and out and r.layout_strategy=='auto' and out[0]['project']['planning_profile']!='corner-core-concept-v1': break
        attempts+=1
        try:
            p=generate(r,variant,compact_corner=corner); report=audit(p)
            if not report['valid']: raise PlanningError('; '.join(i['message'] for i in report['issues'] if i['severity']=='error'))
            signature=str([(s['name'],s['polygon']) for s in p['buildings'][0]['plan']['levels'][-1]['spaces']]);
            if signature in signatures: continue
            signatures.add(signature)
            privacy=assess(p)
            total=max(1,privacy['bedrooms'])
            score=max(0,round(suite_quality_score(p)-5*report['warnings']-20*privacy['shared_bedroom_wall_pairs']/total-20*(1-privacy['bedrooms_with_modeled_windows']/total)))
            p['design_notes'].append(f"Privacy review: {privacy['shared_bedroom_wall_pairs']} shared bedroom-wall pairs; {privacy['bedrooms_with_modeled_windows']}/{privacy['bedrooms']} bedrooms have modeled windows.")
            out.append({'project':p,'report':report,'strategy':'Compact corner core (concept)' if corner else ['Linear','Opposed','Wing arrangement','Reversed wings'][variant%4],'score':score,'privacy_review':privacy})
        except PlanningError as exc: failures.append(str(exc))
    if not out: raise PlanningError(failures[0] if failures else 'No feasible alternative')
    out.sort(key=lambda a:(a['privacy_review']['shared_bedroom_wall_pairs'],-a['score']))
    out=out[:r.alternatives]
    return {'alternatives':out,'candidates_tested':attempts,'attempts':attempts,'limitations':LIMITATIONS+(['Irregular mode varies room arrangement; no non-rectangular footprints.'] if r.layout_strategy=='irregular' else [])+([f'Only {len(out)} valid alternatives found.'] if len(out)<r.alternatives else [])}

def select_level(p,level_id=None,building_id=None):
    b=p['buildings'][0]
    if building_id and building_id!=b['id']: raise ValueError('Unknown building')
    l=next((l for l in b['plan']['levels'] if l['id']==level_id),None) if level_id else b['plan']['levels'][0]
    if l is None: raise ValueError('Unknown level')
    return l

def opening_line(w,a):
    s,e=w['start'],w['end']; dx,dy=e['x']-s['x'],e['y']-s['y']; length=math.hypot(dx,dy); ux,uy=dx/length,dy/length
    return (s['x']+ux*a['offset_mm'],s['y']+uy*a['offset_mm'],s['x']+ux*(a['offset_mm']+a['width_mm']),s['y']+uy*(a['offset_mm']+a['width_mm']))

def render_svg(p,view='floor',level_id=None,building_id=None,style='technical'):
    r=p['request']; W,D=r['plot_width_mm'],r['plot_depth_mm']; l=select_level(p,level_id,building_id)
    bounds=next(poly(s).bounds for s in p['site_areas'] if s['kind']=='building');
    if p.get('planning_profile') in ('compact-v1','shared-residential-v1') and l['spaces']:
        bs=[poly(s).bounds for s in l['spaces']]; bounds=(min(b[0] for b in bs),min(b[1] for b in bs),max(b[2] for b in bs),max(b[3] for b in bs))
    x,y,X,Y=(0,0,W,D) if view=='site' else bounds
    pad=max(X-x,Y-y)*.085; fs=max(220,min(550,max(X-x,Y-y)/65)); esc=lambda x:html.escape(str(x),quote=True)
    parts=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x-pad} {y-pad} {X-x+2*pad} {Y-y+2*pad}" font-family="Arial,sans-serif" font-size="{fs}"><rect x="{x-pad}" y="{y-pad}" width="{X-x+2*pad}" height="{Y-y+2*pad}" fill="#fff"/>']
    def polygon(s,fill,stroke='#344957',sw=40): return f'<polygon data-id="{esc(s["id"])}" points="'+ ' '.join(f'{q["x"]},{q["y"]}' for q in s['polygon'])+f'" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>'
    def line(a,b,c,d,color='#273b49',sw=45,extra=''): return f'<line x1="{a}" y1="{b}" x2="{c}" y2="{d}" stroke="{color}" stroke-width="{sw}" {extra}/>'
    def text(x,y,t,size=fs): return f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="middle" fill="#203747">{esc(t)}</text>'
    if view=='site':
        parts.append(f'<rect x="0" y="0" width="{W}" height="{D}" fill="#f7f9f8" stroke="#536b70" stroke-width="70" stroke-dasharray="180 100"/>')
        for s in p['site_areas']:
            parts.append(polygon(s,{'building':'#dbe8ec','lawn':'#cde4ce','parking':'#e8e9e8','garage':'#e7d9c5','pool':'#a9dcea'}.get(s['kind'],'#eee'))); g=poly(s); parts.append(text(g.centroid.x,g.centroid.y,s['label']))
    else:
        palette={'bedroom':'#eae0d5','living':'#dce9df','bathroom':'#dcebf3','kitchen':'#eee7d8','circulation':'#f1f4f5','stairs':'#e4e6e9','lift':'#e4e6e9','shaft':'#e4e6e9','commercial':'#dce9df','balcony':'#e1e9df','terrace':'#e1e9df','dressing':'#eee9df','office':'#e4e9f2','puja':'#f5e9cc','family_lounge':'#dce9df','servant_room':'#eae0d5','flex_space':'#e8eaf0'}
        for s in l['spaces']:
            parts.append(polygon(s,palette.get(s['kind'],'#fff') if style=='presentation' else '#f9faf9',sw=15))
            if s['kind']=='stairs':
                a,b,c,d=poly(s).bounds
                for i in range(1,11): parts.append(line(a+150,b+(d-b)*i/11,c-150,b+(d-b)*i/11,'#82929b',35))
        for w in l['walls']:
            a,b=w['start'],w['end']; parts.append(line(a['x'],a['y'],b['x'],b['y'],'#77939a' if w.get('railing') else '#263e4b',w['thickness_mm'],f'data-id="{esc(w["id"])}"'))
        parts.append('<g id="layer-openings">'); walls={w['id']:w for w in l['walls']}
        for a in l['openings']:
            w=walls[a['wall_id']]; x1,y1,x2,y2=opening_line(w,a); parts.append(line(x1,y1,x2,y2,'white',w['thickness_mm']+30,f'data-id="{esc(a["id"])}"'))
            if a['kind']=='window' or a.get('glazed') or a.get('sliding'): parts.append(line(x1,y1,x2,y2,'#4e9fbe' if a['kind']=='window' or a.get('glazed') else '#82929b',85))
            else:
                dx,dy=x2-x1,y2-y1; sign=1 if a['swing']=='left' else -1
                if a['hinge']=='end': x1,y1,x2,y2=x2,y2,x1,y1; dx,dy=-dx,-dy
                ex,ey=x1-sign*dy,y1+sign*dx; parts.append(line(x1,y1,ex,ey,'#577078',35)); parts.append(f'<path d="M {x2} {y2} A {a["width_mm"]} {a["width_mm"]} 0 0 {1 if sign==1 else 0} {ex} {ey}" stroke="#82929b" stroke-width="25" fill="none"/>')
        parts.append('</g><g id="layer-objects">')
        for f in l['objects']:
            a,b=f['center']['x'],f['center']['y']; w,d=f['width_mm'],f['depth_mm']; parts.append(f'<g data-id="{esc(f["id"])}" transform="rotate({f["rotation_degrees"]} {a} {b})"><rect x="{a-w/2}" y="{b-d/2}" width="{w}" height="{d}" rx="90" fill="#d9d3c9" stroke="#6e7b80" stroke-width="35"/>')
            if f['kind']=='bed':
                for j in (0,1): parts.append(f'<rect x="{a-w/2+100+j*w/2}" y="{b-d/2+100}" width="{w/2-180}" height="350" rx="60" fill="#fff" stroke="#88959c" stroke-width="20"/>')
            parts.append('</g>')
        parts.append('</g><g id="layer-labels">')
        for s in l['spaces']:
            g=poly(s); a,b,c,d=g.bounds; label=s['name']; yy=g.centroid.y
            if p.get('planning_profile') in ('compact-v1','shared-residential-v1'):
                # Compact drawing labels only; the full canonical room names remain in the inspector.
                if s.get('suite_role') in ('ensuite','dress','balcony'):
                    number=re.search(r'Bedroom (\d+)',label)
                    suffix=(' M' if label.startswith('Master') else ' '+number.group(1) if number else '')
                    unit_suffix=' · '+label.split(' · ')[-1] if ' · ' in label else ''
                    label={'ensuite':'Bath','dress':'Dress','balcony':'Balcony'}[s['suite_role']]+suffix+unit_suffix
                elif s['kind']=='bedroom': yy=b+min(1450,(d-b)*.34)
                elif s['kind']=='circulation' and 'passage' in label: label=('Home '+label.split()[1]+' entry' if p.get('shared_residential_policy') else 'Passage')
            size=min(fs,max(140,(c-a)/max(5,len(label))*1.7)); parts.append(text(g.centroid.x,yy+size*.35,label,size))
            if s['kind']!='circulation': parts.append(text(g.centroid.x,yy+size*1.6,f'{ft(c-a)} × {ft(d-b)}',size*.78))
        parts.append('</g>')
    parts.append('<g id="layer-dimensions">'); parts.extend([line(x,y-pad*.4,X,y-pad*.4),line(x,y-pad*.55,x,y-pad*.25),line(X,y-pad*.55,X,y-pad*.25),text((x+X)/2,y-pad*.52,ft(X-x)),text((x+X)/2,Y+pad*.5,f'{ft(Y-y)} depth · schematic')]); parts.append('</g></svg>'); return ''.join(parts)
