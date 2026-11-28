import unittest
from layout_engine import PropertyRequest, generate, audit, poly
from fastapi.testclient import TestClient
from engine_api import app

class ResidentialTests(unittest.TestCase):
    def project(self,kind='apartment',units=2,floors=3,width=35000,beds=3):
        p=generate(PropertyRequest(property_type=kind,units_per_floor=units,floors=floors,plot_width_mm=width,bedrooms_per_unit=beds),0)
        self.assertTrue(audit(p)['valid'],audit(p)); return p
    def test_one_to_four_units_and_stacked_floors(self):
        for n,w in [(1,25000),(2,35000),(3,50000),(4,65000)]:
            p=self.project(units=n,width=w,floors=2,beds=4)
            b=p['buildings'][0]; self.assertEqual(len({u['home_id'] for u in b['units']}),2*n)
            for l in b['plan']['levels']:
                for role in ('bedroom','ensuite','balcony'):
                    self.assertEqual(sum(s.get('suite_role')==role for s in l['spaces']),4*n)
                self.assertEqual(sum(s.get('private_entry',False) for s in l['spaces']),n)
                self.assertEqual(sum(s['kind']=='lift' for s in l['spaces']),1)
    def test_independent_floor_and_full_floor(self):
        a=self.project('builder_floor',1,4,25000); b=self.project('full_floor',1,4,25000)
        for p in (a,b): self.assertEqual(len(p['buildings'][0]['units']),4)
        def area(p): return sum(poly(s).area for s in p['buildings'][0]['plan']['levels'][0]['spaces'] if s['kind']=='bedroom')
        self.assertGreater(area(b),area(a))
    def test_upper_floors_no_outside_door(self):
        p=self.project()
        for i,l in enumerate(p['buildings'][0]['plan']['levels']):
            walls={w['id']:w for w in l['walls']}; exterior=[a for a in l['openings'] if a['kind']=='door' and len(walls[a['wall_id']]['space_ids'])==1]
            self.assertEqual(len(exterior),1 if i==0 else 0)
    def test_privacy_rejects_missing_entry(self):
        p=self.project();l=p['buildings'][0]['plan']['levels'][1];entry=next(s for s in l['spaces'] if s.get('private_entry'));l['openings']=[a for a in l['openings'] if a['space_id']!=entry['id']];self.assertIn('UNIT_PRIVACY',{i['code'] for i in audit(p)['issues']})
    def test_wrong_suite_owner_rejected(self):
        p=self.project();l=p['buildings'][0]['plan']['levels'][0];bed=next(s for s in l['spaces'] if s['kind']=='bedroom');bed['unit_id']='fake';self.assertIn('UNIT_OWNERSHIP',{i['code'] for i in audit(p)['issues']})
    def test_missing_lift_stack_rejected(self):
        p=self.project();l=p['buildings'][0]['plan']['levels'][1];lift=next(s for s in l['spaces'] if s['kind']=='lift');lift['kind']='circulation';self.assertIn('SERVICE_STACK',{i['code'] for i in audit(p)['issues']})
    def test_api_categories_and_render(self):
        with TestClient(app) as c:
            for text,kind in [('25 x 28 m builder floor with 3 floors and 3 bedrooms','builder_floor'),('25 x 28 m full-floor apartment with 3 floors and 4 bedrooms','full_floor')]:
                r=c.post('/api/v4/ai-brief',json={'brief':text}); self.assertEqual(r.status_code,200); self.assertEqual(r.json()['requirements']['property_type'],kind)
            r=c.post('/api/v4/alternatives',json={'property_type':'apartment','floors':2,'units_per_floor':2,'plot_width_mm':35000,'alternatives':1});self.assertEqual(r.status_code,200,r.text[:400]);p=r.json()['alternatives'][0]['project']
            for ep in ['render','export/dxf','mesh','export/glb']:
                self.assertEqual(c.post('/api/v4/'+ep,json={'project':p,'level_id':'L1'}).status_code,200)
