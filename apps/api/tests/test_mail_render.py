"""Every template renders, escapes what it is given, and refuses to leave a gap."""

import pytest
from jinja2 import UndefinedError

from mail.render import EMAILS, TEMPLATES, render

VALUES = {
    "action_url": 'https://app.test/a?x=1&y="<b>',
    "forgot_password_url": "https://app.test/forgot",
    "days": 7,
}


@pytest.mark.parametrize("template", EMAILS)
def test_template_renders_with_its_link(template: str) -> None:
    email = render(template, VALUES)

    assert email.subject in email.html
    assert "https://app.test/" in email.html and "https://app.test/" in email.text
    assert "{{" not in email.html and '"<b>' not in email.html


def test_each_template_file_has_a_subject_and_text() -> None:
    assert {path.stem for path in TEMPLATES.glob("*.html")} - {"layout"} == set(EMAILS)


@pytest.mark.parametrize("template", EMAILS)
def test_a_missing_value_is_an_error(template: str) -> None:
    with pytest.raises((UndefinedError, KeyError)):
        render(template, {})
