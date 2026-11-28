"""Local VS Code demo: no MySQL or Docker. No login. Data is erased on exit."""
from engine_api import app
from security import install
from secure_store import Store
import uvicorn

if __name__ == '__main__':
    install(app, Store.testing(), origin='http://127.0.0.1:8000', local_demo=True)
    uvicorn.run(app, host='127.0.0.1', port=8000, proxy_headers=False,
                access_log=False, limit_concurrency=24, timeout_keep_alive=5)
