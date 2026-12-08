# Security scope

NEXORA Vote is intended for local, supervised simulated elections. Public elections require independent assurance for ballot secrecy, integrity, accessibility, operational resilience, and verifiability beyond this prototype.

- Staff credentials use Werkzeug scrypt hashing. Flask-Login verifies the stored account role and session version. Password changes and account status changes expire earlier sessions. Login attempts are rate-limited by account and source address.
- Session cookies are HttpOnly and SameSite=Lax, and are marked Secure for the HTTPS deployment profile. Flask-WTF enforces CSRF checks on state-changing requests. Jinja escapes ordinary user content. Content security policy constrains resource loading to the local origin.
- Runtime directories use private modes where POSIX modes apply. On Windows the default files inherit the current user’s Local AppData access controls. A custom directory must be restricted by the operator. The database and Fernet key must stay separate.
- Photo uploads are size-limited, opened as actual JPEG, PNG or WebP images, and re-encoded to JPEG without EXIF metadata. CSV exports neutralize fields that spreadsheets could interpret as formulas.
- SQLite constraints and one serialized write transaction protect against repeated clicks, competing requests, and partially stored ballots.
- Audit history is protected by application permissions. Someone with sufficient operating-system or database access can alter it and may inspect or correlate records.

The default launcher binds only to `127.0.0.1`, uses Waitress, and runs with Flask debug and Waitress tracebacks disabled. A separate, reviewed deployment with a production WSGI server, an HTTPS reverse proxy, a restricted data directory, secure keys, and explicit trusted hosts is required for remote access. Bootstrap the administrator locally before exposing the service and keep access limited to your test operators.

The application has no reliable liveness or anti-replay defense. The local face check verifies similarity to a claimed template only. It is unsuitable as a standalone authentication control for unsupervised or high-stakes elections.
