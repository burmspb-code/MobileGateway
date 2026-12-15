"""Тесты HTTP-клиента для API mib_server."""

import asyncio
import base64
import json
import time

import httpx

from src.core.api_client import ApiClient
from src.core.config import DEFAULT_HEALTH_ENDPOINT, LOGIN_ENDPOINT, ConnectionSettings


def _settings(token: str = "") -> ConnectionSettings:
    """Создаёт тестовые настройки подключения."""
    return ConnectionSettings(
        api_url="https://example.test",
        api_token=token,
        timeout=2.0,
    )


def test_login_success_parses_token():
    """Успешный вход возвращает токен и срок его действия."""
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        """Фиксирует запрос и возвращает токен."""
        captured["url"] = str(request.url)
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"access_token": "token-123", "token_type": "bearer", "expires_in": 2592000},
        )

    client = ApiClient(transport=httpx.MockTransport(handler))
    result = asyncio.run(client.login(_settings(), " user ", "secret"))

    assert result.ok
    assert result.access_token == "token-123"
    assert result.expires_in == 2592000
    assert "30 дн." in result.message
    assert "дн.." not in result.message
    assert captured["url"] == f"https://example.test{LOGIN_ENDPOINT}"
    assert captured["body"] == {"username": "user", "password": "secret"}


def test_login_rejects_bad_credentials():
    """Ошибка 401 превращается в понятное сообщение."""
    def handler(request: httpx.Request) -> httpx.Response:
        """Возвращает отказ сервера."""
        return httpx.Response(401, json={"detail": "Unauthorized"})

    client = ApiClient(transport=httpx.MockTransport(handler))
    result = asyncio.run(client.login(_settings(), "user", "wrong"))

    assert not result.ok
    assert result.access_token == ""
    assert "Неверный логин или пароль" in result.message


def test_login_requires_token_in_response():
    """Ответ без access_token считается ошибкой."""
    def handler(request: httpx.Request) -> httpx.Response:
        """Возвращает ответ без токена."""
        return httpx.Response(200, json={"token_type": "bearer"})

    client = ApiClient(transport=httpx.MockTransport(handler))
    result = asyncio.run(client.login(_settings(), "user", "secret"))

    assert not result.ok
    assert "не вернул токен" in result.message


def test_request_error_explains_dns_failure():
    """Ошибка DNS даёт понятное сообщение с деталями."""
    def handler(request: httpx.Request) -> httpx.Response:
        """Имитирует отказ DNS."""
        raise httpx.ConnectError("[Errno 11001] getaddrinfo failed")

    client = ApiClient(transport=httpx.MockTransport(handler))
    result = asyncio.run(client.login(_settings(), "user", "secret"))

    assert not result.ok
    assert "Не найден адрес сервера" in result.message
    assert "getaddrinfo failed" in result.message


def _jwt(exp: int) -> str:
    """Собирает тестовый JWT с заданным сроком действия."""
    header = base64.urlsafe_b64encode(
        json.dumps({"alg": "HS256", "typ": "JWT"}).encode()
    ).decode().rstrip("=")
    payload = base64.urlsafe_b64encode(json.dumps({"exp": exp}).encode()).decode().rstrip("=")
    return f"{header}.{payload}.signature"


def test_token_check_accepts_valid_token():
    """Действующий JWT считается валидным локально."""
    token = _jwt(int(time.time()) + 3600)
    result = asyncio.run(ApiClient().check_token(_settings(token)))

    assert result.ok
    assert "действителен" in result.message


def test_token_check_formats_remaining_in_hours(monkeypatch):
    """Оставшееся время токена показывается в часах, а не в секундах."""
    monkeypatch.setattr(time, "time", lambda: 1_000_000)
    token = _jwt(1_000_000 + 7_200)
    result = asyncio.run(ApiClient().check_token(_settings(token)))

    assert result.ok
    assert "2 ч" in result.message
    assert "сек" not in result.message


def test_token_check_reports_expired_token():
    """Просроченный JWT вызывает предупреждение без запроса к серверу."""
    token = _jwt(int(time.time()) - 10)
    result = asyncio.run(ApiClient().check_token(_settings(token)))

    assert not result.ok
    assert "истёк" in result.message


def test_token_check_handles_non_jwt():
    """Ручной токен без exp не объявляется истёкшим."""
    result = asyncio.run(ApiClient().check_token(_settings("opaque-token")))

    assert result.ok
    assert "сервер" in result.message


def test_health_check_sends_bearer_token():
    """Проверка здоровья передаёт сохранённый токен в заголовке."""
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        """Фиксирует заголовки запроса."""
        captured["url"] = str(request.url)
        captured["authorization"] = request.headers.get("Authorization")
        return httpx.Response(200, json={"status": "ok"})

    client = ApiClient(transport=httpx.MockTransport(handler))
    result = asyncio.run(client.check_health(_settings("saved-token")))

    assert result.ok
    assert captured["url"] == f"https://example.test{DEFAULT_HEALTH_ENDPOINT}"
    assert captured["authorization"] == "Bearer saved-token"


def test_health_url_uses_documented_endpoint():
    """URL проверки здоровья строится на фиксированном endpoint из документации."""
    settings = ConnectionSettings(api_url="https://example.test/")

    assert settings.health_check_url == f"https://example.test{DEFAULT_HEALTH_ENDPOINT}"


def test_full_login_url_is_normalized_to_base():
    """Случайно вставленный полный адрес входа урезается до базы сервера."""
    settings = ConnectionSettings(
        api_url="https://entry.mibdev.crazedns.ru/api/mib/auth/login"
    ).normalized()

    assert settings.api_url == "https://entry.mibdev.crazedns.ru"
    assert settings.health_check_url == f"https://entry.mibdev.crazedns.ru{DEFAULT_HEALTH_ENDPOINT}"


def test_path_prefix_before_api_is_preserved():
    """Префикс пути до /api/mib сохраняется при нормализации."""
    settings = ConnectionSettings(
        api_url="https://example.test/prefix/api/mib/auth/login"
    ).normalized()

    assert settings.api_url == "https://example.test/prefix"


def test_api_suffix_is_normalized_to_base():
    """Базовый адрес с хвостом /api урезается до корня сервера."""
    settings = ConnectionSettings(
        api_url="https://entry.mibdev.crazedns.ru/api"
    ).normalized()

    assert settings.api_url == "https://entry.mibdev.crazedns.ru"
    assert settings.health_check_url == (
        f"https://entry.mibdev.crazedns.ru{DEFAULT_HEALTH_ENDPOINT}"
    )


def test_api_word_inside_path_is_preserved():
    """Слово api внутри имени каталога не принимается за путь API."""
    settings = ConnectionSettings(api_url="https://example.test/apiary").normalized()

    assert settings.api_url == "https://example.test/apiary"
