"""Provision native local MySQL on first run; never run the web app as root."""
import getpass
import os
import secrets
import socket
import sys
from pathlib import Path
import pymysql
from dotenv import load_dotenv
from secure_store import Store

ROOT = Path(__file__).resolve().parent
ENV = ROOT / '.env'

def fail(message):
    print(message, file=sys.stderr)
    raise SystemExit(1)

def local_server_running():
    try:
        with socket.create_connection(('127.0.0.1', 3306), timeout=3):
            return True
    except OSError:
        return False

def provision():
    if not local_server_running():
        fail('Native MySQL is not listening on 127.0.0.1:3306. Install MySQL Community Server and start it in System Settings, or run brew services start mysql@8.4. See README.md.')
    print('First run: create a dedicated application database account. Your MySQL administrator password is used only for this setup and is not saved.')
    if not sys.stdin.isatty():
        fail('First-run setup needs an interactive terminal. Alternatively configure .env manually as described in README.md.')
    admin = input('MySQL administrator username [root]: ').strip() or 'root'
    password = getpass.getpass('MySQL administrator password: ')
    db = 'layout_studio'
    user = 'layout_app_' + secrets.token_hex(5)
    app_password = secrets.token_urlsafe(36)
    try:
        conn = pymysql.connect(host='127.0.0.1', port=3306, user=admin, password=password, connect_timeout=5, autocommit=True)
    except pymysql.MySQLError:
        fail('Cannot authenticate to native MySQL using that administrator. Check the password or use the manual SQL setup in README.md (especially for socket-only administrator accounts). No credentials have been written.')
    try:
        with conn.cursor() as cur:
            cur.execute('CREATE DATABASE IF NOT EXISTS `layout_studio` CHARACTER SET utf8mb4')
            # Host-specific accounts only. All values interpolated by the driver.
            for host in ('localhost', '127.0.0.1'):
                cur.execute('CREATE USER %s@%s IDENTIFIED BY %s', (user, host, app_password))
                cur.execute('GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, REFERENCES, INDEX ON `layout_studio`.* TO %s@%s', (user, host))
    except pymysql.MySQLError:
        fail('Database provisioning failed. Check administrator grants. A partially created restricted account may need administrator cleanup; no .env was written.')
    finally:
        conn.close()
    text = f'MYSQL_HOST=127.0.0.1\nMYSQL_PORT=3306\nMYSQL_DATABASE={db}\nMYSQL_USER={user}\nMYSQL_PASSWORD={app_password}\nPUBLIC_ORIGIN=http://127.0.0.1:8000\n'
    with os.fdopen(os.open(ENV, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as f:
        f.write(text)
    print('Created .env with a generated restricted application account.')

def main():
    if not ENV.exists():
        provision()
    load_dotenv(ENV)
    try:
        store = Store.mysql()
        try:
            store.init()
            with store.engine.connect() as conn:
                conn.exec_driver_sql('SELECT 1')
        finally:
            store.engine.dispose()
    except Exception as exc:
        fail('MySQL connection/schema check failed (' + type(exc).__name__ + '). Verify the service, .env credentials and grants. See README.md. Existing data and .env have not been removed.')
    print('Native MySQL connection and schema check passed.')

if __name__ == '__main__':
    main()
