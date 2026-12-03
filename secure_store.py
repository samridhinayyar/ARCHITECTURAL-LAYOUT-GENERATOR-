"""Account/session/project storage. MySQL in deployment; SQLite only in tests."""
import os, time, hashlib, secrets, json, uuid
from sqlalchemy import (create_engine, MetaData, Table, Column, String, Text, BigInteger, Integer, ForeignKey, select, insert, update, delete, func)
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import StaticPool

metadata=MetaData()
users=Table('users',metadata,Column('id',String(36),primary_key=True),Column('email',String(254),nullable=False,unique=True),Column('password_hash',String(255),nullable=False),Column('created_at',BigInteger,nullable=False))
sessions=Table('sessions',metadata,Column('token_hash',String(64),primary_key=True),Column('user_id',String(36),ForeignKey('users.id',ondelete='CASCADE'),nullable=False,index=True),Column('csrf',String(64),nullable=False),Column('expires_at',BigInteger,nullable=False,index=True))
projects=Table('projects',metadata,Column('id',String(36),primary_key=True),Column('owner_id',String(36),ForeignKey('users.id',ondelete='CASCADE'),nullable=False,index=True),Column('name',String(120),nullable=False),Column('data',Text().with_variant(LONGTEXT(),'mysql'),nullable=False),Column('customer',Text(),nullable=False),Column('updated_at',BigInteger,nullable=False))

chat_exchanges=Table('chat_exchanges',metadata,Column('id',BigInteger().with_variant(Integer(),'sqlite'),primary_key=True,autoincrement=True),Column('owner_id',String(36),ForeignKey('users.id',ondelete='CASCADE'),nullable=False,index=True),Column('payload',Text().with_variant(LONGTEXT(),'mysql'),nullable=False))

def digest(token): return hashlib.sha256(token.encode()).hexdigest()
class Store:
    def __init__(self,engine): self.engine=engine
    def init(self): metadata.create_all(self.engine)
    @classmethod
    def mysql(cls):
        host=os.getenv('MYSQL_HOST','127.0.0.1'); password=os.getenv('MYSQL_PASSWORD',''); user=os.getenv('MYSQL_USER','layout_app')
        if not password or password=='REPLACE_WITH_UNIQUE_PASSWORD' or user.lower()=='root': raise RuntimeError('Set MYSQL_PASSWORD and a non-root MYSQL_USER in .env')
        if host not in ('localhost','127.0.0.1','::1') and not os.getenv('MYSQL_SSL_CA'): raise RuntimeError('Remote MySQL requires MYSQL_SSL_CA and certificate verification')
        args={'connect_timeout':5,'read_timeout':15,'write_timeout':15}
        if os.getenv('MYSQL_SSL_CA'): args.update(ssl_ca=os.environ['MYSQL_SSL_CA'],ssl_verify_cert=True,ssl_verify_identity=True)
        url=URL.create('mysql+pymysql',username=user,password=password,host=host,port=int(os.getenv('MYSQL_PORT','3306')),database=os.getenv('MYSQL_DATABASE','layout_studio'),query={'charset':'utf8mb4'})
        return cls(create_engine(url,pool_pre_ping=True,pool_recycle=1800,pool_size=5,max_overflow=5,connect_args=args))
    @classmethod
    def testing(cls): return cls(create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool))
    def create_user(self,email,pw):
        try:
            with self.engine.begin() as c: c.execute(insert(users).values(id=str(uuid.uuid4()),email=email,password_hash=pw,created_at=int(time.time())))
            return True
        except IntegrityError: return False
    def user(self,email):
        with self.engine.connect() as c: return c.execute(select(users).where(users.c.email==email)).mappings().first()
    def new_session(self,uid):
        token=secrets.token_urlsafe(32); csrf=secrets.token_urlsafe(32); now=int(time.time())
        with self.engine.begin() as c:
            c.execute(delete(sessions).where(sessions.c.expires_at<=now)); c.execute(insert(sessions).values(token_hash=digest(token),user_id=uid,csrf=csrf,expires_at=now+8*3600))
        return token,csrf
    def session(self,token):
        if not token or len(token)>100: return None
        with self.engine.connect() as c:
            return c.execute(select(sessions.c.user_id,sessions.c.csrf,users.c.email).join(users,users.c.id==sessions.c.user_id).where(sessions.c.token_hash==digest(token),sessions.c.expires_at>int(time.time()))).mappings().first()
    def logout(self,token):
        if token and len(token)<=100:
            with self.engine.begin() as c: c.execute(delete(sessions).where(sessions.c.token_hash==digest(token)))
    def list(self,uid):
        with self.engine.connect() as c: return [dict(r) for r in c.execute(select(projects.c.id,projects.c.name,projects.c.updated_at).where(projects.c.owner_id==uid).order_by(projects.c.updated_at.desc()).limit(30)).mappings()]
    def get(self,uid,pid):
        with self.engine.connect() as c: r=c.execute(select(projects.c.id,projects.c.name,projects.c.data,projects.c.customer,projects.c.updated_at).where(projects.c.owner_id==uid,projects.c.id==pid)).mappings().first()
        return None if r is None else {'id':r['id'],'name':r['name'],'project':json.loads(r['data']),'customer':json.loads(r['customer']),'updated_at':r['updated_at']}
    def save(self,uid,pid,name,project,customer):
        values=dict(name=name,data=json.dumps(project,allow_nan=False,separators=(',',':')),customer=json.dumps(customer,allow_nan=False),updated_at=int(time.time()))
        with self.engine.begin() as c:
            if pid:
                # Lock and verify ownership before changing any stored data.
                found=c.execute(select(projects.c.id).where(projects.c.id==pid,projects.c.owner_id==uid).with_for_update()).first()
                if not found: return None
                c.execute(update(projects).where(projects.c.id==pid,projects.c.owner_id==uid).values(**values)); return pid
            # Serialize quota checks per owner on MySQL.
            c.execute(select(users.c.id).where(users.c.id==uid).with_for_update()).first()
            if c.execute(select(func.count()).select_from(projects).where(projects.c.owner_id==uid)).scalar_one()>=30: raise ValueError('Project limit reached (30). Delete an old project first.')
            pid=str(uuid.uuid4()); c.execute(insert(projects).values(id=pid,owner_id=uid,**values)); return pid
    def remove(self,uid,pid):
        with self.engine.begin() as c: return c.execute(delete(projects).where(projects.c.id==pid,projects.c.owner_id==uid)).rowcount==1

    def chat_history(self,uid):
        with self.engine.connect() as c:
            rows=c.execute(select(chat_exchanges.c.payload).where(chat_exchanges.c.owner_id==uid).order_by(chat_exchanges.c.id.desc()).limit(50)).scalars().all()
        return [turn for row in reversed(rows) for turn in json.loads(row)]
    def add_chat(self,uid,message,answer):
        payload=json.dumps([{'role':'user','content':message[:4000]},{'role':'assistant','content':answer[:4000]}],ensure_ascii=False)
        with self.engine.begin() as c:
            c.execute(select(users.c.id).where(users.c.id==uid).with_for_update()).first()
            c.execute(insert(chat_exchanges).values(owner_id=uid,payload=payload))
            old=c.execute(select(chat_exchanges.c.id).where(chat_exchanges.c.owner_id==uid).order_by(chat_exchanges.c.id.desc()).offset(50).limit(100)).scalars().all()
            if old: c.execute(delete(chat_exchanges).where(chat_exchanges.c.owner_id==uid,chat_exchanges.c.id.in_(old)))
    def clear_chat(self,uid):
        with self.engine.begin() as c:
            c.execute(select(users.c.id).where(users.c.id==uid).with_for_update()).first()
            c.execute(delete(chat_exchanges).where(chat_exchanges.c.owner_id==uid))
