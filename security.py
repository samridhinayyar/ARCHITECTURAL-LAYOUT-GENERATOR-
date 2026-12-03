"""Security boundary for the public app. Never expose engine_api directly."""
import os, re, time, secrets, threading
from collections import OrderedDict
from urllib.parse import urlsplit
from typing import Literal
from uuid import UUID
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, InvalidHashError
from fastapi import Request, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse, FileResponse
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy.exc import SQLAlchemyError
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.concurrency import run_in_threadpool
from secure_store import Store
from layout_engine import audit

# Argon2id, bounded memory/time per password check.
PH=PasswordHasher(time_cost=3,memory_cost=65536,parallelism=2)
DUMMY=PH.hash(secrets.token_urlsafe(32))
COOKIE='layout_session'
class Credentials(BaseModel):
    model_config=ConfigDict(extra='forbid')
    email:str=Field(min_length=3,max_length=254)
    password:str=Field(min_length=1,max_length=128)
class Customer(BaseModel):
    model_config=ConfigDict(extra='forbid')
    city:str=Field('',max_length=100); locality:str=Field('',max_length=150)
    state:str=Field('',max_length=100); country:str=Field('India',max_length=80)
    road_width_ft:float|None=Field(None,gt=0,le=500)
    facing:Literal['Unknown','North','South','East','West','North-East','North-West','South-East','South-West']='Unknown'
    purpose:Literal['Self-use','Rental','Resale','Other']='Self-use'
    notes:str=Field('',max_length=2000)
class ProjectInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    name:str=Field(min_length=1,max_length=120)
    project:dict
    customer:Customer=Field(default_factory=Customer)

class Limiter:
    """Single-process bounded rate limiter; use gateway limits in production."""
    def __init__(self): self.items=OrderedDict(); self.lock=threading.Lock()
    def allow(self,key,limit,window):
        now=time.monotonic()
        with self.lock:
            start,n=self.items.get(key,(now,0))
            if now-start>=window: start,n=now,0
            self.items[key]=(start,n+1); self.items.move_to_end(key)
            while len(self.items)>20000: self.items.popitem(last=False)
            return n<limit

def install(app,store=None,origin=None,*,local_demo=False):
    origin=(origin or os.getenv('PUBLIC_ORIGIN','http://127.0.0.1:8000')).rstrip('/')
    parsed=urlsplit(origin)
    if parsed.scheme not in ('http','https') or not parsed.hostname or parsed.path or parsed.query or parsed.fragment or parsed.username: raise RuntimeError('Invalid PUBLIC_ORIGIN')
    secure=parsed.scheme=='https'; local=parsed.hostname in ('127.0.0.1','localhost','::1')
    if not secure and not local: raise RuntimeError('Public deployments require HTTPS')
    if local_demo and (not local or secure or store is None or store.engine.dialect.name != 'sqlite' or store.engine.url.database not in (None, '', ':memory:')):
        raise RuntimeError('Guest mode requires loopback and an in-memory SQLite store')
    allowed=['127.0.0.1','localhost'] if local else [parsed.hostname]
    origins={origin}
    if local and not secure:
        port=f':{parsed.port}' if parsed.port else ''
        origins.update({f'http://127.0.0.1{port}',f'http://localhost{port}'})
    limiter=Limiter(); work_slots=threading.BoundedSemaphore(2); auth_slots=threading.BoundedSemaphore(2)
    app.state.store=store
    app.state.local_ai_allowed=local_demo
    app.state.account_ai_allowed=(not local_demo and os.getenv("ARCH_AI_ACCOUNT_ACCESS", "0") == "1")
    if store is None:
        @app.on_event('startup')
        def startup():
            app.state.store=Store.mysql(); app.state.store.init()
    else: store.init()
    def db():
        if app.state.store is None: raise HTTPException(503,'Database unavailable')
        return app.state.store
    def guest_session():
        email='guest-'+secrets.token_hex(16)+'@local.invalid'
        if not db().create_user(email,'!guest-no-password!'): raise HTTPException(503,'Could not open guest workspace')
        return db().new_session(db().user(email)['id'])
    def ip(request): return request.client.host if request.client else 'unknown'
    def respond(code,msg): return JSONResponse({'detail':msg},status_code=code)
    @app.exception_handler(RequestValidationError)
    async def bad_input(request,exc): return respond(422,"Invalid request fields; review your input")
    @app.exception_handler(SQLAlchemyError)
    async def db_error(request,exc): return respond(503,'Database temporarily unavailable')
    @app.middleware('http')
    async def guard(request,call_next):
        path=request.url.path; method=request.method; mut=method not in ('GET','HEAD','OPTIONS')
        response=None; slot=False; auth_slot=False; guest_token=None
        if local_demo and ip(request) not in ('127.0.0.1','::1'): response=respond(403,'Local demo only')
        elif local_demo and (path in ('/api/auth/login','/api/auth/register','/api/auth/logout','/static/login.html','/static/login.js')): response=respond(404,'Not available in local demo')
        elif secure and request.url.scheme!='https': response=respond(403,'HTTPS required')
        elif mut and request.headers.get('origin') not in origins: response=respond(403,'Origin rejected')
        elif mut and not request.headers.get('content-type','').lower().split(';')[0].strip()=='application/json': response=respond(415,'JSON required')
        # Cap the streamed request before handing it to the legacy parser.
        if response is None and mut:
            try:
                size=int(request.headers.get('content-length','0'))
                if size<0 or size>8_000_000: response=respond(413,'Request too large')
                else:
                    chunks=[]; total=0
                    async for chunk in request.stream():
                        total+=len(chunk)
                        if total>8_000_000: response=respond(413,'Request too large'); break
                        chunks.append(chunk)
                    if response is None: request._body=b''.join(chunks)
            except (ValueError,RuntimeError): response=respond(400,'Invalid request')
        try:
            public_auth=path in ('/api/auth/login','/api/auth/register')
            if response is None and public_auth and method=='POST':
                if not limiter.allow(('auth-ip',ip(request)),12,300): response=respond(429,'Too many attempts. Try again later.')
                elif not auth_slots.acquire(blocking=False): response=respond(429,'Authentication busy. Retry shortly.')
                else: auth_slot=True
            if response is None and (path=='/' or path.startswith('/api/') and not public_auth):
                session=await run_in_threadpool(db().session,request.cookies.get(COOKIE))
                if not session and local_demo and path=='/' and method=='GET':
                    if not limiter.allow(('guest-ip',ip(request)),30,300): response=respond(429,'Too many guest workspaces; retry later')
                    else:
                        guest_token,_=await run_in_threadpool(guest_session)
                        session=await run_in_threadpool(db().session,guest_token)
                if not session and response is None: response=RedirectResponse('/login',303) if path=='/' else respond(401,'Session required')
                elif session and response is None:
                    request.state.session=session
                    supplied=request.headers.get('x-csrf-token','')
                    expected=session.get('csrf')
                    if mut and not (isinstance(expected,str) and expected and expected.isascii() and supplied and supplied.isascii() and secrets.compare_digest(supplied,expected)):
                        response=respond(403,'CSRF token rejected')
                    elif not limiter.allow(('api',session['user_id']),300,60): response=respond(429,'Request limit reached')
                    elif path in ('/api/v4/assistant/chat','/api/v4/assistant/analyze') and not limiter.allow(('assistant',session['user_id']),6,60): response=respond(429,'AI request limit reached')
                    elif path in ('/api/v4/assistant/chat','/api/v4/assistant/analyze','/api/v4/alternatives','/api/v4/studio/vastu-audit','/api/v4/mesh','/api/v4/export/glb','/api/v4/export/dxf','/api/v4/export/ifc','/api/v4/bim/quantities','/api/v4/export/quantities','/api/v4/bim/estimate','/api/v4/real-world/review','/api/v4/export/section','/api/v4/export/elevation','/api/projects') or (mut and path.startswith('/api/projects/')):
                        if not work_slots.acquire(blocking=False): response=respond(429,'Server busy; retry shortly')
                        else: slot=True
            if response is None: response=await call_next(request)
        except SQLAlchemyError: response=respond(503,'Database temporarily unavailable')
        finally:
            if slot: work_slots.release()
            if auth_slot: auth_slots.release()
        response.headers.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY','Referrer-Policy':'no-referrer','Permissions-Policy':'camera=(), microphone=(), geolocation=()','Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"})
        if guest_token: response.set_cookie(COOKIE,guest_token,httponly=True,secure=False,samesite='strict',max_age=8*3600,path='/')
        if secure: response.headers['Strict-Transport-Security']='max-age=31536000'
        return response
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=allowed)
    @app.get('/login',include_in_schema=False)
    def login_page():
        if local_demo: return RedirectResponse('/',303)
        return FileResponse(os.path.join(os.path.dirname(__file__),'static','login.html'))
    def email_of(c):
        email=c.email.strip().lower()
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email) or len(email)>254: raise HTTPException(422,'Enter a valid email address')
        return email
    @app.post('/api/auth/register')
    def register(c:Credentials,request:Request):
        email=email_of(c)
        if len(c.password)<12: raise HTTPException(422,'Use a password of at least 12 characters')
        if not limiter.allow(('register-email',email),4,3600): raise HTTPException(429,'Try again later')
        db().create_user(email,PH.hash(c.password))
        return {'message':'If the account is available, it has been created. Sign in to continue.'}
    @app.post('/api/auth/login')
    def login(c:Credentials,request:Request):
        email=email_of(c)
        if not limiter.allow(('login-email',email),8,300): raise HTTPException(429,'Too many attempts. Try again later.')
        user=db().user(email)
        try: valid=PH.verify(user['password_hash'] if user else DUMMY,c.password)
        except (VerificationError,InvalidHashError): valid=False
        if not user or not valid: raise HTTPException(401,'Invalid email or password')
        db().logout(request.cookies.get(COOKIE)); token,csrf=db().new_session(user['id'])
        r=JSONResponse({'csrf':csrf}); r.set_cookie(COOKIE,token,httponly=True,secure=secure,samesite='strict',max_age=8*3600,path='/'); return r
    @app.get('/api/auth/session')
    def session(request:Request): return {'email':request.state.session['email'],'csrf':request.state.session['csrf'],'local_demo':local_demo}
    @app.post('/api/auth/logout')
    def logout(request:Request):
        db().logout(request.cookies.get(COOKIE)); r=JSONResponse({'ok':True}); r.delete_cookie(COOKIE,path='/',httponly=True,secure=secure,samesite='strict'); return r
    def uid(req): return req.state.session['user_id']
    @app.get('/api/projects')
    def list_projects(request:Request): return db().list(uid(request))
    @app.get('/api/projects/{pid}')
    def get_project(pid:UUID,request:Request):
        p=db().get(uid(request),str(pid))
        if p is None: raise HTTPException(404,'Project not found')
        return p
    def save_project(req,pid,data):
        if pid and db().get(uid(req),pid) is None: raise HTTPException(404,'Project not found')
        if not audit(data.project)['valid']: raise HTTPException(422,'Project must pass geometry validation before saving')
        try: saved=db().save(uid(req),pid,data.name.strip() or 'Untitled',data.project,data.customer.model_dump())
        except ValueError as e: raise HTTPException(422,str(e))
        if saved is None: raise HTTPException(404,'Project not found')
        return {'id':saved}
    @app.post('/api/projects',status_code=201)
    def create_project(data:ProjectInput,request:Request): return save_project(request,None,data)
    @app.put('/api/projects/{pid}')
    def update_project(pid:UUID,data:ProjectInput,request:Request): return save_project(request,str(pid),data)
    @app.delete('/api/projects/{pid}')
    def delete_project(pid:UUID,request:Request):
        if not db().remove(uid(request),str(pid)): raise HTTPException(404,'Project not found')
        return {'ok':True}
    return app
