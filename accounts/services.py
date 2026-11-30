"""Business rules for accounts: admin creation, blocking, promotion and reset links."""

import logging

from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.db import transaction
from django.http import HttpRequest
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.utils.translation import gettext as _

from accounts.models import User
from core.errors import DomainError

logger = logging.getLogger(__name__)


class NotAnAdminError(DomainError):
    """Someone who is not an admin tried to do an admin-only action."""


class SelfBlockError(DomainError):
    """An admin tried to block their own account."""


class LastAdminError(DomainError):
    """The change would leave the site without an active admin."""


def other_active_admin_exists(excluding: User) -> bool:
    """Is there an admin who can sign in, other than ``excluding``?"""
    return (
        User.objects.filter(is_staff=True, is_superuser=True, is_active=True)
        .exclude(pk=excluding.pk)
        .exists()
    )


def require_admin(actor: User) -> None:
    """Refuse the action unless ``actor`` is an admin."""
    if not actor.is_admin:
        raise NotAnAdminError(_("Only admins can do this."))


def create_admin(
    *, email: str, display_name: str, password: str, must_change_password: bool = True
) -> User:
    """Create an admin account; by default the admin must change the password at first sign-in."""
    user_model = get_user_model()
    admin: User = user_model.objects.create_superuser(
        email=email,
        display_name=display_name,
        password=password,
        must_change_password=must_change_password,
    )
    logger.info("admin account created", extra={"user_id": admin.pk})
    return admin


@transaction.atomic
def set_admin_password(*, user: User, password: str, must_change_password: bool) -> User:
    """Set an admin's password from deployment settings, and make sure the account can sign in."""
    user.set_password(password)
    user.must_change_password = must_change_password
    user.is_active = True
    user.save(update_fields=["password", "must_change_password", "is_active"])
    logger.info("admin password set from settings", extra={"user_id": user.pk})
    return user


@transaction.atomic
def block_user(*, actor: User, target: User) -> User:
    """Stop ``target`` from signing in. Their household memberships are kept."""
    require_admin(actor)
    if actor.pk == target.pk:
        raise SelfBlockError(_("You cannot block yourself."))
    if target.is_admin and target.is_active and not other_active_admin_exists(target):
        raise LastAdminError(_("There must always be at least one active admin."))
    target.is_active = False
    target.save(update_fields=["is_active"])
    return target


@transaction.atomic
def unblock_user(*, actor: User, target: User) -> User:
    """Let a blocked user sign in again."""
    require_admin(actor)
    target.is_active = True
    target.save(update_fields=["is_active"])
    return target


@transaction.atomic
def promote_to_admin(*, actor: User, target: User) -> User:
    """Give ``target`` full admin rights (admins can promote other admins)."""
    require_admin(actor)
    target.is_staff = True
    target.is_superuser = True
    target.save(update_fields=["is_staff", "is_superuser"])
    return target


def build_reset_link(request: HttpRequest, user: User) -> str:
    """Return a one-time password reset link, for an admin to hand to a user."""
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    path = reverse("accounts:password_reset_confirm", kwargs={"uidb64": uid, "token": token})
    return request.build_absolute_uri(path)


def clear_forced_password_change(user: User) -> None:
    """Record that the user has chosen their own password."""
    if user.must_change_password:
        user.must_change_password = False
        user.save(update_fields=["must_change_password"])
