# Security policy

## Credential handling

- Never commit `.env`, `.tg_notify`, API keys, bot tokens, passwords, session cookies, or database files.
- Store runtime credentials in environment variables or a local, untracked environment file with restrictive filesystem permissions.
- Treat any credential that appeared in a public commit as compromised. Revoke or rotate it immediately; deleting the file from the latest tree does not invalidate the credential or erase older Git history.
- Before publishing a new release, review the full diff and run a secret scanner against the repository history.

## Deployment boundary

The current application is a single trusted-user instance. Basic Auth is an access gate, not per-user identity or task ownership. Do not expose one instance to multiple unrelated users or store sensitive user data until server-side identity, authorization, and task ownership are implemented.

## Reporting

If you discover a security issue, do not publish credentials or exploit details in a public issue. Contact the repository maintainer privately with a concise description and safe reproduction notes.
