"""Тесты для модуля health."""

import asyncio
from unittest.mock import AsyncMock

import httpx

from src.core.api_client import ApiClient, HealthCheck
from src.core.config import ConnectionSettings


def _settings(token: str = "") -> ConnectionSettings:
    """Создаёт тестовые настройки подключения."""
    return ConnectionSettings(
        api_url="https://example.test",
        api_token=token,
        timeout=2.0,
    )


def test_get_health_checks_success():
    """Успешное получение списка проверок."""
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=["entry", "nginx", "systemd"]
        )

    client = ApiClient(transport=httpx.MockTransport(handler))
    result = asyncio.run(client.get_health_checks(_settings("token")))

    assert result == ["entry", "nginx", "systemd"]


def test_run_health_check_success():
    """Успешное выполнение проверки."""
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "name": "entry",
                "ok": True,
                "status": "ok",
                "detail": "HTTP 200",
                "duration_ms": 12.3
            }
        )

    client = ApiClient(transport=httpx.MockTransport(handler))
    result = asyncio.run(client.run_health_check(_settings("token"), "entry"))

    assert isinstance(result, HealthCheck)
    assert result.name == "entry"
    assert result.ok is True
    assert result.status == "ok"
    assert result.duration_ms == 12.3


def test_run_health_check_degraded():
    """Проверка с degraded статусом."""
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "name": "nginx",
                "ok": False,
                "status": "degraded",
                "detail": "Response time slow",
                "duration_ms": 5000.0
            }
        )

    client = ApiClient(transport=httpx.MockTransport(handler))
    result = asyncio.run(client.run_health_check(_settings("token"), "nginx"))

    assert isinstance(result, HealthCheck)
    assert result.name == "nginx"
    assert result.ok is False
    assert result.status == "degraded"


def test_run_health_check_failure():
    """Проверка с ошибкой (ожидаемый 503)."""
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            503,
            json={
                "name": "systemd",
                "ok": False,
                "status": "degraded",
                "detail": "Unit not active",
                "duration_ms": 100.0
            }
        )

    client = ApiClient(transport=httpx.MockTransport(handler))
    result = asyncio.run(client.run_health_check(_settings("token"), "systemd"))

    assert isinstance(result, HealthCheck)
    assert result.name == "systemd"
    assert result.ok is False
    assert result.status == "degraded"


def test_get_security_report_success():
    """Успешное получение отчёта безопасности."""
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "status": "ok",
                "findings": [],
                "checks": {
                    "ports": "ok",
                    "firewall": "ok",
                    "sshd": "ok",
                    "journald": "ok"
                }
            }
        )

    client = ApiClient(transport=httpx.MockTransport(handler))
    result = asyncio.run(client.get_security_report(_settings("token")))

    assert result["status"] == "ok"
    assert result["findings"] == []
    assert "ports" in result["checks"]


def test_get_security_report_critical():
    """Отчёт безопасности с критическими проблемами."""
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            503,
            json={
                "status": "critical",
                "findings": [
                    {"type": "port", "severity": "high", "message": "Port 22 open"}
                ],
                "checks": {
                    "ports": "critical",
                    "firewall": "ok",
                    "sshd": "ok",
                    "journald": "ok"
                }
            }
        )

    client = ApiClient(transport=httpx.MockTransport(handler))
    result = asyncio.run(client.get_security_report(_settings("token")))

    assert result["status"] == "critical"
    assert len(result["findings"]) == 1
    assert result["findings"][0]["type"] == "port"


def test_error_handling_unauthorized():
    """401 ошибка при неверном токене."""
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"detail": "Unauthorized"})

    client = ApiClient(transport=httpx.MockTransport(handler))
    
    try:
        asyncio.run(client.get_health_checks(_settings("invalid")))
        assert False, "Expected ValueError"
    except ValueError as e:
        assert "Токен недействителен" in str(e)


def test_error_handling_network():
    """Обработка сетевых ошибок."""
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection failed")

    client = ApiClient(transport=httpx.MockTransport(handler))
    
    try:
        asyncio.run(client.get_health_checks(_settings("token")))
        assert False, "Expected ValueError"
    except ValueError as e:
        assert "Не удалось подключиться" in str(e)