from threading import Lock

from django.conf import settings

_app_lock = Lock()


class InvalidIdentity(Exception):
    pass


def verify_identity(token):
    import firebase_admin
    from firebase_admin import auth

    if not settings.FIREBASE_PROJECT_ID:
        raise RuntimeError("FIREBASE_PROJECT_ID is missing.")

    with _app_lock:
        try:
            app = firebase_admin.get_app()
        except ValueError:
            app = firebase_admin.initialize_app(options={"projectId": settings.FIREBASE_PROJECT_ID})

    try:
        claims = auth.verify_id_token(token, app=app, check_revoked=True)
    except (auth.InvalidIdTokenError, auth.ExpiredIdTokenError, auth.RevokedIdTokenError,
            auth.UserDisabledError, auth.UserNotFoundError):
        raise InvalidIdentity from None

    email = claims.get("email")
    uid = claims.get("uid")
    provider = claims.get("firebase", {}).get("sign_in_provider")
    if not email or len(email) > 254 or not uid or provider not in {"password", "google.com"}:
        raise InvalidIdentity
    return uid, email.strip().lower(), claims.get("email_verified") is True
