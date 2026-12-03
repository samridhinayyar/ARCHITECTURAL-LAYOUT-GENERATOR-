import json, unittest, tempfile
from pathlib import Path
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from engine_api import app as base
from security import install
from secure_store import Store
from ai_calculations import CalculationRequest, calculate, explain
from pydantic import ValidationError

P=json.loads((Path(__file__).parent/'benchmarks/gurugram_core.json').read_text())
ORIGIN='http://127.0.0.1:8000'
class CalculationTests(unittest.TestCase):
    def test_exact_numbers_and_missing_inputs(self):
        e=calculate(CalculationRequest(explain=False),P)['project']
        self.assertAlmostEqual(e['property_screen']['metrics']['plot_m2'],250.838208,places=5)
        self.assertAlmostEqual(e['quantities']['totals']['wall_net_volume_m3'],307.3034,places=4)
        self.assertEqual(e['construction_estimate']['status'],'rates_required')
        self.assertEqual(e['financial_scenario']['status'],'financial_inputs_required')
        self.assertEqual(e['property_screen']['status'],'requires_authority_review')
        self.assertEqual(e['vastu']['status'],'north_angle_required')
    def test_cost_finance_vastu(self):
        p=json.loads(json.dumps(P));p['request']['north_angle_degrees']=0
        r=CalculationRequest(rates={'wall_net_volume_m3':4500},finance={'saleable_area_m2':100,'sale_rate_inr_m2':100000,'land_cost_inr':2000000,'construction_cost_inr':4000000,'other_cost_inr':1000000},profile={'max_nominal_far':0},explain=False)
        e=calculate(r,p)['project']; self.assertEqual(e['construction_estimate']['subtotal_inr'],1382865.3);self.assertEqual(e['financial_scenario']['profit_inr'],3000000);self.assertIsNotNone(e['vastu']['score']);self.assertEqual(e['property_screen']['checks'][0]['status'],'exceeds_supplied_limit')
    def test_compare(self):
        e=calculate(CalculationRequest(current=P['request'],operation='compare',explain=False))['comparison'];self.assertEqual(e['accepted'],5);self.assertTrue(all(a['evidence']['validation']['valid'] for a in e['candidates']))
    def test_local_vector_index(self):
        from knowledge_index import build,retrieve
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/'test.sqlite3';self.assertEqual(build(Path(__file__).parent/'knowledge_base/example_references.json',db),3);self.assertIn('FAR',retrieve('FAR statutory setbacks',db)[0]['title']);self.assertEqual(retrieve('xyzzy',db),[])
    def test_invalid_rates(self):
        with self.assertRaises(ValidationError): CalculationRequest(rates={'door_count':True})
        with self.assertRaises(ValueError): calculate(CalculationRequest(rates={'bogus':1}),P)
    @patch.dict('os.environ',{'ARCH_AI_PROVIDER':'ollama','OLLAMA_MODEL':'qwen2.5:7b'})
    @patch('ai_calculations.call_model')
    def test_model_cannot_override_evidence(self,m):
        r=CalculationRequest(); e=calculate(r,P,{'notes':'PRIVATE_NOTES','city':'Gurugram'});m.return_value='{"answer":"Test explanation","unresolved":[]}'
        self.assertEqual(explain(r,e)['status'],'ok');self.assertNotIn('PRIVATE_NOTES',str(m.call_args));self.assertIn('307.3034',str(m.call_args));m.return_value='{"answer":"text","unresolved":[],"quantities":0}';self.assertEqual(explain(r,e)['status'],'unavailable');self.assertEqual(e['project']['quantities']['totals']['wall_net_volume_m3'],307.3034)
    @patch.dict('os.environ',{'ARCH_AI_ACCOUNT_ACCESS':'1','ARCH_AI_PROVIDER':'ollama'})
    @patch('ai_calculations.call_model',return_value='{"answer":"OK","unresolved":[]}')
    @patch('ai_assistant.call_model',return_value='{"answer":"OK","changes":{},"unresolved":[]}')
    def test_authenticated_two_user_isolation(self,chat,model):
        app=FastAPI();app.router.routes.extend(base.router.routes);app.user_middleware.extend(base.user_middleware);store=Store.testing();install(app,store,ORIGIN)
        with TestClient(app,base_url=ORIGIN) as a, TestClient(app,base_url=ORIGIN) as b:
            url='/api/v4/assistant/analyze';self.assertEqual(a.post(url,json={},headers={'Origin':ORIGIN}).status_code,401)
            def auth(client,email):
                creds={'email':email,'password':'unique test password 123'};client.post('/api/auth/register',json=creds,headers={'Origin':ORIGIN});r=client.post('/api/auth/login',json=creds,headers={'Origin':ORIGIN});self.assertEqual(r.status_code,200);return {'Origin':ORIGIN,'X-CSRF-Token':r.json()['csrf']}
            ha=auth(a,'v4a@example.test');hb=auth(b,'v4b@example.test');self.assertEqual(a.post(url,json={},headers={'Origin':ORIGIN}).status_code,403)
            self.assertTrue(a.get('/api/v4/assistant/status').json()['configured']);self.assertEqual(a.post('/api/v4/assistant/chat',json={'message':'Hi','current':{},'mode':'ask'},headers=ha).status_code,200)
            saved=a.post('/api/projects',json={'name':'Secret','project':P,'customer':{'city':'Gurugram'}},headers=ha);self.assertEqual(saved.status_code,201,saved.text[:200]);pid=saved.json()['id']
            self.assertEqual(b.post(url,json={'project_id':pid},headers=hb).status_code,404);model.assert_not_called()
            result=a.post(url,json={'project_id':pid},headers=ha);self.assertEqual(result.status_code,200,result.text[:200]);self.assertEqual(result.json()['explanation']['status'],'ok');self.assertEqual(result.json()['evidence']['form']['plot_width_mm'],13716);self.assertEqual(model.call_count,1)
        store.engine.dispose()
if __name__=='__main__': unittest.main()
