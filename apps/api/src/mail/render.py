"""Turns a queued template name and its values into the email that is sent."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

TEMPLATES = Path(__file__).parent / "templates"

# Values are HTML-escaped, and a missing one is an error, never a blank link.
environment = Environment(
    loader=FileSystemLoader(TEMPLATES), autoescape=True, undefined=StrictUndefined
)


@dataclass(frozen=True)
class Rendered:
    subject: str
    text: str
    html: str


# Subject and plain-text copy of each template, for mail apps that do not show HTML.
EMAILS: dict[str, tuple[str, str]] = {
    "verify-email": (
        "Confirm your email",
        "Confirm your email address:\n{action_url}\n\nThe link expires in 1 hour. "
        "If you did not sign up, ignore this and do not confirm.",
    ),
    "forgot-password": (
        "Reset your password",
        "Choose a new password:\n{action_url}\n\nThe link expires in 1 hour. "
        "If you did not ask, ignore this.",
    ),
    "password-reset": (
        "Your password was changed",
        "The password for your login was changed, and other sessions were signed out.\n\n"
        "If this was not you, choose a new password now:\n{forgot_password_url}",
    ),
    "existing-login": (
        "You already have a login",
        "Someone tried to sign up with this address. If it was you, sign in, "
        "or choose a new password:\n{forgot_password_url}",
    ),
    "invitation": (
        "You have been invited",
        "Accept your invitation:\n{action_url}\n\nThe link works once and expires in {days} days.",
    ),
}


def render(template: str, data: Mapping[str, object]) -> Rendered:
    subject, text = EMAILS[template]
    html = environment.get_template(f"{template}.html").render(data)
    return Rendered(subject, text.format_map(data), html)
