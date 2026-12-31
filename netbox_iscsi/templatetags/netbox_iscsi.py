from functools import cache
from hashlib import sha256
from pathlib import Path

from django import template
from django.templatetags.static import static

register = template.Library()
STATIC = Path(__file__).resolve().parent.parent / 'static'


@cache
def digest(path):
    return sha256((STATIC / path).read_bytes()).hexdigest()[:12]


@register.simple_tag
def versioned_static(path):
    """
    URL of a static file that changes with its content, so browsers never keep an outdated copy.
    """
    return f'{static(path)}?v={digest(path)}'
