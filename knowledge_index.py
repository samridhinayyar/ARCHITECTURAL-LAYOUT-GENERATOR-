"""Optional administrator-owned, local lexical vector index. Not a legal rule engine.

Index only approved shared material, never customer projects. No downloads or model calls.
"""
import argparse, hashlib, json, math, re, sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict
ROOT=Path(__file__).resolve().parent
INDEX=ROOT/'knowledge-local'/'index.sqlite3'

class Reference(BaseModel):
    model_config=ConfigDict(extra='forbid')
    title:str=Field(min_length=1,max_length=160)
    source:str=Field(min_length=1,max_length=300)
    effective_date:str=Field(min_length=1,max_length=40)
    text:str=Field(min_length=1,max_length=2000)

def vector(s):
    v=Counter(re.findall(r'[a-z0-9]+',s.lower()))
    return {k:1+math.log(n) for k,n in v.items()}

def cosine(a,b):
    norm=math.sqrt(sum(x*x for x in a.values())*sum(x*x for x in b.values()))
    return sum(x*b.get(k,0) for k,x in a.items())/norm if norm else 0

def build(path, index=INDEX):
    path=Path(path); index=Path(index)
    if path.stat().st_size>2_000_000: raise ValueError('Reference file too large')
    rows=json.loads(path.read_text())
    if not isinstance(rows,list) or len(rows)>300: raise ValueError('Expected up to 300 reference entries')
    refs=[Reference.model_validate(x) for x in rows]
    index.parent.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(index)) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS refs (id TEXT PRIMARY KEY, doc TEXT NOT NULL, vector TEXT NOT NULL)')
        db.execute('DELETE FROM refs')
        for ref in refs:
            doc=ref.model_dump_json(); key=hashlib.sha256(doc.encode()).hexdigest()
            db.execute('INSERT OR IGNORE INTO refs VALUES (?,?,?)',(key,doc,json.dumps(vector(ref.title+' '+ref.text))))
    return len(refs)

def retrieve(query,index=INDEX):
    index=Path(index)
    if not index.is_file(): return []
    q=vector(query)
    try:
        with closing(sqlite3.connect(index.resolve().as_uri()+'?mode=ro',uri=True)) as db:
            rows=db.execute('SELECT doc,vector FROM refs LIMIT 300').fetchall()
        ranked=[(cosine(q,json.loads(v)),doc) for doc,v in rows]
        return [Reference.model_validate_json(doc).model_dump() for score,doc in sorted(ranked,reverse=True)[:3] if score>0]
    except (sqlite3.Error,ValueError,TypeError): return []

if __name__=='__main__':
    parser=argparse.ArgumentParser(description='Rebuild shared approved architectural reference index')
    parser.add_argument('approved_json',type=Path)
    args=parser.parse_args(); print('Indexed reference entries:',build(args.approved_json))
