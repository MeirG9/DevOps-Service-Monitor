# Security Policy

## Reporting a Vulnerability

If you discover a security vulnerability in this repository, please report it privately via GitHub Security Advisories (**Security → Report a vulnerability**) rather than opening a public issue.

## Operational Security Notes

- The monitoring API is designed for trusted internal networks; deploy behind a reverse proxy with TLS and authentication before exposing it externally.
- Override default Grafana credentials via `.env` (never commit `.env`).
- Containers run with `no-new-privileges:true` and the API image runs as a non-root user (`UID 10001`).
