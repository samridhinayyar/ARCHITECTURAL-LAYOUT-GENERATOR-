import copy, unittest, io
from fastapi.testclient import TestClient
from engine_api import app
from layout_engine import PropertyRequest, alternatives, audit, poly
from planning_preferences import assess

class SuiteTests(unittest.TestCase):
    def project(self,**kw):
        a=alternatives(PropertyRequest(**kw,alternatives=1))['alternatives'][0]
        self.assertTrue(a['report']['valid']);return a['project']
    def assert_suites(self,p):
        count=0
        for l in p['buildings'][0]['plan']['levels']:
            rooms=l['spaces']; walls={w['id']:w for w in l['walls']}
            pairs={frozenset(walls[a['wall_id']]['space_ids']) for a in l['openings'] if a['kind']=='door'}
            for b in [s for s in rooms if s['kind']=='bedroom']:
                count+=1
                children=[s for s in rooms if s.get('suite_id')==b['id'] and s['id']!=b['id']]
                self.assertEqual({s['suite_role'] for s in children},{'ensuite','dress','balcony'})
                for c in children:
                    self.assertIn(frozenset((b['id'],c['id'])),pairs)
                    self.assertGreater(poly(b).boundary.intersection(poly(c).boundary).length,800)
                    self.assertEqual(sum(c['id'] in pair for pair in pairs),1)
                bal=next(s for s in children if s['kind']=='balcony')
                self.assertTrue(any(a.get('glazed') and set(walls[a['wall_id']]['space_ids'])=={b['id'],bal['id']} for a in l['openings']))
                self.assertTrue(any(w.get('railing') and w['space_ids']==[bal['id']] and w['height_mm']==1200 for w in l['walls']))
        self.assertEqual(assess(p)['shared_bedroom_wall_pairs'],0)
        return count
    def test_suites_every_alternative(self):
        for n in range(1,5):
            result=alternatives(PropertyRequest(bedrooms_per_unit=n,alternatives=5))
            self.assertEqual(len(result['alternatives']),5)
            for a in result['alternatives']:
                self.assertTrue(a['report']['valid']);self.assertEqual(self.assert_suites(a['project']),n)
    def test_categories(self):
        for kind,floors,expected in [('simplex',1,[4]),('duplex',2,[1,3]),('townhouse',2,[1,3]),('triplex',3,[1,3,0]),('penthouse',1,[4]),('penthouse',2,[1,3]),('penthouse',3,[1,3,0]),('villa',2,[1,3]),('mixed_use',2,[0,4])]:
            with self.subTest(kind=kind,floors=floors):
                p=self.project(property_type=kind,floors=floors,bedrooms_per_unit=4)
                levels=p['buildings'][0]['plan']['levels']; self.assertEqual([sum(s['kind']=='bedroom' for s in l['spaces']) for l in levels],expected)
                self.assertEqual(self.assert_suites(p),sum(expected))
                if kind=='triplex': self.assertTrue(any(s['kind']=='terrace' for s in levels[-1]['spaces']))
    def test_multiunit(self):
        p=self.project(property_type='apartment',floors=3,units_per_floor=2,plot_width_mm=35000,bedrooms_per_unit=4)
        self.assertEqual(self.assert_suites(p),24)
    def test_missing_ensuite_door_rejected(self):
        p=self.project(); l=p['buildings'][0]['plan']['levels'][0]; bath=next(s for s in l['spaces'] if s.get('suite_role')=='ensuite'); l['openings']=[a for a in l['openings'] if a['space_id']!=bath['id']]; report=audit(p); self.assertFalse(report['valid']);self.assertIn('SUITE_ACCESS',{i['code'] for i in report['issues']})
    def test_no_fake_balcony_glazing(self):
        p=self.project();l=p['buildings'][0]['plan']['levels'][0];bal=next(s for s in l['spaces'] if s.get('suite_role')=='balcony');next(a for a in l['openings'] if a['space_id']==bal['id'])['glazed']=False; self.assertIn('BALCONY_GLAZING',{i['code'] for i in audit(p)['issues']})
    def test_wrong_stair_alignment_rejected(self):
        p=self.project(property_type='triplex',floors=3); l=p['buildings'][0]['plan']['levels'][1]; stair=next(s for s in l['spaces'] if s['kind']=='stairs'); stair['kind']='circulation'; self.assertFalse(audit(p)['valid'])
    def test_api_triplex(self):
        with TestClient(app) as c:
            r=c.post('/api/v4/ai-brief',json={'brief':'25 x 28 m triplex with 4 bedrooms'});self.assertEqual(r.status_code,200);self.assertEqual(r.json()['requirements']['floors'],3)
            r=c.post('/api/v4/alternatives',json={'property_type':'triplex','floors':3,'bedrooms_per_unit':4,'alternatives':1});self.assertEqual(r.status_code,200);p=r.json()['alternatives'][0]['project']
            for l in p['buildings'][0]['plan']['levels']:
                for endpoint in ('render','export/dxf','mesh'):
                    self.assertEqual(c.post('/api/v4/'+endpoint,json={'project':p,'level_id':l['id']}).status_code,200)
            self.assertEqual(c.post('/api/v4/export/glb',json={'project':p}).status_code,200)
    def test_too_small_refused(self):
        with TestClient(app) as c:
            self.assertEqual(c.post('/api/v4/alternatives',json={'property_type':'apartment','units_per_floor':4,'plot_width_mm':12000}).status_code,422)

    def test_blocked_balcony_route_rejected(self):
        from layout_engine import opening_line
        p=self.project();l=p['buildings'][0]['plan']['levels'][0];bed=next(s for s in l['spaces'] if s['kind']=='bedroom');f=next(o for o in l['objects'] if o['space_id']==bed['id']);w={a['id']:a for a in l['walls']};door=next(a for a in l['openings'] if a['space_id']==bed['id']);x,y,X,Y=opening_line(w[door['wall_id']],door);f['center']['y']=(y+Y)/2+500;self.assertIn('BALCONY_ROUTE_BLOCKED',{i['code'] for i in audit(p)['issues']})
