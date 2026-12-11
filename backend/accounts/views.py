import json
import logging
import re
from datetime import datetime, timedelta

from django.contrib.auth import get_user_model, login, logout
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods, require_safe

from .firebase import InvalidIdentity, verify_identity
from .models import Profile

logger = logging.getLogger(__name__)
USERNAME_CHANGE_LIMIT = 3
PHONE_CHANGE_LIMIT = 2
PHONE_CHANGE_WINDOW = timedelta(days=7)


def recent_phone_changes(profile, now):
    cutoff = now - PHONE_CHANGE_WINDOW
    return [value for value in profile.phone_changes if datetime.fromisoformat(value) > cutoff]


def read_object(request):
    try:
        payload = json.loads(request.body)
    except (ValueError, UnicodeError):
        return None
    return payload if isinstance(payload, dict) else None


def account_data(request, user):
    details = user.profile
    recent = recent_phone_changes(details, timezone.now())
    phone_resets_at = None
    if len(recent) >= PHONE_CHANGE_LIMIT:
        phone_resets_at = (datetime.fromisoformat(recent[0]) + PHONE_CHANGE_WINDOW).isoformat()
    return {
        "usernameChangesRemaining": USERNAME_CHANGE_LIMIT - details.username_changes,
        "phoneChangesRemaining": PHONE_CHANGE_LIMIT - len(recent),
        "phoneChangesResetAt": phone_resets_at,
        "email": user.email,
        "isSuperuser": user.is_staff and user.is_superuser,
        "emailVerified": request.session.get("email_verified", False),
        "username": details.username,
        "phone": details.phone,
        "onboardingComplete": details.onboarding_complete,
    }


def csrf_failure(request, reason=""):
    return JsonResponse({"error": "Refresh the page and try again."}, status=403)


@require_safe
def health(request):
    return JsonResponse({"status": "ok"})


@never_cache
@ensure_csrf_cookie
@require_http_methods(["GET", "POST", "DELETE"])
def session(request):
    if request.method == "GET":
        account = account_data(request, request.user) if request.user.is_authenticated else None
        return JsonResponse({"account": account})

    if request.method == "DELETE":
        logout(request)
        return JsonResponse({"account": None})

    payload = read_object(request)
    token = payload.get("idToken") if payload is not None else None
    if not isinstance(token, str) or not token or len(token) > 16384:
        return JsonResponse({"error": "A Firebase ID token is required."}, status=400)

    try:
        uid, email, email_verified = verify_identity(token)
    except InvalidIdentity:
        return JsonResponse({"error": "Sign-in could not be verified."}, status=401)
    except Exception as error:
        logger.warning("Firebase verification unavailable (%s)", type(error).__name__)
        return JsonResponse({"error": "Sign-in is temporarily unavailable."}, status=503)

    # The prefixed Firebase UID is the internal key. The profile name is editable.
    with transaction.atomic():
        user, created = get_user_model().objects.get_or_create(
            username=f"firebase:{uid}", defaults={"email": email, "password": "!"},
        )
        if not user.is_active:
            return JsonResponse({"error": "This account is disabled."}, status=403)
        if not created and user.email != email:
            user.email = email
            user.save(update_fields=["email"])
        Profile.objects.get_or_create(user=user)
    login(request, user)
    request.session["email_verified"] = email_verified
    return JsonResponse({"account": account_data(request, user)})


@never_cache
@require_http_methods(["GET", "PATCH"])
def profile(request):
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Sign in to view your profile."}, status=401)
    if request.method == "GET":
        return JsonResponse({"account": account_data(request, request.user)})

    payload = read_object(request)
    if not payload or payload.keys() - {"username", "phone", "onboardingComplete"}:
        return JsonResponse({"error": "Invalid profile update."}, status=400)

    changes = {}
    for key, limit in (("username", 50), ("phone", 32)):
        if key not in payload:
            continue
        value = payload[key]
        if not isinstance(value, str) or len(value.strip()) > limit:
            return JsonResponse({"error": f"Invalid {key}."}, status=400)
        changes[key] = value.strip()
    if changes.get("phone") and not re.fullmatch(r"\+?[0-9][0-9 ().-]*", changes["phone"]):
        return JsonResponse({"error": "Enter a valid phone number."}, status=400)
    if "onboardingComplete" in payload:
        if payload["onboardingComplete"] is not True:
            return JsonResponse({"error": "Invalid onboarding status."}, status=400)
        changes["onboarding_complete"] = True

    details = request.user.profile
    now = timezone.now()
    if "username" in changes and changes["username"] != details.username:
        if details.username_changes >= USERNAME_CHANGE_LIMIT:
            return JsonResponse({"error": "You have used all three username changes."}, status=429)
        if details.username or details.username_changes:
            changes["username_changes"] = details.username_changes + 1

    if "phone" in changes and changes["phone"] != details.phone:
        recent = recent_phone_changes(details, now)
        if len(recent) >= PHONE_CHANGE_LIMIT:
            return JsonResponse({"error": "You have used both phone changes for this week."}, status=429)
        if details.phone or details.phone_changes:
            changes["phone_changes"] = [*recent, now.isoformat()]

    updated = Profile.objects.filter(
        pk=details.pk, username=details.username, username_changes=details.username_changes,
        phone=details.phone, phone_changes=details.phone_changes,
    ).update(**changes)
    if not updated:
        return JsonResponse({"error": "Your profile changed in another request. Refresh and try again."}, status=409)
    details.refresh_from_db()
    return JsonResponse({"account": account_data(request, request.user)})
