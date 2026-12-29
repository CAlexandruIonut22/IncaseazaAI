from datetime import date, datetime

from django.conf import settings
from django.utils import timezone


def now():
    t = timezone.localtime()
    if settings.DEMO_DATE:
        return datetime.combine(date.fromisoformat(settings.DEMO_DATE), t.timetz())
    return t


def today():
    return now().date()
