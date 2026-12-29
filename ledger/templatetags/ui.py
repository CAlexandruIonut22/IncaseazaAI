from functools import lru_cache

from django import template
from django.conf import settings
from django.utils.safestring import mark_safe

from ledger.rules import money

register = template.Library()
register.filter("lei", money)


@register.simple_tag
@lru_cache(maxsize=60)
def icon(name):
    if not name.replace("-", "").isalnum():
        return ""
    svg = (settings.BASE_DIR / "assets/icons" / (name + ".svg")).read_text()
    return mark_safe(
        svg.replace("<svg", '<svg aria-hidden="true" focusable="false"', 1)
    )


@register.filter
def initials(person):
    return (
        (person.first_name[:1] + person.last_name[:1]) or person.username[:2]
    ).upper()


@register.filter
def color(customer):
    return ("sky", "violet", "orange", "mint")[sum(map(ord, customer.code)) % 4]
