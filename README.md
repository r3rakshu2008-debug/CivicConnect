# CivicConnect

CivicConnect is a Flask civic issue reporting demonstration built with SQLite, SQLAlchemy, Flask-Login, Flask-WTF and scikit-learn. It is designed for local ideathon demos. Seed records are not included: all statistics shown come from records created in the local database.

## Windows Command Prompt setup

1. Open Command Prompt in this folder.
2. Activate the provided environment: `venv\Scripts\activate.bat`
3. Install packages from the preserved requirements file if needed: `python -m pip install -r requirements.txt`
4. Copy configuration and create private keys: `copy .env.example .env`, then open `.env` in Notepad. Replace `SECRET_KEY` and `ADMIN_SETUP_KEY` with long random values. The first-admin setup page stays unavailable when the setup key is missing, and disables itself after an admin is created.
5. Initialize tables: `flask --app app init-db`
6. Run locally: `python app.py`
7. Open `http://127.0.0.1:5000/admin/setup` and enter the setup key to create the first admin. Admin sign-in then uses the normal login page.

The app creates `civicconnect.db` and private uploads in `uploads\`. Keep both out of public source control. `requirements.txt` was preserved.

Flask-Migrate is initialized. After changing models, generate and apply a migration with `flask --app app db migrate -m "Describe the schema change"` and `flask --app app db upgrade`.

## Demonstration workflow

- Register a citizen, sign in, create a complaint with coordinates and test support from a second citizen account.
- The complaint form provides similarity suggestions while typing. Similarity only suggests existing reports; it never blocks submission.
- In Admin console → Manage service catalog, configure departments and wards/service areas first. Register an authority with those choices and a PDF/JPG/PNG verification document. Admin reviews it in the admin console and assigns reports. Approved authorities only see their assigned work.
- Authority staff can update status and add internal notes. The citizen sees status events, not private notes.
- The notification inbox receives report assignments, community support, status changes and authority application decisions. Notifications are private to the recipient and can be marked read.
- Admin may override the model urgency only with a reason, which is written to the audit log.
- `/explore` displays reports with submitted coordinates. Map markers, filters and heat layer use real database entries. Do not enter a real person's private address for a public demonstration.

## AI limitations

The TF-IDF + logistic-regression pipeline is in `services/urgency.py`. It uses title, description, category and the citizen-provided location text, plus a safety-signal rule. Its small hand-labelled sample is demonstration data. The score is uncalibrated and is not a measure of real-world accuracy or suitable for emergency dispatch. Officials should review urgency, and citizens cannot set it themselves.

## Demo scope

- The language selector translates common interface labels, navigation, forms and status/urgency terms in seven Indian languages. Long-form explanatory copy is still English; citizen-submitted descriptions are intentionally preserved as entered.
- Authorities need an admin-configured department and jurisdiction before registering. Catalog entries in use cannot be deleted.
- Notifications are in-app only; email, SMS and push delivery need a separately configured provider and are not included.
- AI uses the written location context but not coordinate-based spatial analysis. Its sample set is demonstration data only.
- There is no browser automation or independent security audit. The included tests exercise the core server routes and data permissions.

## Code layout

- `app.py`: Flask application, security setup, shared helpers and initialization.
- `models.py`: SQLAlchemy user, complaint, activity, notification and service-catalog models.
- `routes.py`: citizen, authority, map, admin, notification and account endpoints.
- `config.py`: environment-backed session, database and upload configuration.
- `constants.py` and `web_helpers.py`: shared platform vocabulary, authorization checks, catalog helpers, audit events and notifications.
- `services/urgency.py`: demo TF-IDF model and prediction metadata.
- `templates/` and `static/`: responsive pages, maps, charts and offline interface translations.
- `tests/test_app.py`: Flask integration tests.

## Security notes

CSRF protection is enabled for forms; passwords use Werkzeug hashes; roles are checked on the server; uploads have an 8 MB limit and extension allowlist; citizen complaint details and attachment downloads require authorization; map/API responses omit names and contact details. Use a strong `SECRET_KEY`, HTTPS and `COOKIE_SECURE=1` behind HTTPS for a real deployment. This demo is not a production government service and has not had a security audit. Do not use real identity documents or sensitive citizen data in an ideathon demo.

Admin setup requires `ADMIN_SETUP_KEY`; when unset, setup returns unavailable. Once an admin exists, the setup endpoint is disabled.

## Verification

Run: `python -m unittest discover -s tests -v`. The integration suite checks public pages and map data, report submission and urgency, owner-only tracking, support, account settings, authority approval and private document access, admin assignment/catalog management, authority status updates, and notification privacy/read state. Also complete the manual workflow above to check the visual map and browser behavior.

## Temporary HTTPS preview

Install Cloudflare `cloudflared` from its official Windows distribution. Start Flask bound to localhost (`HOST=127.0.0.1`) and port 5000. In a second Command Prompt run: `cloudflared tunnel --url http://localhost:5000`. Cloudflare Quick Tunnel prints a temporary public HTTPS URL. Only use disposable demo accounts and non-sensitive data, keep the admin setup key private, and stop the tunnel with Ctrl+C when the demo ends. Quick Tunnel is not a production deployment.

## Render demo deployment

The root `render.yaml` defines a Render web service and PostgreSQL database. Put this project in a Git repository and connect that repository to Render, then create a Blueprint from `render.yaml`. Render builds with `pip install -r requirements.txt`, applies migrations at startup, and serves the app with Gunicorn on Render's assigned port. The Blueprint generates `SECRET_KEY` and `ADMIN_SETUP_KEY`; use the latter on `/admin/setup` to create the first administrator.

The included Blueprint uses Render's free web and PostgreSQL plans for a short demo. Free web services can sleep when idle, and the free PostgreSQL database expires after 30 days. Uploaded documents and images use local filesystem storage and can be lost on redeploy or restart; use demonstration files only. Do not deploy real identity documents or sensitive citizen information.
