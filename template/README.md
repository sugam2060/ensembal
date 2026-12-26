# Email templates

HTML for the emails about a login. **The app does not use them yet:** it still sends plain text.

| File | Sent when | Subject | Fill in |
|---|---|---|---|
| `verify-email.html` | Someone signs up | Confirm your email | `{{action_url}}` |
| `forgot-password.html` | Someone asks to reset | Reset your password | `{{action_url}}` |
| `password-reset.html` | A password has been reset | Your password was changed | `{{forgot_password_url}}` |

Escape every value for HTML before putting it in. The 1 hour in the text is Better Auth's default
link lifetime; change it here if the setting changes.

Open a file in a browser to preview it. Mail apps render HTML differently from browsers, so send
yourself a test before relying on a change.
