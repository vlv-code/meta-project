# Security Policy

## Supported versions

Meta-Project follows the versioning policy of `CHANGELOG.md`: `>=1.0.0` is strict semantic versioning.

| Version line | Security fixes |
|---|---|
| `1.0.0.x` (the stable line) | yes |
| `1.0.0-beta.*` and older | no — upgrade |

## Reporting a vulnerability

Please do not open a public issue for a security problem. Use GitHub's private vulnerability reporting: the **Security** tab of the repository, **Report a vulnerability**.

What you can expect:

- an initial answer within 7 days;
- a fix, or a decision with its reason, within 30 days for the stable line;
- coordinated disclosure: you are told before a fix is published and credited in the release notes unless you prefer otherwise.

## What this framework does and does not promise

- **The hooks and guards are not a sandbox.** They prevent casual disclosure and casual monopoly calls from a command line; a role with a shell reaches the environment through code. The full declaration is the "honest boundary" paragraph of `skills/relay-handoff/references/dispatcher-loop.md`.
- **Secrets.** No script or hook of the framework reads, prints or logs the value of `ANTIGRAVITY_CSRF_TOKEN`, with one exception by design: the loopback client behind the four `conv-*` commands of `scripts/handoff_channel.py` reads the token into memory for one HTTP header sent to the loopback address of the Antigravity language server — after validating that the address is loopback — and never writes it to a file, a log or an error message. The hook guards deny command-line attempts to print it.
- **Default deny.** The boundary gate classifies every path by `.agents/project_knowledge/boundaries.md`; a path not mapped there is Red Zone.
- **Supply chain.** Zero external runtime dependencies: the Python standard library only.

## Out of scope

- Vulnerabilities of an agent harness itself (Antigravity, Claude Code, Cursor and others): report them to its vendor.
- A model following malicious instructions found in your own repository content: mitigations belong to your project.
