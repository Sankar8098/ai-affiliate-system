# Security Policy

## Supported versions

This project is pre-1.0. Security fixes are applied to the latest code on
the `main` branch.

## Reporting a vulnerability

Please do **not** open a public issue for security problems, and never paste
tokens, API keys, or other credentials into issues or pull requests.

Report privately through GitHub: open the repository's **Security** tab and
choose **Report a vulnerability** (private vulnerability reporting). Include:

- a description of the issue and its impact,
- steps to reproduce (with dummy data only),
- the affected version or commit.

You can expect an acknowledgement from the maintainer, and a fix or a clear
explanation of the outcome. Please allow reasonable time for a fix before
public disclosure.

## Deployment notes for operators

- Set a strong `ADMIN_TOKEN` in production; private APIs require it and only
  `/health` is public.
- Keep `INSTAGRAM_ENABLED=false` and `DM_ENABLED=false` until the correct
  Professional account and Meta permissions are verified.
- Store all secrets in environment variables (see `.env.example`); rotate
  any credential that has ever been shared in chat or committed by mistake.
