# Security Policy

## Supported Versions

| Version | Supported |
| ------- | --------- |
| `1.3.x` | Yes       |
| `1.2.x` | Yes       |
| `1.1.x` | Yes       |
| `< 1.1.0` | No      |

## Reporting a Vulnerability

Please **do not** report security vulnerabilities through public GitHub issues.

Instead, use GitHub's Private Vulnerability Reporting for this repository:

- https://github.com/triwifarma-commits/sitaka-academic-research-suite/security/advisories/new

Include as much detail as possible to help reproduce and assess the issue:

1. Affected component or command (CLI, MCP server, Setup Wizard, provider module, or installer script).
2. Steps to reproduce or proof-of-concept input.
3. Expected vs. observed security impact.

We aim to acknowledge reports within 72 hours and coordinate a fix before public disclosure.

## Built-in Security Practices

- **Credential isolation:** API keys and emails are stored locally in `.env` (excluded via `.gitignore` and `MANIFEST.in`) and redacted from diagnostic output and error traces.
- **Supply-chain pinning:** External MCP server templates pin exact versions, and GitHub Actions workflows pin actions by full commit SHA.
- **Installer verification:** Both `install.ps1` (`-Sha256`) and `install.sh` (`--sha256`) support optional SHA-256 checksum verification against tagged release archives.
- **Continuous auditing:** CI runs static secret-pattern checks, `pip-audit`, and `npm audit` on every push and pull request to `main`.
