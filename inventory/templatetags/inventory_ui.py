"""Template filters for the stock pages."""

from django import template
from django.utils.translation import gettext as _
from django.utils.translation import ngettext

from catalog.measures import LOCATION_CHOICES
from inventory.defaults import ExpiryStatus

register = template.Library()


@register.filter
def expiry_text(status: ExpiryStatus) -> str:
    """ "expires tomorrow", "expired 2 days ago" and so on, in the active language."""
    days = status.days
    if status.state == "none" or days is None:
        return ""
    if days < 0:
        return ngettext("expired %(n)s day ago", "expired %(n)s days ago", -days) % {"n": -days}
    if days == 0:
        return _("expires today")
    if days == 1:
        return _("expires tomorrow")
    return _("expires in %(n)s days") % {"n": days}


@register.filter
def place_name(value: str) -> str:
    """The translated name of a storage place ("fridge" becomes "Fridge" or "Réfrigérateur")."""
    return str(dict(LOCATION_CHOICES).get(value, value))
