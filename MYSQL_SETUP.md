> V4 update: see **V4_SETUP.md** for the integrated calculation assistant, optional authenticated Ollama access and pilot hosting instructions. Older V3 AI restrictions below describe the previous release.

# Native MySQL setup (macOS)

Install MySQL Community Server 8.4 LTS for your Mac's CPU and macOS version: https://dev.mysql.com/downloads/mysql/ . Run `uname -m` to check (arm64 = Apple Silicon; x86_64 = Intel). Choose the native DMG/PKG. Set a strong administrator password and start the server using its MySQL preference pane / service controls. See https://dev.mysql.com/doc/refman/8.4/en/macos-installation-pkg.html . If Homebrew is already installed, an alternative is `brew install mysql@8.4` followed by `brew services start mysql@8.4`; follow its post-installation instructions to secure the root account.

For a local demonstration, configure the MySQL server's `[mysqld]` `bind-address=127.0.0.1` and restrict its other listeners (including MySQL X Protocol port 33060, if enabled). Restart the service after config changes. Do not make the database reachable from the LAN or internet. Verify with `lsof -nP -iTCP:3306 -sTCP:LISTEN` and `lsof -nP -iTCP:33060 -sTCP:LISTEN`. For public deployment, follow SECURITY.md. Do not expose Uvicorn directly.

Extract the ZIP to Downloads. In Terminal or VS Code run:

```bash
cd ~/Downloads/secure_residential_mysql && bash START.command
```

First run installs Python dependencies, asks for the native MySQL administrator username/password once, creates `layout_studio` if needed, creates a random dedicated application account and writes a mode-0600 `.env`. The password input is hidden. It never saves the administrator password. Later starts reuse `.env`. Open http://127.0.0.1:8000 and register an application account (different from the MySQL account). Stop the app with Control+C. The database continues running independently. Do not delete `.env` or the MySQL data directory when restarting. Existing native schema data is not dropped. If an earlier deployment stored data elsewhere, back it up and import it separately; this ZIP does not migrate data automatically.

## Manual setup (when admin authentication is socket-only or a custom MySQL server is used)

Use `/usr/local/mysql/bin/mysql -u root -p` or `mysql -u root -p` if the client is on PATH. On a Homebrew installation, the client can be at `$(brew --prefix mysql@8.4)/bin/mysql`. In the MySQL prompt, substitute a strong unique password for the placeholder (use letters, digits and underscores to simplify the .env file). If the account already exists, do not reset it without authorization; use an alternative account name or its existing credentials.

```sql
CREATE DATABASE IF NOT EXISTS layout_studio CHARACTER SET utf8mb4;
CREATE USER 'layout_app'@'localhost' IDENTIFIED BY 'YOUR_UNIQUE_STRONG_PASSWORD';
CREATE USER 'layout_app'@'127.0.0.1' IDENTIFIED BY 'YOUR_UNIQUE_STRONG_PASSWORD';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, REFERENCES, INDEX ON layout_studio.* TO 'layout_app'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, REFERENCES, INDEX ON layout_studio.* TO 'layout_app'@'127.0.0.1';
EXIT;
```

In the project folder: `cp -n .env.example .env && chmod 600 .env`. Open `.env` in VS Code; replace `REPLACE_WITH_UNIQUE_PASSWORD` with the password used above and adjust host, port, database and username if necessary. Then run `bash START.command`. If port 8000 is occupied, stop the old app. If MySQL rejects authentication, check the account host, service and password without posting secrets in chat. A remote server requires a trusted CA via MYSQL_SSL_CA.

## Verification

The native server is required at runtime. The automated account-isolation unit tests use an isolated in-memory test adapter; this is not a deployment option. Run `python -m pip install -r requirements-test.txt` and `python -m unittest discover -v` inside the virtual environment. Live MySQL smoke testing must be done on the installed server. Create two independent application accounts and verify that each only lists its own saved projects. Do not use real customer data in testing.
