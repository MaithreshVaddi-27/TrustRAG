# Reporting a security issue

Please keep vulnerability details out of public issues, pull requests and discussions.

If GitHub offers **Report a vulnerability** in this repository’s Security tab, use that private form. Otherwise, contact a maintainer through an established private channel. If you have no private contact, ask the maintainer to provide one without describing the vulnerability in public.

## What to include

- The affected commit, operating system and deployment mode.
- The smallest reproduction you can make with synthetic data in an isolated environment you control.
- What you expected, what happened and which users or data could be affected.
- Redacted logs or request IDs if they help explain the issue.

Remove credentials, cookies, tokens, private documents, model prompts and database connection strings. Stop testing if you encounter another user’s data. Coordinate disclosure with the maintainer.

## Running CiteLatch safely

Keep local services private. Set a fresh `JWT_SECRET` and review [deployment checks](docs/deployment/deployment-guide.md) before exposing a service. Check what leaves the machine when you opt into Gemini, web search or tracing. A model can still accept a false claim.

See the [controls and tests](docs/security/security-controls.md), [threat model](docs/security/threat-model.md) and [security workflow](.github/workflows/security.yml).
