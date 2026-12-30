# DevOps Service Monitor

[![CI](https://github.com/MeirG9/DevOps-Service-Monitor/actions/workflows/ci.yml/badge.svg)](https://github.com/MeirG9/DevOps-Service-Monitor/actions/workflows/ci.yml)
[![CD (GHCR)](https://github.com/MeirG9/DevOps-Service-Monitor/actions/workflows/cd.yml/badge.svg)](https://github.com/MeirG9/DevOps-Service-Monitor/actions/workflows/cd.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Containerized HTTP service availability monitor built with **Flask**, **Gunicorn**, **Prometheus**, **Grafana**, and automated **GitHub Actions CI/CD** (publishing container images to **GHCR** using GitHub's short-lived `GITHUB_TOKEN`).

---

## Architecture

```mermaid
flowchart LR
    Client["Client / curl"] --> API["Flask API (Gunicorn, non-root)"]
    API -->|"HTTP checks"| Targets["Registered Targets"]
    Prometheus["Prometheus"] -->|"GET /metrics"| API
    Prometheus -->|"scrape :9100"| Node["node-exporter"]
    Grafana["Grafana Dashboard"] --> Prometheus
```

- **Flask API (`app/main.py`)** runs under Gunicorn as non-root user (`UID 10001`), exposes health checks, service registration, and Prometheus gauges.
- **Prometheus (`prometheus/prometheus.yml`)** scrapes both the API and `node-exporter` over an isolated Docker bridge network.
- **Grafana (`grafana/`)** auto-provisions the Prometheus datasource and `service-monitor-dashboard.json`.
- **CI/CD (`.github/workflows/`)** runs `ruff`, `pytest`, Docker build verification, Trivy security scanning (`vuln,secret,misconfig`), and publishes container images to `ghcr.io/meirg9/devops-service-monitor` using GitHub's short-lived `GITHUB_TOKEN` (no static registry secrets).

---

## Quick Start

```bash
git clone https://github.com/MeirG9/DevOps-Service-Monitor.git
cd DevOps-Service-Monitor

cp .env.example .env
# Edit GRAFANA_ADMIN_PASSWORD in .env before starting
docker compose up --build -d
```

| Service | Default URL |
| :--- | :--- |
| Service Monitor API | `http://localhost:5000` |
| Prometheus | `http://localhost:9090` |
| Grafana | `http://localhost:3000` |

> Default credentials are configured via `.env` (`GRAFANA_ADMIN_USER` / `GRAFANA_ADMIN_PASSWORD`).

---

## API Reference

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Container liveness check (`{"status": "ok"}`) |
| `POST` | `/service` | Register a target (`name`, `url` `http/https`, `interval` `1–86400s`) |
| `GET` | `/service/<name>` | Fetch check counters and uptime ratio for a target |
| `GET` | `/metrics` | Prometheus metrics endpoint |

### Register a Target

```bash
curl -X POST http://localhost:5000/service \
  -H "Content-Type: application/json" \
  -d '{"name": "example", "url": "https://example.com", "interval": 30}'
```

---

## Local Development & Testing

```bash
python -m pip install -r app/requirements.txt -r requirements-dev.txt
ruff check app tests
PYTHONPATH=. pytest -v
```

---

## Dashboard Preview

![Service Monitor Grafana Dashboard](docs/dashboard.jpg)

---

## Project Structure

```text
DevOps-Service-Monitor/
├── .github/
│   ├── dependabot.yml
│   └── workflows/
│       ├── ci.yml          # ruff, pytest, docker build, Trivy scan
│       └── cd.yml          # GHCR image publish (GITHUB_TOKEN)
├── app/
│   ├── main.py
│   └── requirements.txt
├── docs/
│   └── dashboard.jpg
├── grafana/
│   ├── dashboards/
│   │   └── service-monitor-dashboard.json
│   └── provisioning/
├── prometheus/
│   └── prometheus.yml
├── tests/
│   └── test_app.py
├── .dockerignore
├── .env.example
├── .gitignore
├── Dockerfile
├── docker-compose.yml
├── LICENSE
├── requirements-dev.txt
└── SECURITY.md
```

## Security

See [SECURITY.md](SECURITY.md) for vulnerability reporting and deployment hardening notes.

## License

Released under the [MIT License](LICENSE).
