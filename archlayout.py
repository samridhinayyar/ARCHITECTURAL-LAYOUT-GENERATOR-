"""Public, authenticated entrypoint. Run this file, never engine_api."""
from pathlib import Path
from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parent / '.env')
from engine_api import app
from security import install
install(app)
if __name__=='__main__':
    import uvicorn
    uvicorn.run(app,host='127.0.0.1',port=8000,proxy_headers=False,access_log=False,limit_concurrency=24,timeout_keep_alive=5)
