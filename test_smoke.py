"""Run with python -m unittest test_smoke after installing requirements and httpx."""
import unittest, io, copy
from fastapi.testclient import TestClient
from engine_api import app
import ezdxf, trimesh

class Smoke(unittest.TestCase):
    def setUp(self): self.client=TestClient(app)
    def plan(self, **kw):
        r=self.client.post('/api/v4/alternatives',json=kw); self.assertEqual(r.status_code,200,r.text[:400]); a=r.json()['alternatives']; self.assertTrue(all(x['report']['valid'] for x in a)); return a[0]['project']
    def test_programmes(self):
        for beds in range(1,5):
            with self.subTest(beds=beds):
                p=self.plan(bedrooms_per_unit=beds); self.assertEqual(sum(s['kind']=='bedroom' for s in p['buildings'][0]['plan']['levels'][0]['spaces']),beds)
        self.plan(property_type='apartment',floors=3,units_per_floor=2,plot_width_mm=35000)
        self.plan(property_type='mixed_use',floors=2)
        self.plan(property_type='duplex',floors=2)
        self.plan(parking_spaces=2,garage='required',lawn='required')
    def test_exports(self):
        p=self.plan(); d={'project':p}
        for e in ['render','export/svg','export/dxf','export/glb','mesh']:
            r=self.client.post('/api/v4/'+e,json=d); self.assertEqual(r.status_code,200,r.text[:250] if r.status_code!=200 else '')
            if e=='export/dxf': self.assertGreater(len(ezdxf.read(io.StringIO(r.text)).modelspace()),0)
            if e=='export/glb': self.assertGreater(len(trimesh.load(io.BytesIO(r.content),file_type='glb').geometry),0)
            if e=='mesh': self.assertGreater(len(r.json()['vertices']),0)
        self.assertIn('<svg',self.client.post('/api/v4/render',json={**d,'view':'site'}).json()['svg'])
    def test_validation(self):
        p=self.plan(); q=copy.deepcopy(p); q['buildings'][0]['plan']['levels'][0]['objects'][0]['center']['x']=-20000
        self.assertFalse(self.client.post('/api/v4/validate',json={'project':q}).json()['valid'])
        self.assertEqual(self.client.post('/api/v4/export/svg',json={'project':q}).status_code,422)
        self.assertEqual(self.client.post('/api/v4/alternatives',json={'plot_width_mm':12000,'units_per_floor':4,'property_type':'apartment'}).status_code,422)
    def test_brief(self):
        r=self.client.post('/api/v4/ai-brief',json={'brief':'25 x 28 m villa with 3 bedrooms and 2 cars and garden'}); self.assertEqual(r.status_code,200); self.assertEqual(r.json()['requirements']['parking_spaces'],2)
    def test_home(self): self.assertEqual(self.client.get('/').status_code,200)
if __name__=='__main__': unittest.main()
