"""Schematic section cut through the original room geometry; same mm model coordinates."""
from html import escape
from shapely.geometry import LineString
from layout_engine import poly
from .analysis import levels, number

def section_svg(project, axis='x', cut_mm=None):
    if axis not in ('x','y'): raise ValueError('axis must be x or y')
    r=project['request']; w=r['plot_width_mm']; d=r['plot_depth_mm']; fixed=w if axis=='x' else d; span=d if axis=='x' else w
    cut=number(fixed/2 if cut_mm is None else cut_mm,'cut_mm',0,fixed)
    line=LineString([(cut,0),(cut,d)] if axis=='x' else [(0,cut),(w,cut)])
    ls=levels(project); top=max(l['elevation_mm']+max([s['ceiling_height_mm'] for s in l['spaces']]+[0]) for l in ls)
    margin=1800; H=top+margin*2
    out=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{-margin} {-margin} {span+2*margin} {H}"><rect x="{-margin}" y="{-margin}" width="{span+2*margin}" height="{H}" fill="white"/>',f'<text x="0" y="-850" font-size="350">SCHEMATIC SECTION | {axis.upper()} = {cut:.0f} mm</text><text x="0" y="-400" font-size="220">Room volumes only — not construction or structural documentation</text>']
    for l in ls:
        z=l['elevation_mm']; y=top-z
        out.append(f'<line x1="0" y1="{y}" x2="{span}" y2="{y}" stroke="#777" stroke-width="12" stroke-dasharray="80 50"/><text x="{-margin+40}" y="{y-60}" font-size="220">+{z/1000:g} m</text>')
        for s in l['spaces']:
            g=poly(s).intersection(line)
            parts=[g] if g.geom_type=='LineString' else list(g.geoms) if hasattr(g,'geoms') else []
            for part in parts:
                if part.geom_type!='LineString' or part.length<1: continue
                x0,y0,x1,y1=part.bounds; start,end=(y0,y1) if axis=='x' else (x0,x1); ht=s['ceiling_height_mm']; name=escape(s['name'][:64]); textsize=min(210,(end-start)/max(4,len(name)*.6))
                out.append(f'<rect x="{start}" y="{y-ht}" width="{end-start}" height="{ht}" fill="#eaf0f5" stroke="#263c50" stroke-width="15"/><text x="{(start+end)/2}" y="{y-ht/2}" text-anchor="middle" font-size="{textsize}">{name}</text>')
    return ''.join(out)+'</svg>'

def elevation_svg(project, side='front'):
    """Orthographic envelope silhouette, not hidden-line facade documentation."""
    from shapely.ops import unary_union
    if side not in ('front','rear','left','right'): raise ValueError('Unknown side')
    ls=levels(project); r=project['request']; along_x=side in ('front','rear'); span=r['plot_width_mm'] if along_x else r['plot_depth_mm']; top=max(l['elevation_mm']+max([s['ceiling_height_mm'] for s in l['spaces']]+[0]) for l in ls)
    from shapely.geometry import box
    pieces=[]
    for l in ls:
        for s in l['spaces']:
            if s['kind'] in ('balcony','terrace'): continue
            a,b,c,d=poly(s).bounds; lo,hi=(a,c) if along_x else (b,d)
            if side in ('rear','left'): lo,hi=span-hi,span-lo
            pieces.append(box(lo,top-l['elevation_mm']-s['ceiling_height_mm'],hi,top-l['elevation_mm']))
    silhouette=unary_union(pieces); margin=1800
    out=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{-margin} {-margin} {span+2*margin} {top+2*margin}"><rect x="{-margin}" y="{-margin}" width="{span+2*margin}" height="{top+2*margin}" fill="white"/>',f'<text x="0" y="-850" font-size="350">{side.upper()} MASSING ELEVATION</text><text x="0" y="-400" font-size="220">Projection of enclosed room volumes; facade openings and details omitted</text>']
    for g in ([silhouette] if silhouette.geom_type=='Polygon' else silhouette.geoms):
        if g.geom_type!='Polygon': continue
        rings=[g.exterior,*g.interiors]; path=' '.join('M '+' L '.join(f'{x:.3f},{y:.3f}' for x,y in ring.coords)+' Z' for ring in rings)
        out.append(f'<path d="{path}" fill-rule="evenodd" fill="#eaf0f5" stroke="#263c50" stroke-width="22"/>')
    for l in ls:
        y=top-l['elevation_mm']; out.append(f'<line x1="0" y1="{y}" x2="{span}" y2="{y}" stroke="#777" stroke-width="12" stroke-dasharray="80 50"/><text x="{-margin+40}" y="{y-60}" font-size="220">+{l["elevation_mm"]/1000:g} m</text>')
    return ''.join(out)+'</svg>'
