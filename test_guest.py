import unittest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from engine_api import app as geometry_app
from secure_store import Store
from security import install, COOKIE
from layout_engine import PropertyRequest, alternatives

ORIGIN='http://127.0.0.1:8000'
class GuestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.project=alternatives(PropertyRequest(alternatives=1))['alternatives'][0]['project']
    def setUp(self):
        self.store=Store.testing(); self.app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
        self.app.router.routes.extend(geometry_app.router.routes)
        self.app.user_middleware.extend(geometry_app.user_middleware)
        install(self.app,self.store,ORIGIN,local_demo=True)
        self.a=TestClient(self.app,base_url=ORIGIN,client=('127.0.0.1',50000)); self.b=TestClient(self.app,base_url=ORIGIN,client=('127.0.0.1',50001))
    def tearDown(self):
        self.a.close(); self.b.close(); self.store.engine.dispose()
    def start(self,c):
        r=c.get('/',follow_redirects=False); self.assertEqual(r.status_code,200); self.assertIn('Layout explorer',r.text); self.assertIn('HttpOnly',r.headers['set-cookie'])
        r=c.get('/api/auth/session'); self.assertTrue(r.json()['local_demo']); return {'Origin':ORIGIN,'X-CSRF-Token':r.json()['csrf']}
    def test_direct_workspace_and_generate(self):
        h=self.start(self.a); self.assertEqual(self.a.get('/api/v4/status').status_code,200)
        self.assertEqual(self.a.post('/api/v4/alternatives',json={'alternatives':1},headers=h).status_code,200)
        self.assertEqual(self.a.get('/login',follow_redirects=False).headers['location'],'/')
        self.assertEqual(self.a.get('/static/login.html').status_code,404)
        self.assertEqual(self.a.post('/api/auth/register',json={},headers=h).status_code,404)
    def test_guest_isolation(self):
        h=self.start(self.a); j=self.start(self.b); self.assertNotEqual(self.a.cookies.get(COOKIE),self.b.cookies.get(COOKIE))
        data={'name':'Guest project','project':self.project}; r=self.a.post('/api/projects',json=data,headers=h); self.assertEqual(r.status_code,201,r.text[:200]); pid=r.json()['id']
        self.assertEqual(self.b.get('/api/projects').json(),[])
        self.assertEqual(self.b.get('/api/projects/'+pid).status_code,404)
        self.assertEqual(self.b.put('/api/projects/'+pid,json=data,headers=j).status_code,404)
        self.assertEqual(self.b.request('DELETE','/api/projects/'+pid,json={},headers=j).status_code,404)
        self.assertEqual(self.a.get('/api/projects/'+pid).status_code,200)
    def test_missing_csrf_in_session_fails_closed(self):
        from unittest.mock import patch
        headers=self.start(self.a)
        session=dict(self.store.session(self.a.cookies.get(COOKIE)))
        session['csrf']=None
        with patch.object(self.store,'session',return_value=session):
            self.assertEqual(self.a.post('/api/v4/alternatives',json={},headers=headers).status_code,403)
        self.assertEqual(self.a.post('/api/v4/alternatives',json={},headers=headers).status_code,200)

    def test_security_boundary(self):
        self.assertEqual(self.a.get('/api/projects').status_code,401); h=self.start(self.a)
        self.assertEqual(self.a.post('/api/v4/alternatives',json={},headers={'Origin':ORIGIN}).status_code,403)
        self.assertEqual(self.a.post('/api/v4/alternatives',json={},headers={**h,'Origin':'https://evil.example'}).status_code,403)
        with TestClient(self.app,base_url=ORIGIN,client=('192.0.2.1',50000)) as remote:
            self.assertEqual(remote.get('/').status_code,403)
if __name__=='__main__': unittest.main()
