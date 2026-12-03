"""Authenticated entrypoint. Never expose engine_api or Ollama directly."""
from pathlib import Path
import os
from urllib.parse import urlsplit
from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parent / '.env')
from engine_api import app
from security import install
install(app)
if __name__=='__main__':
    import uvicorn
    origin=urlsplit(os.getenv('PUBLIC_ORIGIN','http://127.0.0.1:8000'))
    cert=os.getenv('TLS_CERT_FILE'); key=os.getenv('TLS_KEY_FILE')
    host=os.getenv('APP_BIND_HOST','127.0.0.1')
    if origin.scheme=='https' and not (cert and key):
        raise SystemExit('Direct HTTPS requires TLS_CERT_FILE and TLS_KEY_FILE. See V4_SETUP.md.')
    if host not in ('127.0.0.1','::1','localhost') and origin.scheme!='https':
        raise SystemExit('Non-loopback account hosting requires HTTPS.')
    uvicorn.run(app,host=host,port=int(os.getenv('APP_PORT','8000')),proxy_headers=False,access_log=False,limit_concurrency=24,timeout_keep_alive=5,ssl_certfile=cert,ssl_keyfile=key)
