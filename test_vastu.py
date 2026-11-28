import unittest, copy
from fastapi import FastAPI
from fastapi.testclient import TestClient
from layout_engine import PropertyRequest, alternatives
from vastu_audit import vastu_audit, sector
from engine_api import app as geometry_app
from secure_store import Store
from security import install

class VastuTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p=alternatives(PropertyRequest(alternatives=1))['alternatives'][0]['project']
    def test_compass(self):
        b=(0,0,100,100)
        self.assertEqual(sector(50,0,b,0),'N');self.assertEqual(sector(100,50,b,90),'N');self.assertEqual(sector(0,0,b,0),'NW');self.assertEqual(sector(50,50,b,180),'Centre')
    def test_orientation_and_score(self):
        a=vastu_audit(self.p,0);b=vastu_audit(self.p,180)
        self.assertNotEqual(a['score'],b['score']);self.assertEqual(a['checks'],sum(a['counts'].values()));self.assertEqual(a['score'],round(100*sum(r['points'] for r in a['audit'])/a['checks'],1))
        self.assertTrue(any(r['rule']=='Brahmasthan screening' for r in a['audit'])); self.assertTrue(any('puja' in s for s in a['not_assessed']))
        self.assertTrue(any('Entrance' in r['rule'] for r in a['audit']));self.assertEqual(self.p['request']['north_angle_degrees'],None)
    def test_invalid_orientation(self):
        for a in (None,-1,360,float('nan'),True,'90'):
            with self.assertRaises(ValueError): vastu_audit(self.p,a)
        with self.assertRaises(ValueError): vastu_audit(self.p,0,'invalid')
    def test_apartment_scope(self):
        p=alternatives(PropertyRequest(property_type='apartment',plot_width_mm=35000,floors=2,units_per_floor=2,alternatives=1))['alternatives'][0]['project']
        a=vastu_audit(p,90,'L1'); self.assertTrue(all(r['level_id']=='L1' for r in a['audit']));self.assertTrue(any(r['scope']=='Residence 0201' for r in a['audit']));self.assertTrue(any(r['scope']=='Residence 0202' for r in a['audit']));self.assertEqual(len([r for r in a['audit'] if r['rule']=='Entrance position']),2)
    def test_protected_endpoint(self):
        app=FastAPI();app.router.routes.extend(geometry_app.router.routes);app.user_middleware.extend(geometry_app.user_middleware);store=Store.testing();origin='http://127.0.0.1:8000';install(app,store,origin,local_demo=True)
        try:
            with TestClient(app,base_url=origin,client=('127.0.0.1',50000)) as c:
                url='/api/v4/studio/vastu-audit'; self.assertEqual(c.post(url,json={'project':self.p,'north_angle':0},headers={'Origin':origin}).status_code,401)
                page=c.get('/');self.assertIn('Vastu audit',page.text);csrf=c.get('/api/auth/session').json()['csrf'];headers={'Origin':origin,'X-CSRF-Token':csrf}
                self.assertEqual(c.post(url,json={'project':self.p,'north_angle':0},headers={'Origin':origin}).status_code,403)
                self.assertEqual(c.post(url,json={'project':self.p},headers=headers).status_code,422)
                p=copy.deepcopy(self.p);p['request']['north_angle_degrees']=90
                r=c.post(url,json={'project':p},headers=headers);self.assertEqual(r.status_code,200,r.text[:400]);self.assertEqual(r.json()['north_angle_degrees'],90)
        finally: store.engine.dispose()
if __name__=='__main__':unittest.main()
