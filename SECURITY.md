# Security policy

## Reporting a vulnerability

Email **privacy@canaone.ca** with the subject "cityguide-mcp security". Please do not open a public issue for a vulnerability.

Include the version or commit, the steps to reproduce, and what an attacker could do. Do not send personal data or real credentials.

## Supported versions

Fixes go into the latest release on the `main` branch.

## Scope

The server is read-only: it reads local guide files and exposes three tools (`search_guides`, `get_guide`, `list_guides`). It needs no credentials. Reports about reading files outside the content folder, code execution, or crashes caused by tool input are especially useful.
