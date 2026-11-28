"""Civil-style drawing presentation. Does not change the canonical plan or audit.
All plan geometry stays in model millimetres; only text and sheet composition are added.
"""
from collections import defaultdict
from fractions import Fraction
import html, math, re, textwrap
from shapely.geometry import box
from layout_engine import select_level, opening_line, poly


def imperial(mm):
    """Display nominal model dimensions to nearest 1/8 inch, without changing geometry."""
    ticks=round(float(mm)*8/25.4); feet, rem=divmod(ticks,96); inches, frac=divmod(rem,8)
    f=(' '+str(Fraction(frac,8))) if frac else ''
    return f"{feet}'-{inches}{f}\""


def short_name(s):
    n=s['name']; n=n.replace('Master bedroom','Master bed').replace('Master Bedroom','Master bed')
    return n


def opening_schedule(level):
    rooms={s['id']:s['name'] for s in level['spaces']}; walls={w['id']:w for w in level['walls']}
    groups={}; tags={}; count=defaultdict(int)
    for a in level['openings']:
        prefix='W' if a['kind']=='window' else 'SD' if a.get('sliding') else 'D'
        key=(prefix,a['kind'],bool(a.get('sliding')),bool(a.get('glazed')),a['width_mm'],a['height_mm'],a['sill_mm'])
        if key not in groups:
            count[prefix]+=1; groups[key]={'tag':f'{prefix}{count[prefix]}','kind':a['kind'],'width_mm':a['width_mm'],'height_mm':a['height_mm'],'sill_mm':a['sill_mm'],'lintel_mm':a['sill_mm']+a['height_mm'],'locations':[],'opening_ids':[],'material':'Not specified'}
        g=groups[key]; tags[a['id']]=g['tag']; g['opening_ids'].append(a['id']); ids=[a.get('space_id')] if a.get('space_id') in rooms else walls[a['wall_id']]['space_ids']; g['locations'].extend(rooms[i] for i in ids if i in rooms)
    rows=sorted(groups.values(),key=lambda g:({'D':0,'SD':1,'W':2}[re.match(r'[A-Z]+',g['tag'])[0]],int(re.search(r'\d+',g['tag'])[0])))
    for g in rows: g['quantity']=len(g['opening_ids']); g['locations']=list(dict.fromkeys(g['locations']))
    return rows,tags


def render_civil(p,level_id=None,building_id=None,sheet=True):
    l=select_level(p,level_id,building_id); rooms=l['spaces']; bounds=[poly(s).bounds for s in rooms]; x,y,X,Y=min(b[0] for b in bounds),min(b[1] for b in bounds),max(b[2] for b in bounds),max(b[3] for b in bounds)
    W,H=X-x,Y-y; rows,tags=opening_schedule(l); esc=lambda v:html.escape(str(v),quote=True)
    fs=190; pad=1650; planw=W+2*pad; planh=H+2*pad
    # Model translation only, no rescaling or geometry modifications.
    sx,sy=pad-x,pad-y
    margin=320; tablew=11500; tablex=planw+margin; rowh=560; tabley=2000
    # Long location lists wrap onto additional rows, never truncate.
    wrapped=[textwrap.wrap(', '.join(g['locations']),width=36,break_long_words=True,break_on_hyphens=False) or ['-'] for g in rows]
    tableh=500+sum(max(rowh,230+len(v)*230) for v in wrapped)+450
    width=planw+tablew+2*margin if sheet else planw
    bodyh=max(planh,tabley+tableh+margin) if sheet else planh
    if sheet: tabley=max(tabley,bodyh-tableh-550)
    footer=1750 if sheet else 0; height=bodyh+footer+2*margin if sheet else bodyh
    parts=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" font-family="Arial,sans-serif" font-size="{fs}" data-drawing-style="civil" data-model-units="mm"><rect width="{width}" height="{height}" fill="white"/>']
    def line(a,b,c,d,color='#222',sw=18,extra=''): return f'<line x1="{a}" y1="{b}" x2="{c}" y2="{d}" stroke="{color}" stroke-width="{sw}" {extra}/>'
    def text(a,b,t,size=fs,anchor='middle',color='#171717',extra=''): return f'<text x="{a}" y="{b}" font-size="{size}" text-anchor="{anchor}" fill="{color}" {extra}>{esc(t)}</text>'
    def rect(a,b,w,h,fill='none',stroke='#333',sw=18,extra=''): return f'<rect x="{a}" y="{b}" width="{w}" height="{h}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" {extra}/>'
    def dim(a,b,c,d,offset,vertical=False):
        # Thin dimension line, diagonal ticks and extensions; value is model distance.
        if vertical:
            z=a+offset; v=[line(a,b,z+(80 if offset>0 else -80),b,'#555',12),line(c,d,z+(80 if offset>0 else -80),d,'#555',12),line(z,b,z,d,'#444',15)]
            for yy in (b,d): v.append(line(z-65,yy+65,z+65,yy-65,'#222',20))
            v.append(text(z-75,(b+d)/2,imperial(abs(d-b)),150,extra=f'transform="rotate(-90 {z-75} {(b+d)/2})"'))
        else:
            z=b+offset; v=[line(a,b,a,z+(80 if offset>0 else -80),'#555',12),line(c,d,c,z+(80 if offset>0 else -80),'#555',12),line(a,z,c,z,'#444',15)]
            for xx in (a,c): v.append(line(xx-65,z+65,xx+65,z-65,'#222',20))
            v.append(text((a+c)/2,z-75,imperial(abs(c-a)),150))
        return ''.join(v)
    if sheet:
        parts.extend([rect(100,100,width-200,height-200,sw=32),rect(190,190,width-380,height-380,sw=12)])
    parts.append(f'<g id="civil-plan" transform="translate({sx} {sy})">')
    for s in rooms:
        # Even-odd fill retains holes; selection IDs match the existing editor.
        path=' '.join('M '+' L '.join(f'{v["x"]} {v["y"]}' for v in ring)+' Z' for ring in [s['polygon'],*s.get('holes',[])])
        parts.append(f'<path d="{path}" fill="white" fill-rule="evenodd" stroke="#888" stroke-width="9" data-id="{esc(s["id"])}"/>')
        a,b,c,d=poly(s).bounds
        if s['kind']=='stairs':
            for i in range(1,11): parts.append(line(a+130,b+(d-b)*i/11,c-130,b+(d-b)*i/11,'#666',16))
            parts.extend([line((a+c)/2,d-220,(a+c)/2,b+250,'#444',22),line((a+c)/2,b+250,(a+c)/2-100,b+430,'#444',22),line((a+c)/2,b+250,(a+c)/2+100,b+430,'#444',22),text((a+c)/2+230,b+420,'UP',140)])
        elif s['kind'] in ('lift','shaft'):
            parts.extend([line(a+100,b+100,c-100,d-100,'#aaa',12,'stroke-dasharray="75 55"'),line(a+100,d-100,c-100,b+100,'#aaa',12,'stroke-dasharray="75 55"')])
    for w in l['walls']:
        a,b=w['start'],w['end']; t=w['thickness_mm']; args=(a['x'],a['y'],b['x'],b['y']); extra=f'data-id="{esc(w["id"])}" stroke-linecap="butt"'
        if w.get('railing'):
            parts.extend([line(*args,'#333',t,extra),line(*args,'white',max(8,t-28),extra)])
        else:
            parts.extend([line(*args,'#222',t,extra),line(*args,'#d4d4d4',max(8,t-35),extra)])
    parts.append('<g id="layer-objects">')
    for f in l['objects']:
        a,b=f['center']['x'],f['center']['y']; w,d=f['width_mm'],f['depth_mm']; u,v=a-w/2,b-d/2; k=f['kind']; parts.append(f'<g data-id="{esc(f["id"])}" transform="rotate({f["rotation_degrees"]} {a} {b})">'); parts.append(rect(u,v,w,d,'white','#777',18,'rx="35"'))
        if k=='bed':
            for j in (0,1): parts.append(rect(u+w*.07+j*w*.47,v+d*.055,w*.39,d*.20,'white','#888',14,'rx="35"'))
            parts.append(rect(u+w*.045,v+d*.32,w*.91,d*.62,'none','#999',12))
        elif k in ('sofa','chair'):
            parts.append(rect(u+w*.1,v+d*.18,w*.8,d*.68,'none','#999',14,'rx="35"'))
            if k=='sofa': parts.append(line(a,v+d*.18,a,v+d*.86,'#999',12))
        elif k in ('counter','vanity','wardrobe'):
            parts.append(line(u,v+d*.25,u+w,v+d*.25,'#aaa',12))
            if k=='wardrobe':
                for i in range(1,5): parts.append(line(u+w*i/5,v,u+w*i/5,v+d,'#aaa',10))
        elif k in ('toilet','wc','sink'):
            parts.append(f'<ellipse cx="{a}" cy="{b}" rx="{w*.30}" ry="{d*.33}" fill="none" stroke="#999" stroke-width="13"/>')
        parts.append('</g>')
    parts.append('</g><g id="layer-openings">'); walls={w['id']:w for w in l['walls']}; roommap={s['id']:s for s in rooms}; tagparts=[]; tagboxes=[]
    for a in l['openings']:
        w=walls[a['wall_id']]; x1,y1,x2,y2=opening_line(w,a); t=w['thickness_mm']; oid=esc(a['id']); parts.append(line(x1,y1,x2,y2,'white',t+26,f'data-id="{oid}"'))
        dx,dy=x2-x1,y2-y1; L=math.hypot(dx,dy); nx,ny=-dy/L,dx/L
        if a['kind']=='window' or a.get('glazed') or a.get('sliding'):
            for off in (-t*.33,0,t*.33): parts.append(line(x1+nx*off,y1+ny*off,x2+nx*off,y2+ny*off,'#444',16,f'data-id="{oid}"'))
            for xx,yy in [(x1,y1),(x2,y2)]: parts.append(line(xx-nx*t/2,yy-ny*t/2,xx+nx*t/2,yy+ny*t/2,'#333',22))
            if a.get('sliding'): parts.append(line((x1+x2)/2-nx*t*.33,(y1+y2)/2-ny*t*.33,(x1+x2)/2+nx*t*.33,(y1+y2)/2+ny*t*.33,'#333',20))
        elif a.get('hinge') in ('start','end') and a.get('swing') in ('left','right'):
            sign=1 if a['swing']=='left' else -1
            hx,hy,tx,ty=(x1,y1,x2,y2) if a['hinge']=='start' else (x2,y2,x1,y1)
            ex,ey=hx-sign*(ty-hy),hy+sign*(tx-hx)
            parts.extend([line(hx,hy,ex,ey,'#333',25,f'data-id="{oid}"'),f'<path d="M {tx} {ty} A {L} {L} 0 0 {int(sign==1)} {ex} {ey}" stroke="#555" stroke-width="14" fill="none" data-id="{oid}"/>'])
        # tag on owner side, outside the opening itself. No alteration of its position.
        mx,my=(x1+x2)/2,(y1+y2)/2; s=roommap.get(a.get('space_id')); g=poly(s) if s else None
        sign=1 if not g or (g.centroid.x-mx)*nx+(g.centroid.y-my)*ny>=0 else -1
        tx,ty=mx+sign*nx*(t/2+225),my+sign*ny*(t/2+225)
        tagboxes.append(box(tx-175,ty-120,tx+175,ty+120))
        tagparts.extend([rect(tx-150,ty-96,300,192,'white','#ad2929',16,'rx="80"'),text(tx,ty+48,tags[a['id']],137,color='#8d2020',extra=f'data-id="{oid}"')])
    parts.extend(tagparts); parts.append('</g><g id="layer-labels">')
    furniture=defaultdict(list)
    for f in l['objects']:
        a,b=f['center']['x'],f['center']['y']; w,d=f['width_mm'],f['depth_mm']; furniture[f['space_id']].append(box(a-w/2,b-d/2,a+w/2,b+d/2))
    for s in rooms:
        g=poly(s); a,b,c,d=g.bounds; name=short_name(s).upper(); size=min(fs,max(100,(c-a)*1.65/max(10,len(name))))
        label=imperial(c-a)+' x '+imperial(d-b)
        if abs(g.area-(c-a)*(d-b))>1: label+=' (bounds)'
        size=min(size,max(100,(c-a)*1.6/len(label)))
        # Choose a label location with minimal furniture overlap; not a geometry edit.
        candidates=[(g.centroid.x,b+(d-b)*q) for q in (.5,.25,.75,.14,.86,.38,.62)]
        tw=min((c-a)*.95,max(len(name)*size*.52,len(label)*size*.43)); th=size*2.4
        def score(pos):
            xx,yy=pos; area=box(xx-tw/2,yy-th/2,xx+tw/2,yy+th/2); return area.difference(g).area*10+sum(area.intersection(f).area for f in furniture[s['id']])+4*sum(area.intersection(t).area for t in tagboxes)
        xx,yy=min(candidates,key=score); parts.append(rect(xx-tw/2-20,yy-th/2,tw+40,th,'white','none',0,'fill-opacity="0.90"')); parts.append(text(xx,yy-size*.15,name,size,extra=f'data-id="{esc(s["id"])}"')); parts.append(text(xx,yy+size*.85,label,size*.82))
    parts.append('</g><g id="layer-dimensions">')
    parts.extend([dim(x,y,X,y,-1200),dim(x,Y,X,Y,1050),dim(x,y,x,Y,-1050,True),dim(X,y,X,Y,1050,True)])
    # Exterior dimension chains for boundary-facing rooms; skip tiny spans rather than clutter.
    for horizontal,edge,offset in [(True,y,-620),(True,Y,620),(False,x,-590),(False,X,590)]:
        cuts={x,X} if horizontal else {y,Y}
        for a,b,c,d in bounds:
            if abs((b if edge==y else d)-edge)<.02 and horizontal: cuts.update((a,c))
            elif not horizontal and abs((a if edge==x else c)-edge)<.02: cuts.update((b,d))
        ordered=sorted(cuts)
        for lo,hi in zip(ordered,ordered[1:]):
            if hi-lo<750: continue
            parts.append(dim(lo,edge,hi,edge,offset) if horizontal else dim(edge,lo,edge,hi,offset,True))
    parts.append('</g></g>')
    if sheet:
        parts.append(text(tablex,tabley-370,'CIVIL OPENING SCHEDULE',270,'start',extra='font-weight="bold"'))
        cols=[0,760,3040,4660,6280,6820,10480,11500]; heads=['TAG','OPENING W x H','SILL','LINTEL','QTY','LOCATION','MATERIAL']; yy=tabley
        parts.append(rect(tablex,yy,tablew,500,'#ededed','#333',18))
        for i,h in enumerate(heads): parts.append(text(tablex+(cols[i]+cols[i+1])/2,yy+315,h,143,extra='font-weight="bold"'))
        yy+=500
        for g,loc in zip(rows,wrapped):
            rh=max(rowh,230+len(loc)*230); parts.append(rect(tablex,yy,tablew,rh,'white','#333',15)); vals=[g['tag'],imperial(g['width_mm'])+' x '+imperial(g['height_mm']),imperial(g['sill_mm']),imperial(g['lintel_mm']),str(g['quantity'])]
            for i,vv in enumerate(vals): parts.append(text(tablex+(cols[i]+cols[i+1])/2,yy+315,vv,150))
            for i,vv in enumerate(loc): parts.append(text(tablex+cols[5]+90,yy+230+i*230,vv,145,'start'))
            parts.extend([text(tablex+(cols[6]+cols[7])/2,yy+235,'Not',145),text(tablex+(cols[6]+cols[7])/2,yy+440,'specified',145)])
            for c in cols[1:-1]: parts.append(line(tablex+c,yy,tablex+c,yy+rh,'#444',13))
            yy+=rh
        for c in cols[1:-1]: parts.append(line(tablex+c,tabley,tablex+c,tabley+500,'#444',13))
        parts.append(text(tablex,yy+280,f'Total modeled openings: {len(l["openings"])}. Tags group equal modeled opening types and sizes.',155,'start'))
        # North arrow explicitly honors Vastu orientation; never invent north.
        angle=p['request'].get('north_angle_degrees'); cx,cy=tablex+600,yy+1050
        cy=tabley-1050 if tabley>1800 else yy+1050
        if cy+500<bodyh:
            parts.append(f'<circle cx="{cx}" cy="{cy}" r="340" fill="none" stroke="#333" stroke-width="18"/>')
            if angle is not None:
                parts.append(f'<g transform="rotate({angle} {cx} {cy})">'+line(cx,cy+270,cx,cy-270,'#222',25)+f'<path d="M {cx} {cy-310} l -85 160 h 170 Z" fill="#222"/></g>'); parts.append(text(cx+500,cy+40,f'NORTH: {angle:g}° clockwise from drawing top',180,'start'))
            else: parts.append(text(cx,cy+65,'?',240)); parts.append(text(cx+500,cy+40,'NORTH NOT SPECIFIED — set in Vastu audit',180,'start'))
        fy=bodyh+margin; parts.append(line(190,fy,width-190,fy,'#222',30)); parts.append(text(380,fy+350,'NOTES / CONCEPT DRAWING',205,'start',extra='font-weight="bold"'))
        notes=['Do not scale drawing. Dimensions rounded to nearest 1/8 inch; model remains in mm.','Room sizes are nominal bounding dimensions, not verified clear internal dimensions.','Stairs, lift, shaft and furniture are schematic; structure and materials are not specified.','Verify site, services, structure and local requirements with qualified professionals.']
        for i,n in enumerate(notes): parts.append(text(380,fy+620+i*245,n,165,'start'))
        bx=max(planw,width*.57); parts.append(line(bx,fy,bx,height-190,'#222',20)); parts.append(text(bx+220,fy+350,'RESIDENTIAL LAYOUT STUDIO',250,'start',extra='font-weight="bold"')); parts.append(text(bx+220,fy+710,l['name'].upper()+' — CIVIL PLAN',235,'start')); parts.append(text(bx+220,fy+1040,f'DRAWING: {l["id"]}-CIVIL  |  SCALE: NTS  |  REV: CONCEPT',180,'start')); parts.append(text(bx+220,fy+1370,'NOT FOR CONSTRUCTION / NOT AN APPROVAL DRAWING',180,'start',color='#982828',extra='font-weight="bold"'))
    parts.append('</svg>'); return ''.join(parts)
