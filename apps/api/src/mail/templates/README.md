# Email templates

The worker renders these with Jinja when it sends an email. `layout.html` holds the design; each
other file holds one email's words. The subject and plain-text copy are in `../render.py`.

| File | Sent when | Values |
|---|---|---|
| `verify-email.html` | Someone signs up | `action_url` |
| `forgot-password.html` | Someone asks to reset | `action_url` |
| `password-reset.html` | A password has been reset | `forgot_password_url` |
| `existing-login.html` | Someone signs up with a taken address | `forgot_password_url` |
| `invitation.html` | An owner or admin invites someone | `action_url`, `days` |

The 1 hour in the text is Better Auth's default link lifetime; change it here and in `render.py` if
the setting changes. Mail apps render HTML differently from browsers, so send yourself a test
before relying on a design change.
