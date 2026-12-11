# root-website-angular-django-firebase

- `frontend/` contains the Angular browser app and dev proxy.
- `backend/` contains the Django JSON API, Firebase token verification, sessions, and profiles.
- Use the setup and verification commands in the README. Bind local servers to loopback.
- Firebase owns sign-in credentials. Django identifies accounts by Firebase UID and owns profile data and authorization.
- Keep Firebase Admin credentials and deployment secrets outside the repository. Use relative API URLs and preserve CSRF checks on session and profile writes.
