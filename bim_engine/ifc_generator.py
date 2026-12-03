"""Concept IFC4 export. Source coordinates are mm, screen Y points down."""
import math
import numpy as np


def export_ifc(project):
    import ifcopenshell.api as api
    import ifcopenshell
    m = api.run('project.create_file', version='IFC4')
    def create(cls, name):
        return api.run('root.create_entity', m, ifc_class=cls, name=name)
    def aggregate(parent, child):
        api.run('aggregate.assign_object', m, relating_object=parent, products=[child])
    def contain(parent, child):
        api.run('spatial.assign_container', m, relating_structure=parent, products=[child])
    def place(obj, x=0, y=0, z=0, angle=0):
        c,s=math.cos(angle),math.sin(angle)
        mat=np.array([[c,-s,0,x],[s,c,0,y],[0,0,1,z],[0,0,0,1]],dtype=float)
        api.run('geometry.edit_object_placement', m, product=obj, matrix=mat, is_si=True)
    def represent(obj, rep):
        api.run('geometry.assign_representation', m, product=obj, representation=rep)
    p=create('IfcProject','Concept architectural layout')
    p.Description='Schematic export; not a structural or construction model.'
    length_unit=api.run('unit.add_si_unit',m,unit_type='LENGTHUNIT',prefix='MILLI')
    area_unit=api.run('unit.add_si_unit',m,unit_type='AREAUNIT')
    volume_unit=api.run('unit.add_si_unit',m,unit_type='VOLUMEUNIT')
    api.run('unit.assign_unit',m,units=[length_unit,area_unit,volume_unit])
    ctx=api.run('context.add_context',m,context_type='Model')
    body=api.run('context.add_context',m,context_type='Model',context_identifier='Body',target_view='MODEL_VIEW',parent=ctx)
    site=create('IfcSite','Site'); aggregate(p,site); place(site)
    def box(obj,length,thickness,height):
        represent(obj,api.run('geometry.add_wall_representation',m,context=body,length=length,thickness=thickness,height=height,offset=-thickness/2))
    def profile(space):
        def ring(points):
            # Default assign_unit creates millimetre length units. Profiles use project units.
            coords=[(float(q['x']),-float(q['y'])) for q in points]
            if coords[0]!=coords[-1]: coords.append(coords[0])
            return m.create_entity('IfcPolyline',Points=[m.create_entity('IfcCartesianPoint',Coordinates=q) for q in coords])
        outer=ring(space['polygon']); holes=space.get('holes',[])
        if holes:
            return m.create_entity('IfcArbitraryProfileDefWithVoids',ProfileType='AREA',OuterCurve=outer,InnerCurves=[ring(h) for h in holes])
        return m.create_entity('IfcArbitraryClosedProfileDef',ProfileType='AREA',OuterCurve=outer)
    for b in project['buildings']:
        building=create('IfcBuilding',b['name']); aggregate(site,building); place(building)
        for l in b['plan']['levels']:
            z=l['elevation_mm']/1000
            storey=create('IfcBuildingStorey',l['name']); storey.Elevation=float(l['elevation_mm']); aggregate(building,storey); place(storey,z=z)
            walls={}
            for w in l['walls']:
                x,y=w['start']['x']/1000,-w['start']['y']/1000
                dx=(w['end']['x']-w['start']['x'])/1000; dy=-(w['end']['y']-w['start']['y'])/1000
                length=math.hypot(dx,dy); angle=math.atan2(dy,dx); t=w['thickness_mm']/1000
                obj=create('IfcRailing' if w.get('railing') else 'IfcWall',w['id']); contain(storey,obj); place(obj,x,y,z,angle); box(obj,length,t,w['height_mm']/1000)
                walls[w['id']]=(obj,x,y,angle,t)
            for o in l['openings']:
                wall,x,y,a,t=walls[o['wall_id']]; off=o['offset_mm']/1000
                x+=off*math.cos(a); y+=off*math.sin(a); oz=z+o['sill_mm']/1000
                width,height=o['width_mm']/1000,o['height_mm']/1000
                opening=create('IfcOpeningElement',o['id']); place(opening,x,y,oz,a); box(opening,width,t+0.02,height)
                api.run('feature.add_feature',m,feature=opening,element=wall)
                place(opening,x,y,oz,a)
                cls={'door':'IfcDoor','window':'IfcWindow'}.get(o['kind'])
                if cls:
                    fill=create(cls,o['name']); contain(storey,fill); place(fill,x,y,oz,a); box(fill,width,min(t,0.05),height)
                    fill.OverallWidth=float(o['width_mm']); fill.OverallHeight=float(o['height_mm'])
                    api.run('feature.add_filling',m,opening=opening,element=fill)
                    place(fill,x,y,oz,a)
            for s in l['spaces']:
                obj=create('IfcSpace',s['name']); aggregate(storey,obj); place(obj,z=z)
                represent(obj,api.run('geometry.add_profile_representation',m,context=body,profile=profile(s),depth=s['ceiling_height_mm']/1000,cardinal_point=None))
            for f in l['objects']:
                obj=create('IfcFurniture',f['name']); contain(storey,obj)
                a=-math.radians(f['rotation_degrees']); width=f['width_mm']/1000
                x=f['center']['x']/1000-width/2*math.cos(a); y=-f['center']['y']/1000-width/2*math.sin(a)
                place(obj,x,y,z,a); box(obj,width,f['depth_mm']/1000,f['height_mm']/1000)
    return m.to_string()
