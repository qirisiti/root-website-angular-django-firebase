# Root Website · Angular, Django, and Firebase

An authentication starter with Angular 22, Django 6.1, and Firebase Authentication. It includes email/password registration, email confirmation, password recovery, Google sign-in, profile setup, and Django Admin access for superusers.

Firebase signs users in and issues ID tokens. Django verifies those tokens, identifies accounts by Firebase UID, and creates an HttpOnly session. Django owns profiles and staff permissions. Angular sends CSRF tokens on writes.

## Configure Firebase

1. Create a Firebase project and register a web app.
2. Enable **Email/Password** and **Google** under Authentication. Add `127.0.0.1` to Authorized domains for local development.
3. Copy `frontend/public/firebase-config.example.json` to `frontend/public/firebase-config.json` and fill in your web app configuration.
4. Configure Firebase Admin credentials for the same project. For local development, keep the service-account JSON outside the repo or in `backend/.secrets/`. Put its absolute path in `GOOGLE_APPLICATION_CREDENTIALS`.

## Run locally

In one terminal, use Python 3.13:

```bash
cd backend
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
# Edit .env and set a unique secret, Firebase project ID, and credential path.
set -a
source .env
set +a
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

In a second terminal:

```bash
cd frontend
nvm install
nvm use
cp .env.example .env
npm ci
npm start
```

Open http://127.0.0.1:4200 for the setup guide. Select **Sign in** in the navbar to open the account page. Use `127.0.0.1` for both servers so the browser sends the Django session cookie on both ports. Angular proxies `/api/` to Django. The frontend's `BACKEND_URL` configures its **Admin** link, and Django's `FRONTEND_URL` configures its **View site** link.

For deployment, serve Angular, `/api/`, and `/admin/` on one HTTPS origin. Configure the Django secret, allowed host, and Firebase credentials, apply migrations, and serve the files produced by `python manage.py collectstatic` under `/static/`.

## API

| Method | Path | What it does |
| --- | --- | --- |
| GET | `/api/health/` | Checks API availability |
| GET | `/api/auth/session/` | Reads the account and sets the CSRF cookie |
| POST | `/api/auth/session/` | Exchanges a Firebase ID token for a Django session |
| DELETE | `/api/auth/session/` | Ends the Django session |
| GET, PATCH | `/api/profile/` | Reads or updates the current user's profile |

## Verify

- Backend, with its environment loaded: `python manage.py check` and `python manage.py test`.
- Frontend: `npm run build`.
- In a browser, test registration, email confirmation, password recovery, Google sign-in, profile updates, and sign-out. A Django staff superuser should see **Admin** after signing in.

Local environment files, Firebase credential files, generated Firebase web config, databases, and build output are ignored. The committed config examples use placeholders.
