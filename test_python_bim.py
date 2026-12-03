import importlib.util
import json
import unittest
from pathlib import Path
from fastapi import FastAPI
from fastapi.testclient import TestClient
from engine_api import app as original
from secure_store import Store
from security import install
from bim_engine.quantities import takeoff, estimate
from layout_engine import audit

ORIGIN='http://127.0.0.1:8000'
PROJECT=json.loads((Path(__file__).parent/'examples/sample_project.json').read_text())

class BIMTests(unittest.TestCase):
    def test_quantities(self):
        self.assertTrue(audit(PROJECT)['valid'])
        t=takeoff(PROJECT)['totals']
        self.assertGreater(t['wall_net_volume_m3'],0)
        self.assertGreater(t['door_count'],0)
        self.assertAlmostEqual(t['wall_gross_volume_m3']-t['opening_void_volume_m3'],t['wall_net_volume_m3'],places=3)
        self.assertEqual(t['door_count'],sum(o['kind']=='door' for b in PROJECT['buildings'] for l in b['plan']['levels'] for o in l['openings']))
        self.assertEqual(estimate(PROJECT,{'door_count':100})['subtotal_inr'],t['door_count']*100)
        with self.assertRaises(ValueError): estimate(PROJECT,{'door_count':-1})
    def test_secured_api(self):
        store=Store.testing(); app=FastAPI(); app.router.routes.extend(original.router.routes); app.user_middleware.extend(original.user_middleware); install(app,store,ORIGIN,local_demo=True)
        with TestClient(app,base_url=ORIGIN,client=('127.0.0.1',50000)) as c:
            payload={'project':PROJECT}
            path='/api/v4/bim/quantities'
            self.assertEqual(c.post(path,json=payload,headers={'Origin':ORIGIN}).status_code,401)
            c.get('/'); csrf=c.get('/api/auth/session').json()['csrf']; h={'Origin':ORIGIN,'X-CSRF-Token':csrf}
            self.assertEqual(c.post(path,json=payload,headers={'Origin':ORIGIN}).status_code,403)
            r=c.post(path,json=payload,headers=h); self.assertEqual(r.status_code,200,r.text[:500])
            self.assertEqual(r.json()['totals'],takeoff(PROJECT)['totals'])
            r=c.post('/api/v4/export/quantities',json=payload,headers=h); self.assertEqual(r.status_code,200); self.assertIn('wall_net_volume_m3',r.text)
            r=c.post('/api/v4/bim/estimate',json={**payload,'rates':{'door_count':100}},headers=h); self.assertEqual(r.status_code,200)
            self.assertEqual(c.post(path,json={'project':{}},headers=h).status_code,422)
            if not importlib.util.find_spec('ifcopenshell'):
                self.assertEqual(c.post('/api/v4/export/ifc',json=payload,headers=h).status_code,503)
        store.engine.dispose()
    @unittest.skipUnless(importlib.util.find_spec('ifcopenshell'),'Optional IFC package unavailable')
    def test_ifc_roundtrip(self):
        import ifcopenshell
        from bim_engine.ifc_generator import export_ifc
        m=ifcopenshell.file.from_string(export_ifc(PROJECT))
        self.assertEqual(m.schema,'IFC4')
        self.assertEqual(len(m.by_type('IfcDoor')),takeoff(PROJECT)['totals']['door_count'])
        self.assertGreater(len(m.by_type('IfcRelVoidsElement')),0)

if __name__=='__main__': unittest.main()
