import unittest, copy
from fastapi import FastAPI
from fastapi.testclient import TestClient
from engine_api import app as geometry_app
from secure_store import Store, users, sessions, projects
from sqlalchemy import select
from security import install, COOKIE
from layout_engine import PropertyRequest, alternatives

ORIGIN='http://127.0.0.1:8000'
class Security(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.project=alternatives(PropertyRequest(alternatives=1))['alternatives'][0]['project']
    def setUp(self):
        self.store=Store.testing(); self.app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
        self.app.router.routes.extend(geometry_app.router.routes)
        self.app.user_middleware.extend(geometry_app.user_middleware)
        install(self.app,self.store,ORIGIN)
        self.a=TestClient(self.app,base_url=ORIGIN); self.b=TestClient(self.app,base_url=ORIGIN)
    def tearDown(self):
        self.a.close(); self.b.close(); self.store.engine.dispose()
    def auth(self,client,email):
        creds={'email':email,'password':'unique password for test 123'}
        self.assertEqual(client.post('/api/auth/register',json=creds,headers={'Origin':ORIGIN}).status_code,200)
        r=client.post('/api/auth/login',json=creds,headers={'Origin':ORIGIN}); self.assertEqual(r.status_code,200,r.text); self.assertIn('HttpOnly',r.headers['set-cookie']); self.assertIn('SameSite=strict',r.headers['set-cookie']); return {'Origin':ORIGIN,'X-CSRF-Token':r.json()['csrf']}
    def create(self,client,headers):
        r=client.post('/api/projects',json={'name':'Private Home','project':self.project,'customer':{'city':'Gurgaon'}},headers=headers); self.assertEqual(r.status_code,201,r.text[:200]); return r.json()['id']
    def test_owner_isolation(self):
        a=self.auth(self.a,'alice@example.test'); b=self.auth(self.b,'bob@example.test'); pid=self.create(self.a,a)
        self.assertEqual(self.b.get('/api/projects').json(),[])
        self.assertEqual(self.b.get('/api/projects/'+pid).status_code,404)
        payload={'name':'Intruder','project':self.project}
        self.assertEqual(self.b.put('/api/projects/'+pid,json=payload,headers=b).status_code,404)
        self.assertEqual(self.b.request('DELETE','/api/projects/'+pid,json={},headers=b).status_code,404)
        self.assertEqual(self.a.get('/api/projects/'+pid).json()['name'],'Private Home')
        self.assertEqual(self.a.get('/api/projects/'+pid).json()['customer']['city'],'Gurgaon')
        self.assertEqual(self.a.put('/api/projects/'+pid,json=payload,headers=a).status_code,200)
        self.assertEqual(self.a.request('DELETE','/api/projects/'+pid,json={},headers=a).status_code,200)
        self.assertEqual(self.a.get('/api/projects/'+pid).status_code,404)
    def test_auth_and_csrf(self):
        self.assertEqual(self.a.get('/api/projects').status_code,401)
        self.assertEqual(self.a.post('/api/v4/alternatives',json={},headers={'Origin':ORIGIN}).status_code,401)
        h=self.auth(self.a,'alice@example.test'); self.assertEqual(self.a.post('/api/v4/alternatives',json={},headers={'Origin':ORIGIN}).status_code,403)
        self.assertEqual(self.a.post('/api/v4/alternatives',json={},headers={**h,'Origin':'https://evil.example'}).status_code,403)
        self.assertEqual(self.a.get('/api/v4/status').status_code,200)
        self.assertEqual(self.a.post('/api/v4/validate',json={'project':self.project},headers=h).status_code,200)
        old=self.a.cookies.get(COOKIE); self.assertEqual(self.a.post('/api/auth/logout',json={},headers=h).status_code,200)
        self.a.cookies.set(COOKIE,old); self.assertEqual(self.a.get('/api/projects').status_code,401)
    def test_hashes_and_headers(self):
        h=self.auth(self.a,'alice@example.test'); self.create(self.a,h)
        with self.store.engine.connect() as c:
            u=c.execute(select(users)).mappings().first(); s=c.execute(select(sessions)).mappings().first()
            self.assertTrue(u['password_hash'].startswith('$argon2id$')); self.assertNotEqual(s['token_hash'],self.a.cookies.get(COOKIE)); self.assertEqual(len(s['token_hash']),64)
        r=self.a.get('/api/projects'); self.assertEqual(r.headers['cache-control'],'no-store'); self.assertEqual(r.headers['x-frame-options'],'DENY'); self.assertIn("script-src 'self'",r.headers['content-security-policy']); self.assertEqual(self.a.get('/api/projects',headers={'Host':'evil.example'}).status_code,400)
    def test_invalid_and_overpost(self):
        h=self.auth(self.a,'alice@example.test'); p={'name':'test','project':self.project,'owner_id':'spoof'}
        self.assertEqual(self.a.post('/api/projects',json=p,headers=h).status_code,422)
        self.assertEqual(self.a.post('/api/projects',json={'name':'test','project':{}},headers=h).status_code,422)
        self.assertEqual(self.a.post('/api/projects',content=b'x'*8_000_001,headers={**h,'Content-Type':'application/json'}).status_code,413)
    def test_login_failure_and_rate_limit(self):
        h=self.auth(self.a,'alice@example.test'); bad={'email':'alice@example.test','password':'wrong'}
        for _ in range(7): self.assertEqual(self.b.post('/api/auth/login',json=bad,headers={'Origin':ORIGIN}).status_code,401)
        self.assertEqual(self.b.post('/api/auth/login',json=bad,headers={'Origin':ORIGIN}).status_code,429)
if __name__=='__main__': unittest.main()
