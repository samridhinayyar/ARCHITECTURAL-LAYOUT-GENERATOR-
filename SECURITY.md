> V4 update: see **V4_SETUP.md** for the integrated calculation assistant, optional authenticated Ollama access and pilot hosting instructions. Older V3 AI restrictions below describe the previous release.

# Security and native MySQL setup

Install and start native MySQL Community Server using [MYSQL_SETUP.md](MYSQL_SETUP.md). The runtime requires MySQL. The launcher uses a restricted database account, not the administrator account. Keep `.env` private (mode 0600).

## Data and authorization

The database stores account email, Argon2id password hash, expiring hashed session-token records, project JSON, project names, and optional customer/site metadata (city, locality, country, state, orientation, road width, purpose, notes). No shared listing, public project links or administrator web interface exist. Customer/site information is currently collected for storage, not used to validate development permissions or drive layout generation. Projects are explicitly saved, not silently collected from unsaved drafts.

Every persistent-project lookup, edit and delete is scoped to the authenticated user ID obtained from the server-side session; client-supplied owner IDs are rejected. Random project IDs are not an authorization substitute. A request for another user's project returns the same 404 as a nonexistent project. Opening a project cannot expose another user's data via the application API. There is a 30-project quota per account. Project data is no longer stored in browser localStorage; the previous shared draft key is removed. Export older drafts in the older release before switching. Downloaded files are outside this authorization boundary. A person with physical OS access, DB administrator privileges or access to backups can still read data; this is application-level isolation, not end-to-end encryption.

## Implemented controls

- Argon2id password hashing; 12–128-character new passwords; no plaintext password stored.
- Cryptographically random session cookies, hashed bearer tokens stored in database, eight-hour expiration, rotation on login and invalidation on logout. HttpOnly and SameSite=Strict; Secure flag and HSTS when PUBLIC_ORIGIN uses HTTPS. Local loopback HTTP is a demo exception.
- CSRF tokens and explicit Origin validation on mutation requests, strict JSON content type, no permissive CORS, allowed Host checks. No JWT/token in browser storage.
- SQLAlchemy bound SQL parameters; server-derived ownership; separate non-root database account; no cross-account project listings.
- Content Security Policy (allows inline styles for the existing editor, but not inline scripts), clickjacking defense, no-store responses, referrer and MIME controls. Existing SVG sanitizer and escaped room labels retained.
- Bounded request bodies, per-IP/account login attempt limits, per-account request limits, concurrent expensive-work limit and project quotas. Rate limits are in-memory and single-process; they reset on restart and do not replace production gateway/DDoS controls.
- Public API documentation disabled; app binds to loopback; no database credentials in browser JavaScript; .env excluded from version control. Use `archlayout.py` as entrypoint; `engine_api.py` is a private internal geometry/test module and must never be exposed independently.

## Before any public deployment

This is a minor-project security baseline, not a certified security product. Configure a TLS reverse proxy (e.g. Nginx or Caddy) and a real domain, set PUBLIC_ORIGIN=https://your-domain, run `uvicorn archlayout:app --host 127.0.0.1 --port 8000 --proxy-headers --forwarded-allow-ips 127.0.0.1 --no-access-log` behind that proxy, and ensure the proxy strips untrusted forwarding headers and sets trusted ones. Restrict inbound firewall to HTTPS (and SSH from authorized sources if necessary); do not open MySQL 3306 or Uvicorn 8000 publicly. Use dedicated least-privilege DB credentials, encrypted database disks and backups, secrets management, patching, proxy-level body/time/rate limits and independent security review. Deploy the database on a private network, use TLS with certificate verification if remote, and validate against the real database. Production identity verification, password reset, MFA, email verification, audit logging, backup/restore drills, dependency vulnerability scanning and penetration testing are not yet implemented. No public deployment was performed.

## Tests and known limits

`python -m pip install -r requirements-test.txt` then `python -m unittest discover -v` runs the prior 28 architecture/API tests plus 5 new security tests. The security tests use an isolated SQLite SQLAlchemy adapter for tests (and the explicitly selected local guest launcher), not an automatic runtime fallback. They check two-user list/read/update/delete isolation, unauthorized requests, CSRF/origin checks, cookie and hash properties, logout invalidation, host and response headers, malformed/oversized requests, client-supplied owner IDs and login rate limiting. Live MySQL persistence and macOS launcher behavior, actual browser flows and public HTTPS deployment remain unverified in this environment. The full architecture remains schematic: plot-driven redesign, verified regulatory rules, construction, fire, structural and MEP certification are outside this version. No claim of 100% security or accuracy is made.

## Login-free VS Code demonstration

`python3 run_demo.py` explicitly enables guest mode with an in-memory SQLite store and loopback-only HTTP. It does not load MySQL or disable authorization: each new browser session receives a random server-issued HttpOnly SameSite cookie, and the same ownership and CSRF checks apply. Registration, login and logout endpoints are disabled in guest mode. There is no identity verification or persistent storage; all tabs in one browser profile share the session, and someone using that profile can access its projects. Export JSON before stopping or clearing cookies. Do not expose the guest launcher via a proxy or public network. The `archlayout.py` MySQL entrypoint continues to require account login. The academic PDFs included in this package describe the earlier authenticated MySQL version, not this optional guest launcher.
