import json
import unittest
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from ai_assistant import AssistantRequest, AssistantError, respond, call_model
from engine_api import app as base
from security import install
from secure_store import Store
from layout_engine import PropertyRequest

class AssistantTests(unittest.TestCase):
    def setUp(self):
        self.current=PropertyRequest().model_dump()
        self.req=AssistantRequest(message='45 x 60 ft builder floor',mode='interpret',current=self.current)
    @patch.dict('os.environ',{'ARCH_AI_PROVIDER':'ollama','OLLAMA_MODEL':'qwen2.5:7b'})
    @patch('ai_assistant.call_model')
    def test_proposal(self,m):
        m.return_value=json.dumps({'answer':'Review','changes':{'property_type':'builder_floor','plot_width_mm':13716,'plot_depth_mm':18288},'unresolved':['Stilt parking not implemented']})
        r=respond(self.req); self.assertEqual(r['proposal']['plot_width_mm'],13716); self.assertEqual(r['proposal']['floors'],1); self.assertTrue(r['unresolved'])
        self.assertEqual(self.current['plot_width_mm'],25000)
    @patch.dict('os.environ',{'ARCH_AI_PROVIDER':'ollama'})
    @patch('ai_assistant.call_model')
    def test_customer_proposal(self,m):
        m.return_value=json.dumps({'answer':'Review','changes':{},'customer_changes':{'city':'Gurugram','road_width_ft':40,'facing':'North'},'unresolved':[]})
        r=respond(self.req.model_copy(update={'message':'Update location details'})); self.assertEqual(r['customer_proposal']['road_width_ft'],40); self.assertEqual(r['customer_proposal']['city'],'Gurugram');self.assertIsNone(r['proposal'])
        m.return_value=json.dumps({'answer':'Review','changes':{},'customer_changes':{'owner_id':'spoof'},'unresolved':[]})
        with self.assertRaises(AssistantError): respond(self.req)
    @patch.dict('os.environ',{'ARCH_AI_PROVIDER':'ollama'})
    @patch('ai_assistant.call_model')
    def test_invalid(self,m):
        for changes in ({'plot_width_mm':1},{'pool':True},{'floors':'4'},{'concept_margin_mm':0}):
            m.return_value=json.dumps({'answer':'Review','changes':changes,'unresolved':[]})
            with self.assertRaises(AssistantError): respond(self.req)
    @patch.dict('os.environ',{'ARCH_AI_PROVIDER':'ollama'})
    @patch('ai_assistant.call_model')
    def test_repair_invalid_json_and_types(self,m):
        m.side_effect=[json.dumps({'answer':'Review','changes':{'floors':'4','lift':True},'unresolved':[]}),json.dumps({'answer':'Review corrected proposal','changes':{'floors':4,'lift':'required','property_type':'builder_floor','plot_width_mm':13716,'plot_depth_mm':18288,'layout_strategy':'corner_core'},'customer_changes':{'city':'Gurugram','road_width_ft':40,'facing':'North'},'unresolved':['Pool unsupported']})]
        result=respond(self.req)
        self.assertEqual(m.call_count,2)
        self.assertIn('Previous response failed validation',m.call_args.args[1])
        self.assertEqual(result['proposal']['floors'],4)
        self.assertEqual(result['proposal']['lift'],'required')
        self.assertEqual(result['customer_proposal']['facing'],'North')
        self.assertEqual(self.current['floors'],1)
    @patch.dict('os.environ',{'ARCH_AI_PROVIDER':'ollama'})
    @patch('ai_assistant.call_model')
    def test_invalid_twice_remains_rejected(self,m):
        m.return_value=json.dumps({'answer':'Review','changes':{'floors':'4'},'unresolved':[]})
        with self.assertRaisesRegex(AssistantError,'floors: int type'):
            respond(self.req)
        self.assertEqual(m.call_count,2)
    @patch.dict('os.environ',{'ARCH_AI_PROVIDER':'ollama'})
    @patch('ai_assistant.call_model',side_effect=AssistantError('AI provider unavailable'))
    def test_no_retry_on_provider_failure(self,m):
        with self.assertRaises(AssistantError): respond(self.req)
        self.assertEqual(m.call_count,1)
    @patch.dict('os.environ',{'ARCH_AI_PROVIDER':'ollama'})
    @patch('ai_assistant.post_json')
    def test_ollama_receives_real_form_schema(self,m):
        m.return_value={'message':{'content':json.dumps({'answer':'Review','changes':{'floors':4},'customer_changes':{},'unresolved':[]})},'done_reason':'stop'}
        self.assertEqual(respond(self.req)['proposal']['floors'],4)
        payload=m.call_args.args[1]
        schema=payload['format']; fields=schema['properties']['changes']
        self.assertFalse(fields['additionalProperties']); self.assertNotIn('seed',fields['properties']); self.assertNotIn('pool',fields['properties']); self.assertNotIn('notes',schema['properties']['customer_changes']['properties'])
        self.assertEqual(fields['properties']['floors']['type'],'integer')
        self.assertIn('required',fields['properties']['lift']['enum'])
        self.assertEqual(payload['options']['temperature'],0)
    @patch.dict('os.environ',{'ARCH_AI_PROVIDER':'ollama'})
    @patch('ai_assistant.call_model')
    def test_ask_never_proposes_edits(self,m):
        req=self.req.model_copy(update={'mode':'ask'})
        m.side_effect=['{"answer":"Wrong","changes":{"floors":4}}','{"answer":"No changes","changes":{},"customer_changes":{},"unresolved":[]}']
        result=respond(req); self.assertIsNone(result['proposal'])
        self.assertEqual(m.call_args.kwargs['response_schema']['properties']['changes']['properties'],{})
    @patch.dict('os.environ',{'ARCH_AI_PROVIDER':'openai','OPENAI_API_KEY':'mock-key'})
    @patch('ai_assistant.call_model')
    def test_consent(self,m):
        with self.assertRaises(AssistantError): respond(self.req)
        m.assert_not_called()
    @patch('ai_assistant.post_json')
    def test_provider_adapters(self,m):
        m.return_value={'message':{'content':'{}'},'done_reason':'stop'}
        self.assertEqual(call_model({'provider':'ollama','model':'qwen2.5:7b'},'JSON',[]),'{}'); self.assertTrue(m.call_args.kwargs['local'])
        m.return_value={'status':'completed','output':[{'type':'message','content':[{'type':'output_text','text':'{}'}]}]}
        with patch.dict('os.environ',{'OPENAI_API_KEY':'mock-key'}): self.assertEqual(call_model({'provider':'openai','model':'gpt-4o-mini'},'JSON',[]),'{}')
        self.assertFalse(m.call_args.args[1]['store'])
    @patch.dict('os.environ',{'ARCH_AI_PROVIDER':'ollama'})
    @patch('ai_assistant.call_model',return_value='{"answer":"Review","changes":{},"unresolved":[]}')
    def test_session_and_csrf(self,m):
        app=FastAPI(); app.router.routes.extend(base.router.routes); app.user_middleware.extend(base.user_middleware); store=Store.testing(); origin='http://127.0.0.1:8000'; install(app,store,origin,local_demo=True)
        with TestClient(app,base_url=origin,client=('127.0.0.1',50000)) as c:
            data=self.req.model_dump(); self.assertEqual(c.post('/api/v4/assistant/chat',json=data,headers={'Origin':origin}).status_code,401)
            c.get('/'); self.assertEqual(c.post('/api/v4/assistant/chat',json=data,headers={'Origin':origin}).status_code,403)
            csrf=c.get('/api/auth/session').json()['csrf']; r=c.post('/api/v4/assistant/chat',json=data,headers={'Origin':origin,'X-CSRF-Token':csrf}); self.assertEqual(r.status_code,200,r.text)
        store.engine.dispose()
if __name__=='__main__': unittest.main()
