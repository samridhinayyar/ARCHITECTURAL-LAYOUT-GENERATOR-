"""Standalone Layout Generator. Start with python archlayout.py."""
from pathlib import Path
import io, json, math, re, os
from collections import defaultdict
from fastapi import FastAPI, HTTPException, Body, Request
from fastapi.responses import FileResponse, Response, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
import ezdxf
import numpy as np
import trimesh
from layout_engine import PropertyRequest, PlanningError, alternatives, audit, render_svg, select_level, opening_line, poly

ROOT=Path(__file__).resolve().parent
app=FastAPI(title='Layout Generator – Standalone',version='1.0.0',docs_url=None,redoc_url=None,openapi_url=None)
app.mount('/static',StaticFiles(directory=ROOT/'static'),name='static')

@app.middleware('http')
async def body_limit(request: Request, call_next):
    if request.method in ('POST','PUT','PATCH'):
        try:
            if int(request.headers.get('content-length','0'))>12_000_000: return JSONResponse({'detail':'Request exceeds 12 MB'},status_code=413)
        except ValueError: return JSONResponse({'detail':'Invalid Content-Length'},status_code=400)
        if len(await request.body())>12_000_000: return JSONResponse({'detail':'Request exceeds 12 MB'},status_code=413)
    return await call_next(request)

@app.get('/',include_in_schema=False)
def home(): return FileResponse(ROOT/'static/layout_workspace.html')
@app.get('/api/v4/status')
@app.get('/api/status')
def status(): return {'ready':True,'ai_configured':True,'brief_mode':'offline_rules','version':'standalone-1','disclaimer':'Schematic planning only'}
@app.get('/api/v4/request-schema')
def request_schema(): return PropertyRequest.model_json_schema()
@app.get('/api/v4/sample')
def sample(): return alternatives(PropertyRequest(alternatives=1))['alternatives'][0]['project']
@app.post('/api/v4/alternatives')
def generate(r:PropertyRequest):
    try: return alternatives(r)
    except PlanningError as exc: raise HTTPException(422,str(exc))
@app.post('/api/v4/validate')
def validate(data:dict=Body(...)): return audit(data.get('project'))

def checked(data):
    p=data.get('project'); report=audit(p)
    if not report['valid']: raise HTTPException(422,{'code':'PROJECT_INVALID','issues':report['issues']})
    return p,report

@app.post('/api/v4/studio/vastu-audit')
def studio_vastu_audit(data:dict=Body(...)):
    from vastu_audit import vastu_audit
    project,_=checked(data)
    try:
        return vastu_audit(project,data.get('north_angle',project['request'].get('north_angle_degrees')),data.get('level_id'))
    except (ValueError,TypeError) as exc:
        raise HTTPException(422,str(exc))

def view_args(data):
    view=data.get('view','floor'); style=data.get('style','technical')
    if view not in ('floor','site') or style not in ('technical','presentation','civil','civil_plan'): raise HTTPException(422,'Unknown view/style')
    return view,data.get('level_id'),data.get('building_id'),style
@app.post('/api/v4/render')
def render(data:dict=Body(...)):
    p,rep=checked(data)
    try:
        view,level_id,building_id,style=view_args(data)
        if view=='floor' and style in ('civil','civil_plan'):
            from civil_drawing import render_civil
            drawing=render_civil(p,level_id,building_id,sheet=style=='civil')
        else:
            drawing=render_svg(p,view,level_id,building_id,style if style in ('technical','presentation') else 'technical')
        return {'rendered':True,'svg':drawing,'report':rep}
    except ValueError as exc: raise HTTPException(422,str(exc))
@app.post('/api/v4/export/svg')
def svg(data:dict=Body(...)):
    result=render(data); return Response(result['svg'],media_type='image/svg+xml',headers={'Content-Disposition':'attachment; filename=layout.svg'})
@app.post('/api/v4/export/dxf')
def dxf(data:dict=Body(...)):
    p,_=checked(data)
    try: l=select_level(p,data.get('level_id'),data.get('building_id'))
    except ValueError as exc: raise HTTPException(422,str(exc))
    doc=ezdxf.new('R2010'); doc.units=4; m=doc.modelspace()
    for name,color in [('ROOMS',8),('WALLS',7),('OPENINGS',4),('FURNITURE',3),('LABELS',7)]: doc.layers.new(name,dxfattribs={'color':color})
    for s in l['spaces']:
        m.add_lwpolyline([(q['x'],-q['y']) for q in s['polygon']],close=True,dxfattribs={'layer':'ROOMS'}); g=poly(s); m.add_text(s['name'],dxfattribs={'height':220,'layer':'LABELS','insert':(g.centroid.x,-g.centroid.y)})
    openings=defaultdict(list)
    for a in l['openings']: openings[a['wall_id']].append(a)
    for w in l['walls']:
        s,e=w['start'],w['end']; length=math.hypot(e['x']-s['x'],e['y']-s['y']); ux,uy=(e['x']-s['x'])/length,(e['y']-s['y'])/length
        def xy(offset): return (s['x']+offset*ux,-s['y']-offset*uy)
        cur=0
        for a in sorted(openings[w['id']],key=lambda a:a['offset_mm']):
            off=a['offset_mm']; end=off+a['width_mm'];
            if off>cur: m.add_line(xy(cur),xy(off),dxfattribs={'layer':'WALLS'})
            m.add_line(xy(off),xy(end),dxfattribs={'layer':'OPENINGS'}); cur=end
        if cur<length: m.add_line(xy(cur),xy(length),dxfattribs={'layer':'WALLS'})
    for f in l['objects']:
        x,y=f['center']['x'],-f['center']['y']; w,d=f['width_mm']/2,f['depth_mm']/2; a=-math.radians(f['rotation_degrees']); m.add_lwpolyline([(x+u*math.cos(a)-v*math.sin(a),y+u*math.sin(a)+v*math.cos(a)) for u,v in [(-w,-d),(w,-d),(w,d),(-w,d)]],close=True,dxfattribs={'layer':'FURNITURE'})
    out=io.StringIO(); doc.write(out); return Response(out.getvalue(),media_type='application/dxf',headers={'Content-Disposition':'attachment; filename=layout.dxf'})

@app.post('/api/v4/ai-brief')
def interpret(data:dict=Body(...)):
    brief=data.get('brief','')
    if not isinstance(brief,str) or not 5<=len(brief)<=8000: raise HTTPException(422,'Enter a brief of 5–8000 characters')
    t=brief.lower(); r={}; warnings=[]
    for key,pattern in [('bedrooms_per_unit',r'([1-4])\s*(?:bhk|bedrooms?|beds?)\b'),('floors',r'([1-6])\s*(?:floors?|storeys?|stories)\b'),('units_per_floor',r'([1-4])\s*(?:units?|homes?|apartments?)\s*(?:per|/)\s*floor'),('parking_spaces',r'(\d+)\s*(?:cars?|parking spaces?)\b')]:
        m=re.search(pattern,t)
        if m: r[key]=int(m[1])
    if 'mixed use' in t or 'mixed-use' in t: r['property_type']='mixed_use'; r.setdefault('floors',2)
    elif 'triplex' in t: r['property_type']='triplex'; r.setdefault('floors',3)
    elif 'townhouse' in t: r['property_type']='townhouse'; r.setdefault('floors',2)
    elif 'duplex' in t: r['property_type']='duplex'; r.setdefault('floors',2)
    elif 'penthouse' in t: r['property_type']='penthouse'
    elif 'simplex' in t: r['property_type']='simplex'; r.setdefault('floors',1)
    elif 'builder floor' in t or 'independent floor' in t or 'builder-floor' in t: r['property_type']='builder_floor'
    elif 'full-floor' in t or 'full floor' in t: r['property_type']='full_floor'
    elif 'apartment' in t: r['property_type']='apartment'
    else: r['property_type']='villa'
    m=re.search(r'(\d+(?:\.\d+)?)\s*(?:ft|feet|m|metres?|meters?)?\s*[x×]\s*(\d+(?:\.\d+)?)\s*(ft|feet|m|metres?|meters?)\b',t)
    if m:
        f=304.8 if m[3] in ('ft','feet') else 1000; r['plot_width_mm']=round(float(m[1])*f); r['plot_depth_mm']=round(float(m[2])*f)
    else: warnings.append('Plot size not recognised; default 25 × 28 m used.')
    for k,words in [('stairs','stairs|staircase'),('lift','lift|elevator'),('garage','garage'),('lawn','lawn|garden'),('shaft','shaft')]:
        if re.search(r'\b(?:no|without)\s+(?:'+words+r')\b',t): r[k]='forbidden'
        elif re.search(r'\b(?:'+words+r')\b',t): r[k]='required'
    from brief_constraints import explicit_constraints
    extra,_,extra_warnings,stilt=explicit_constraints(brief)
    r.update(extra); warnings.extend(extra_warnings)
    if stilt: r.pop('parking_spaces',None)
    if 'accessible' in t or 'wheelchair' in t: r['accessibility_priority']=True
    try: req=PropertyRequest.model_validate(r)
    except ValidationError as exc: raise HTTPException(422,'Interpreted brief does not fit supported parameter limits. Use the manual controls: '+str(exc))
    return {'requirements':req.model_dump(),'message':'Offline rule-based interpretation (not an LLM). Review all values. '+ ' '.join(warnings)}

# A single mesh source powers both the browser viewer and downloadable GLB.
def model_mesh(p, level_id=None, all_levels=False):
    levels=p['buildings'][0]['plan']['levels'] if all_levels else [select_level(p,level_id)]
    mesh=[]
    def add(w,d,h,x,y,z,color,angle=0):
        if min(w,d,h)<=1e-6: return
        m=trimesh.creation.box(extents=[w,d,h]); m.apply_transform(trimesh.transformations.rotation_matrix(angle,[0,0,1])); m.apply_translation([x,y,z]); m.visual.face_colors=trimesh.visual.color.hex_to_rgba(color); mesh.append(m)
    for l in levels:
        z=l['elevation_mm']/1000 if all_levels else 0
        for s in l['spaces']:
            x,y,X,Y=[v/1000 for v in poly(s).bounds]; add(X-x,Y-y,.10,(X+x)/2,(Y+y)/2,z-.05,'#acb8ab' if s['kind'] in ('balcony','terrace') else '#d6cdc0')
        openings=defaultdict(list)
        for a in l['openings']: openings[a['wall_id']].append(a)
        for w in l['walls']:
            a,b=w['start'],w['end']; x,y=a['x']/1000,a['y']/1000; dx,dy=(b['x']-a['x'])/1000,(b['y']-a['y'])/1000; L=math.hypot(dx,dy); ang=math.atan2(dy,dx); H=w['height_mm']/1000; T=w['thickness_mm']/1000
            def segment(lo,hi,low,high):
                mid=(lo+hi)/2; add(hi-lo,T,high-low,x+mid*math.cos(ang),y+mid*math.sin(ang),z+(low+high)/2,'#849da1' if w.get('railing') else '#eeeae0',ang)
            cur=0
            for o in sorted(openings[w['id']],key=lambda o:o['offset_mm']):
                lo=o['offset_mm']/1000; hi=lo+o['width_mm']/1000; sill=o['sill_mm']/1000; top=sill+o['height_mm']/1000
                segment(cur,lo,0,H); segment(lo,hi,0,sill); segment(lo,hi,top,H); cur=hi
            segment(cur,L,0,H)
        for f in l['objects']:
            x,y=f['center']['x']/1000,f['center']['y']/1000; w,d,h=[f[k]/1000 for k in ('width_mm','depth_mm','height_mm')]; ang=math.radians(f['rotation_degrees']); color={'bed':'#b9a88f','sofa':'#6f8c82','counter':'#9c8c79','vanity':'#adbdc4'}.get(f['kind'],'#b8b1a8')
            add(w,d,h,x,y,z+h/2,color,ang)
            if f['kind']=='bed': add(w*.92,d*.9,.16,x,y,z+h+.08,'#f3eee2',ang)
    return trimesh.util.concatenate(mesh)
@app.post('/api/v4/export/glb')
def glb(data:dict=Body(...)):
    p,_=checked(data); m=model_mesh(p,all_levels=True); m.apply_transform(trimesh.transformations.rotation_matrix(-math.pi/2,[1,0,0])); return Response(m.export(file_type='glb'),media_type='model/gltf-binary',headers={'Content-Disposition':'attachment; filename=layout.glb'})
@app.post('/api/v4/mesh')
def mesh(data:dict=Body(...)):
    p,_=checked(data); l=select_level(p,data.get('level_id')); m=model_mesh(p,l['id']); faces=m.faces; vertices=m.vertices[faces].reshape(-1,3); normals=np.repeat(m.face_normals,3,axis=0); colors=np.repeat(m.visual.face_colors[:,:3]/255.,3,axis=0)
    return {'vertices':vertices.round(5).ravel().tolist(),'normals':normals.round(5).ravel().tolist(),'colors':colors.round(4).ravel().tolist(),'bounds':m.bounds.tolist(),'rooms':[{'id':s['id'],'name':s['name'],'x':poly(s).centroid.x/1000,'y':poly(s).centroid.y/1000} for s in l['spaces'] if s['kind'] not in ('shaft','lift','stairs')]}


# Free, local Python BIM APIs. Keep the original geometry engine unchanged.
@app.post('/api/v4/export/ifc')
def export_ifc_model(data:dict=Body(...)):
    project,_=checked(data)
    try:
        from bim_engine.ifc_generator import export_ifc
        content=export_ifc(project)
    except ImportError as exc:
        raise HTTPException(503,'Install optional BIM dependency: python -m pip install -r requirements-bim.txt') from exc
    except (ValueError,TypeError,KeyError,RuntimeError) as exc:
        raise HTTPException(422,'IFC export failed; review geometry and dependency version') from exc
    return Response(content,media_type='application/octet-stream',headers={'Content-Disposition':'attachment; filename=layout.ifc'})

@app.post('/api/v4/bim/quantities')
def bim_quantities(data:dict=Body(...)):
    from bim_engine.quantities import takeoff
    project,_=checked(data)
    return takeoff(project)

@app.post('/api/v4/export/quantities')
def export_quantities(data:dict=Body(...)):
    from bim_engine.quantities import quantities_csv
    project,_=checked(data)
    return Response(quantities_csv(project),media_type='text/csv',headers={'Content-Disposition':'attachment; filename=quantities.csv'})

@app.post('/api/v4/bim/estimate')
def bim_estimate(data:dict=Body(...)):
    from bim_engine.quantities import estimate
    project,_=checked(data)
    try: return estimate(project,data.get('rates'))
    except ValueError as exc: raise HTTPException(422,str(exc)) from exc

# Local concept-stage property analysis. All project data passes the existing audit.
@app.post('/api/v4/real-world/review')
def real_world_review(data:dict=Body(...)):
    from real_world.analysis import regulations, coordination, daylight_proxy, feasibility
    p,_=checked(data)
    try:
        result={'regulatory_screen':regulations(p,data.get('profile')),'coordination':coordination(p),'environment':daylight_proxy(p)}
        if 'finance' in data: result['financial_scenario']=feasibility(p,data['finance'])
        return result
    except (TypeError,ValueError,AttributeError,KeyError) as exc:
        raise HTTPException(422,'Invalid property review inputs') from exc

@app.post('/api/v4/export/section')
def export_section(data:dict=Body(...)):
    from real_world.drawings import section_svg
    p,_=checked(data)
    try:
        content=section_svg(p,data.get('axis','x'),data.get('cut_mm'))
        return Response(content,media_type='image/svg+xml',headers={'Content-Disposition':'attachment; filename="section.svg"'})
    except (TypeError,ValueError) as exc:
        raise HTTPException(422,'Invalid section parameters') from exc

@app.post('/api/v4/export/elevation')
def export_elevation(data:dict=Body(...)):
    from real_world.drawings import elevation_svg
    p,_=checked(data)
    try:
        content=elevation_svg(p,data.get('side','front'))
        return Response(content,media_type='image/svg+xml',headers={'Content-Disposition':'attachment; filename="elevation.svg"'})
    except (TypeError,ValueError) as exc:
        raise HTTPException(422,'Invalid elevation parameters') from exc


# Optional LLM assistant, deliberately separate from the geometry engine.
from ai_assistant import AssistantRequest, AssistantError, provider_info, respond

def ai_allowed(request):
    return bool(getattr(request.state,'session',None)) and (
        getattr(request.app.state,'local_ai_allowed',False) or
        (getattr(request.app.state,'account_ai_allowed',False) and provider_info()['provider']=='ollama'))

@app.get('/api/v4/assistant/status')
def assistant_status(request: Request):
    if not ai_allowed(request):
        return {'provider':'disabled','configured':False,'model':None}
    return {**provider_info(),'history_storage':'browser' if request.app.state.local_ai_allowed else 'account'}

@app.get('/api/v4/assistant/history')
def assistant_history(request: Request):
    if not getattr(request.state,'session',None): raise HTTPException(401,'Session required')
    if getattr(request.app.state,'local_ai_allowed',False): return {'history':[],'storage':'browser'}
    return {'history':request.app.state.store.chat_history(request.state.session['user_id']),'storage':'account'}

@app.post('/api/v4/assistant/history/clear')
def assistant_history_clear(request: Request):
    if not getattr(request.state,'session',None): raise HTTPException(401,'Session required')
    if not getattr(request.app.state,'local_ai_allowed',False): request.app.state.store.clear_chat(request.state.session['user_id'])
    return {'cleared':True}

@app.post('/api/v4/assistant/chat')
def assistant_chat(data: AssistantRequest, request: Request):
    if not ai_allowed(request):
        raise HTTPException(403,'AI is disabled for this account or provider.')
    try:
        result=respond(data)
        if not request.app.state.local_ai_allowed:
            request.app.state.store.add_chat(request.state.session['user_id'],data.message,result['answer']+'\nUnresolved: '+'; '.join(result['unresolved']))
        return result
    except AssistantError as exc:
        raise HTTPException(422,str(exc)) from None


from ai_calculations import CalculationRequest, calculate, explain

@app.post('/api/v4/assistant/analyze')
def assistant_analyze(data: CalculationRequest, request: Request):
    if not getattr(request.state,'session',None):
        raise HTTPException(401,'Session required')
    # A saved project must be retrieved using the authenticated owner ID.
    from security import Customer
    project=data.project
    customer=data.customer
    if data.project_id is not None:
        row=request.app.state.store.get(request.state.session['user_id'],str(data.project_id))
        if row is None: raise HTTPException(404,'Project not found')
        project=row['project']; customer=row['customer']
    try:
        customer=Customer.model_validate(customer).model_dump()
        evidence=calculate(data,project,customer)
    except (ValueError,TypeError,AttributeError,KeyError) as exc:
        raise HTTPException(422,'Invalid calculation input or project; check geometry, rates and assumptions.') from None
    # Deterministic review remains available if local inference is disabled/offline.
    explanation=explain(data,evidence) if ai_allowed(request) else {'status':'disabled','answer':'AI disabled; Python results are available.','unresolved':[]}
    return {'evidence':evidence,'explanation':explanation,'source':'Python calculations; AI text is advisory only.'}
