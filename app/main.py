import logging
import os
import threading
import time
from typing import Any
from urllib.parse import urlparse

import requests
from flask import Flask, Response, jsonify, request
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Gauge,
    generate_latest,
)

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# In-memory service store guarded by a lock
services: dict[str, dict[str, Any]] = {}
services_lock = threading.Lock()
_monitor_started = False
_monitor_start_lock = threading.Lock()

# Prometheus metrics registry
registry = CollectorRegistry()

SERVICE_COUNT = Gauge(
    "service_tracker_total_services",
    "Total number of monitored services",
    registry=registry,
)
ACTIVE_SERVICES = Gauge(
    "service_tracker_active_services",
    "Number of services currently up",
    registry=registry,
)
INACTIVE_SERVICES = Gauge(
    "service_tracker_inactive_services",
    "Number of services currently down",
    registry=registry,
)
SERVICE_UPTIME_RATIO = Gauge(
    "service_tracker_uptime_ratio",
    "Service uptime ratio (per service)",
    ["name"],
    registry=registry,
)
TOTAL_REQUESTS = Gauge(
    "service_tracker_total_requests",
    "Total number of health check requests across all services",
    registry=registry,
)


def _is_valid_url(url: str) -> bool:
    """Allow only absolute http/https URLs with a valid hostname."""
    if not isinstance(url, str):
        return False
    parsed = urlparse(url.strip())
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


@app.route("/health", methods=["GET"])
def health() -> tuple[Response, int]:
    return jsonify({"status": "ok"}), 200


@app.route("/service", methods=["POST"])
def add_service() -> tuple[Response, int]:
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be valid JSON"}), 400

    name = str(data.get("name", "")).strip()
    url = str(data.get("url", "")).strip()
    try:
        interval = int(data.get("interval", 60))
    except (TypeError, ValueError):
        return jsonify({"error": "'interval' must be an integer"}), 400

    if not name or not url:
        return jsonify({"error": "Missing 'name' or 'url'"}), 400

    if not _is_valid_url(url):
        return jsonify({"error": "Invalid URL; only http and https are allowed"}), 400

    if interval < 1 or interval > 86400:
        return jsonify({"error": "'interval' must be between 1 and 86400 seconds"}), 400

    with services_lock:
        if name in services:
            return jsonify({"error": "Service already exists"}), 400
        services[name] = {
            "url": url,
            "interval": interval,
            "last_check": 0.0,
            "is_up": False,
            "check_count": 0,
            "success_count": 0,
        }
        SERVICE_COUNT.set(len(services))

    logger.info("Added service %s (interval=%ss)", name, interval)
    return jsonify({"message": f"Service '{name}' added."}), 201


@app.route("/service/<name>", methods=["GET"])
def get_service_status(name: str) -> tuple[Response, int]:
    with services_lock:
        svc = services.get(name)
        if svc is None:
            return jsonify({"error": "Service not found"}), 404
        snapshot = dict(svc)

    return jsonify(
        {
            "name": name,
            "url": snapshot["url"],
            "is_up": snapshot["is_up"],
            "total_checks": snapshot["check_count"],
            "successful_checks": snapshot["success_count"],
            "uptime_ratio": (
                snapshot["success_count"] / snapshot["check_count"]
                if snapshot["check_count"] > 0
                else None
            ),
        }
    ), 200


@app.route("/metrics", methods=["GET"])
def metrics() -> tuple[bytes, int, dict[str, str]]:
    data = generate_latest(registry)
    return data, 200, {"Content-Type": CONTENT_TYPE_LATEST}


def run_check_cycle() -> None:
    """Execute one health-check cycle for all due services."""
    now = time.time()
    with services_lock:
        items = list(services.items())

    for name, svc in items:
        if now - svc["last_check"] < svc["interval"]:
            continue

        try:
            resp = requests.get(svc["url"], timeout=5, allow_redirects=False)
            is_up = 200 <= resp.status_code < 400
        except requests.RequestException as exc:
            logger.warning("Health check failed for %s: %s", name, exc)
            is_up = False

        with services_lock:
            current = services.get(name)
            if current is None:
                continue
            current["last_check"] = now
            current["is_up"] = is_up
            current["check_count"] += 1
            if is_up:
                current["success_count"] += 1
            ratio = current["success_count"] / current["check_count"]
            SERVICE_UPTIME_RATIO.labels(name=name).set(ratio)

    with services_lock:
        total = len(services)
        up_count = sum(1 for s in services.values() if s["is_up"])
        SERVICE_COUNT.set(total)
        ACTIVE_SERVICES.set(up_count)
        INACTIVE_SERVICES.set(total - up_count)
        TOTAL_REQUESTS.set(sum(s["check_count"] for s in services.values()))


def _monitor_loop() -> None:
    logger.info("Starting monitor background loop")
    while True:
        run_check_cycle()
        time.sleep(1)


def start_monitor() -> None:
    """Start the background monitor thread once (safe under Gunicorn)."""
    global _monitor_started
    with _monitor_start_lock:
        if not _monitor_started:
            thread = threading.Thread(target=_monitor_loop, daemon=True)
            thread.start()
            _monitor_started = True


if os.getenv("DISABLE_MONITOR_THREAD", "false").lower() != "true":
    start_monitor()


if __name__ == "__main__":
    debug_mode = os.getenv("FLASK_DEBUG", "false").lower() == "true"
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=debug_mode)
