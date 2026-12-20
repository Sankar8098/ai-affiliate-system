# Contributing

Thanks for your interest in improving the AI Affiliate System. This is an
early-stage, actively maintained project; small, focused contributions are
very welcome.

## Ground rules

- **No secrets in code, issues, or pull requests.** Configuration goes in
  environment variables only (see `.env.example`).
- **Compliance first.** Do not add marketplace scraping, unsolicited or
  duplicate DMs, or anything that bypasses Meta, Amazon, or other platform
  policies. Instagram publishing and DM automation must stay disabled by
  default and gated behind explicit configuration.
- **No non-commercial assets in commercial paths.** For example, OmniVoice
  (CC BY-NC) must not be used to voice affiliate content.
- Keep changes small and preserve existing behaviour unless a bug fix
  requires otherwise.

## Development setup

```bash
git clone https://github.com/Sankar8098/ai-affiliate-system.git
cd ai-affiliate-system
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt pytest
.venv/bin/python -m pytest tests -q
.venv/bin/uvicorn app.main:app --reload --port 8000
```

FFmpeg must be installed for video rendering (`ffmpeg -version`).

## Pull requests

1. Fork the repository and create a branch from `main`.
2. Add or update tests for behaviour you change.
3. Run the full test suite (`pytest tests -q`) — CI runs the same checks.
4. Describe what changed, why, and how you verified it in the PR template.

## Reporting bugs

Use the bug report issue template. Include steps to reproduce, expected vs.
actual behaviour, and your environment — never paste tokens or API keys.
For security issues, see [SECURITY.md](SECURITY.md) instead of opening a
public issue.
