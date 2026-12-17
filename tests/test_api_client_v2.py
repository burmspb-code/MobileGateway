"""Тесты для API-клиента версии 2.0 с поддержкой модулей."""

import asyncio

import httpx

from src.core.api_client import ApiClient, ModuleStatus
from src.core.config import ConnectionSettings


def _settings(token: str = "") -> ConnectionSettings:
    """Создаёт тестовые настройки подключения."""
    return ConnectionSettings(
        api_url="https://example.test",
        api_token=token,
        timeout=2.0,
    )


def test_get_core_status_success():
    """Успешное получение статуса сервиса."""
    def handler(request: httpx.Request) -> httpx.Response:
        """Возвращает успешный ответ со статусом."""
        return httpx.Response(
            200,
            json={
                "status": "ok",
                "version": "2.0.0",
                "modules": {"total": 2, "present": 2, "enabled": 1}
            }
        )

    client = ApiClient(transport=httpx.MockTransport(handler))
    result = asyncio.run(client.get_core_status(_settings("token")))

    assert result["status"] == "ok"
    assert result["version"] == "2.0.0"
    assert result["modules"]["total"] == 2


def test_get_core_status_unauthorized():
    """401 ошибка при неверном токене."""
    def handler(request: httpx.Request) -> httpx.Response:
        """Возвращает ответ об ошибке авторизации."""
        return httpx.Response(401, json={"detail": "Unauthorized"})

    client = ApiClient(transport=httpx.MockTransport(handler))
    
    try:
        asyncio.run(client.get_core_status(_settings("invalid")))
        assert False, "Expected ValueError"
    except ValueError as e:
        assert "Токен недействителен" in str(e)


def test_get_modules_info_success():
    """Успешное получение информации о модулях."""
    def handler(request: httpx.Request) -> httpx.Response:
        """Возвращает каталог модулей и возможности."""
        return httpx.Response(
            200,
            json={
                "total": 2,
                "present": 2,
                "enabled": 1,
                "modules": [
                    {
                        "name": "health",
                        "title": "Здоровье системы",
                        "description": "Проверки состояния сервера",
                        "client_description": "Проверки и отчёт о безопасности",
                        "prefix": "/api/mib/health",
                        "version": "1.0.0",
                        "enabled": True,
                        "present": True,
                        "endpoints": 3,
                        "panels": 1,
                        "instructions": "# Health\n\nДокументация разработчика"
                    },
                    {
                        "name": "camera",
                        "title": "Камера",
                        "description": "Работа с камерой",
                        "client_description": "Видео, снимки, клипы и охрана",
                        "prefix": "/api/mib/camera",
                        "version": "1.0.0",
                        "enabled": False,
                        "present": True,
                        "endpoints": 5,
                        "panels": 2,
                        "instructions": "# Camera\n\nДокументация разработчика"
                    }
                ]
            }
        )

    client = ApiClient(transport=httpx.MockTransport(handler))
    result = asyncio.run(client.get_modules_info(_settings("token")))

    assert isinstance(result, ModuleStatus)
    assert result.total == 2
    assert result.present == 2
    assert result.enabled == 1
    
    # Проверка информации о модулях
    health_module = next(m for m in result.modules if m.name == "health")
    assert health_module.title == "Здоровье системы"
    assert health_module.enabled is True
    assert health_module.endpoints_count == 3
    assert health_module.panels_count == 1
    assert health_module.client_description == "Проверки и отчёт о безопасности"
    assert "# Health" in health_module.instructions

    camera_module = next(m for m in result.modules if m.name == "camera")
    assert camera_module.title == "Камера"
    assert camera_module.enabled is False
    assert camera_module.client_description == "Видео, снимки, клипы и охрана"

    # Каталог модулей не содержит панелей — они приходят из /capabilities.
    assert result.capabilities == []


def test_get_capabilities_success():
    """Панели читаются из /core/capabilities с полями group и order."""
    def handler(request: httpx.Request) -> httpx.Response:
        """Возвращает включённые модули с их панелями."""
        assert request.url.path == "/api/mib/core/capabilities"
        return httpx.Response(
            200,
            json=[
                {
                    "name": "health",
                    "prefix": "/api/mib/health",
                    "version": "1.0.0",
                    "title": "Здоровье",
                    "description": "Проверки",
                    "client_description": "Проверки и отчёт",
                    "instructions": "# Health",
                    "panels": [
                        {
                            "key": "health_status",
                            "path": "/api/mib/health/checks",
                            "method": "GET",
                            "title": "Проверить здоровье",
                            "description": "Проверить доступность сервиса",
                            "group": "health",
                            "order": 2,
                        }
                    ],
                },
                {
                    "name": "camera",
                    "panels": [
                        {
                            "key": "camera_status",
                            "path": "/api/mib/camera/status",
                            "method": "GET",
                            "title": "Статус камеры",
                            "description": "Получить статус камеры",
                            "group": None,
                            "order": 1,
                        }
                    ],
                },
            ],
        )

    client = ApiClient(transport=httpx.MockTransport(handler))
    result = asyncio.run(client.get_capabilities(_settings("token")))

    assert len(result) == 2
    health_cap = next(c for c in result if c.key == "health_status")
    assert health_cap.title == "Проверить здоровье"
    assert health_cap.panel_group == "health"
    assert health_cap.sort_order == 2
    assert health_cap.is_panel is True

    camera_cap = next(c for c in result if c.key == "camera_status")
    assert camera_cap.panel_group is None
    assert camera_cap.sort_order == 1


def test_enable_module_success():
    """Успешное включение модуля."""
    def handler(request: httpx.Request) -> httpx.Response:
        """Подтверждает включение модуля."""
        return httpx.Response(200, json={"applies_after_restart": True})

    client = ApiClient(transport=httpx.MockTransport(handler))
    result = asyncio.run(client.enable_module(_settings("token"), "camera"))

    assert result["applies_after_restart"] is True


def test_disable_module_success():
    """Успешное отключение модуля."""
    def handler(request: httpx.Request) -> httpx.Response:
        """Подтверждает отключение модуля."""
        return httpx.Response(200, json={"applies_after_restart": True})

    client = ApiClient(transport=httpx.MockTransport(handler))
    result = asyncio.run(client.disable_module(_settings("token"), "health"))

    assert result["applies_after_restart"] is True


def test_get_media_token_success():
    """Успешное получение медиа-токена."""
    def handler(request: httpx.Request) -> httpx.Response:
        """Возвращает медиа-токен."""
        return httpx.Response(
            200,
            json={
                "token": "media-token-123",
                "expires_in": 300,
                "url": "/api/mib/camera/events/123/snapshot.jpg?token=media-token-123"
            }
        )

    client = ApiClient(transport=httpx.MockTransport(handler))
    result = asyncio.run(client.get_media_token(
        _settings("api-token"),
        "https://example.test/api/mib/camera/events/123/snapshot.jpg"
    ))

    assert result["token"] == "media-token-123"
    assert result["expires_in"] == 300


def test_get_media_token_keeps_single_prefix():
    """Базовый префикс пути не дублируется при запросе медиа-токена."""
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        """Фиксирует адрес запроса."""
        captured["url"] = str(request.url)
        return httpx.Response(200, json={"token": "media-token-123"})

    client = ApiClient(transport=httpx.MockTransport(handler))
    settings = ConnectionSettings(api_url="https://example.test/prefix", api_token="api-token")
    asyncio.run(client.get_media_token(
        settings,
        "https://example.test/prefix/api/mib/camera/events/1/snapshot.jpg",
    ))

    assert captured["url"] == (
        "https://example.test/prefix/api/mib/camera/events/1/snapshot.jpg"
    )


def test_error_handling_network():
    """Обработка сетевых ошибок."""
    def handler(request: httpx.Request) -> httpx.Response:
        """Имитирует сетевой сбой."""
        raise httpx.ConnectError("Connection failed")

    client = ApiClient(transport=httpx.MockTransport(handler))
    
    try:
        asyncio.run(client.get_core_status(_settings("token")))
        assert False, "Expected ValueError"
    except ValueError as e:
        assert "Не удалось подключиться" in str(e)