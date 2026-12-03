import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from sqlalchemy import create_engine
from fastapi import FastAPI
from fastapi.testclient import TestClient
from layout_engine import PropertyRequest, alternatives, audit, PlanningError, render_svg
from civil_drawing import render_civil
from engine_api import app as base
from security import install
from secure_store import Store
from ai_assistant import AssistantRequest, respond

ORIGIN='http://127.0.0.1:8000'
FEATURES={k:'required' for k in ('home_office','puja_room','family_lounge','servant_suite','private_terrace','swimming_pool')}

class AmenityTests(unittest.TestCase):
    def test_all_amenities_larger_builder_floor(self):
        r=PropertyRequest(property_type='builder_floor',plot_width_mm=22000,plot_depth_mm=35000,floors=4,layout_strategy='corner_core',alternatives=5,**FEATURES)
        result=alternatives(r);self.assertGreaterEqual(len(result['alternatives']),1)
        for a in result['alternatives']:
            p=a['project'];self.assertTrue(audit(p)['valid']);self.assertEqual(p['request'],r.model_dump())
            levels=p['buildings'][0]['plan']['levels'];self.assertEqual(len(levels),4)
            for i,l in enumerate(levels):
                for k in ('office','puja','family_lounge','servant_room'):self.assertEqual(sum(s['kind']==k for s in l['spaces']),1)
                self.assertEqual(sum(s.get('amenity')=='servant_bath' for s in l['spaces']),1)
                self.assertEqual(sum(s['kind']=='terrace' for s in l['spaces']),int(i==3))
                self.assertEqual(sum(s['kind']=='flex_space' for s in l['spaces']),int(i!=3))
                self.assertEqual(sum(s['kind']=='bedroom' for s in l['spaces']),3)
            self.assertEqual(sum(s['kind']=='pool' for s in p['site_areas']),1)
            self.assertIn('Puja room',render_svg(p,'floor',style='presentation'));self.assertIn('swimming pool allowance',render_svg(p,'site'));self.assertIn('Home office',render_civil(p))
    def test_small_plot_does_not_silently_drop(self):
        r=PropertyRequest(property_type='builder_floor',plot_width_mm=13716,plot_depth_mm=18288,floors=4,layout_strategy='corner_core',**FEATURES)
        with self.assertRaises(PlanningError): alternatives(r)
    def test_required_amenity_audit_missing(self):
        p=alternatives(PropertyRequest(property_type='builder_floor',plot_width_mm=22000,plot_depth_mm=35000,floors=4,layout_strategy='corner_core',**FEATURES))['alternatives'][0]['project']
        next(s for s in p['buildings'][0]['plan']['levels'][0]['spaces'] if s['kind']=='office')['kind']='utility'
        self.assertFalse(audit(p)['valid'])
    @patch.dict('os.environ',{'ARCH_AI_PROVIDER':'ollama'})
    @patch('ai_assistant.call_model',return_value='{"answer":"Review","changes":{},"unresolved":[]}')
    def test_explicit_amenities(self,m):
        result=respond(AssistantRequest(mode='interpret',message='Include a home office, puja room, family lounge, servant suite, private terrace and swimming pool.',current={}))
        self.assertTrue(all(result['proposal'][k]==v for k,v in FEATURES.items()))

class HistoryTests(unittest.TestCase):
    def test_store_reopen_and_limit(self):
        with tempfile.TemporaryDirectory() as d:
            url='sqlite:///'+str(Path(d)/'history.sqlite3');store=Store(create_engine(url));store.init();store.create_user('owner@example.test','test-hash');uid=store.user('owner@example.test')['id']
            for i in range(52):store.add_chat(uid,f'Question {i}',f'Answer {i}')
            store.engine.dispose();store=Store(create_engine(url));h=store.chat_history(uid);self.assertEqual(len(h),100);self.assertEqual(h[0]['content'],'Question 2');self.assertEqual(h[-1]['content'],'Answer 51');store.clear_chat(uid);self.assertEqual(store.chat_history(uid),[]);store.engine.dispose()
    @patch.dict('os.environ',{'ARCH_AI_ACCOUNT_ACCESS':'1','ARCH_AI_PROVIDER':'ollama'})
    @patch('ai_assistant.call_model',return_value='{"answer":"Private response","changes":{},"unresolved":[]}')
    def test_private_account_history_and_clear(self,m):
        app=FastAPI();app.router.routes.extend(base.router.routes);app.user_middleware.extend(base.user_middleware);store=Store.testing();install(app,store,ORIGIN)
        with TestClient(app,base_url=ORIGIN) as a,TestClient(app,base_url=ORIGIN) as b:
            def auth(c,email):
                creds={'email':email,'password':'safe password test 2026'};c.post('/api/auth/register',json=creds,headers={'Origin':ORIGIN});r=c.post('/api/auth/login',json=creds,headers={'Origin':ORIGIN});self.assertEqual(r.status_code,200);return {'Origin':ORIGIN,'X-CSRF-Token':r.json()['csrf']}
            route='/api/v4/assistant/history';self.assertEqual(a.get(route).status_code,401);ha=auth(a,'a@example.test');hb=auth(b,'b@example.test')
            self.assertEqual(a.post('/api/v4/assistant/chat',json={'message':'Private project question','current':{}},headers=ha).status_code,200)
            self.assertEqual(a.get(route).json()['history'][0]['content'],'Private project question');self.assertEqual(b.get(route).json()['history'],[])
            self.assertEqual(b.post(route+'/clear',json={},headers=hb).status_code,200);self.assertEqual(len(a.get(route).json()['history']),2)
            self.assertEqual(a.post(route+'/clear',json={},headers={'Origin':ORIGIN}).status_code,403)
            self.assertEqual(a.post(route+'/clear',json={},headers=ha).status_code,200);self.assertEqual(a.get(route).json()['history'],[])
        store.engine.dispose()
