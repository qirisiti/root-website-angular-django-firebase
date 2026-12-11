from django.conf import settings
from django.db import models


class Profile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    username = models.CharField(max_length=50, blank=True)
    phone = models.CharField(max_length=32, blank=True)
    username_changes = models.PositiveSmallIntegerField(default=0)
    phone_changes = models.JSONField(default=list, blank=True)
    onboarding_complete = models.BooleanField(default=False)
