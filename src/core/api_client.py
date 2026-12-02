"""HTTP-клиент для взаимодействия с API mib_server."""

import base64
import json
import time
from dataclasses import dataclass

import httpx

from src.core.config import LOGIN_ENDPOINT, ConnectionSettings


def _request_error_message(error: httpx.RequestError) -> str:
    """Превращает сетевую ошибку httpx в понятное сообщение с деталями."""
    text = str(error).lower()
    if "getaddrinfo" in text or "name resolution" in text or "dns" in text:
        reason = "Не найден адрес сервера: проверьте интернет и домен."
    elif "certificate" in text or "ssl" in text:
        reason = "Ошибка защищённого соединения: проверьте дату и время на устройстве."
    elif "tunnel" in text or "proxy" in text:
        reason = "Прокси не пустил запрос: проверьте настройки сети."
    else:
        reason = "Не удалось подключиться: проверьте адрес и сеть."
    detail = str(error).strip()
    if detail:
        reason += f" Детали: {detail[:120]}"
    return reason


@dataclass
class HealthCheckResult:
    """Результат проверки доступности сервера."""

    ok: bool
    status_code: int | None
    message: str


@dataclass
class LoginResult:
    """Результат входа: токен доступа и срок его жизни."""

    ok: bool
    access_token: str
    expires_in: int
    message: str


@dataclass
class TokenCheckResult:
    """Результат локальной проверки срока действия токена."""

    ok: bool
    message: str


def _token_expiry(token: str) -> int | None:
    """Достаёт exp из JWT без проверки подписи; None, если токен не JWT."""
    parts = token.split(".")
    if len(parts) != 3:
        return None
    try:
        encoded = parts[1] + "=" * (-len(parts[1]) % 4)
        payload = json.loads(base64.urlsafe_b64decode(encoded).decode("utf-8"))
        exp = payload.get("exp")
        return int(exp) if exp is not None else None
    except (ValueError, TypeError, UnicodeDecodeError):
        return None


class ApiClient:
    """HTTP-клиент для взаимодействия с сервером."""

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None):
        """Создаёт клиент с опциональным транспортом (используется в тестах)."""
        self._transport = transport

    def _create_client(self, timeout: float) -> httpx.AsyncClient:
        """Создаёт асинхронный HTTP-клиент с нужным таймаутом."""
        return httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=True,
            transport=self._transport,
        )

    async def login(self, settings: ConnectionSettings, username: str, password: str) -> LoginResult:
        """Выполняет вход и возвращает долгоживущий токен доступа."""
        normalized = settings.normalized()
        errors = normalized.validate()
        if errors:
            return LoginResult(False, "", 0, errors[0])

        username = username.strip()
        if not username:
            return LoginResult(False, "", 0, "Укажите логин.")
        if not password:
            return LoginResult(False, "", 0, "Укажите пароль.")

        url = f"{normalized.api_url}{LOGIN_ENDPOINT}"
        try:
            async with self._create_client(normalized.timeout) as client:
                response = await client.post(
                    url,
                    json={"username": username, "password": password},
                )
        except httpx.TimeoutException:
            return LoginResult(
                False, "", 0, f"Таймаут после {normalized.timeout:g} сек"
            )
        except httpx.InvalidURL:
            return LoginResult(False, "", 0, "Некорректный адрес сервера")
        except httpx.RequestError as error:
            return LoginResult(False, "", 0, _request_error_message(error))
        except Exception:
            return LoginResult(False, "", 0, "Неожиданная ошибка при входе")

        if response.status_code == 429:
            return LoginResult(False, "", 0, "Слишком много попыток входа, попробуйте позже.")
        if response.status_code in (400, 401, 403):
            return LoginResult(False, "", 0, "Неверный логин или пароль.")
        if response.status_code == 422:
            return LoginResult(False, "", 0, "Сервер не принял запрос на вход.")
        if not 200 <= response.status_code < 300:
            return LoginResult(
                False, "", 0, f"Сервер ответил ошибкой ({response.status_code})"
            )

        try:
            payload = response.json()
        except ValueError:
            return LoginResult(False, "", 0, "Сервер вернул некорректный ответ.")

        token = str(payload.get("access_token") or "").strip()
        if not token:
            return LoginResult(False, "", 0, "Сервер не вернул токен доступа.")

        try:
            expires_in = int(payload.get("expires_in") or 0)
        except (TypeError, ValueError):
            expires_in = 0

        if expires_in >= 86400 and expires_in % 86400 == 0:
            lifetime = f"действует {expires_in // 86400} дн."
        elif expires_in > 0:
            lifetime = f"действует {expires_in} сек"
        else:
            lifetime = "срок действия не сообщён сервером"

        return LoginResult(True, token, expires_in, f"Токен получен, {lifetime}.")

    async def check_token(self, settings: ConnectionSettings) -> TokenCheckResult:
        """Проверяет срок действия JWT локально, без запроса к другим модулям."""
        normalized = settings.normalized()
        if not normalized.api_token:
            return TokenCheckResult(False, "Токен не получен — выполните вход.")

        exp = _token_expiry(normalized.api_token)
        if exp is None:
            return TokenCheckResult(
                True,
                "Токен загружен; точную проверку выполнит сервер при первом запросе.",
            )

        remaining = exp - int(time.time())
        if remaining <= 0:
            return TokenCheckResult(False, "Токен истёк — выполните вход заново.")

        if remaining >= 86400 and remaining % 86400 == 0:
            lifetime = f"{remaining // 86400} дн."
        else:
            lifetime = f"{remaining} сек"
        return TokenCheckResult(True, f"Токен действителен ещё {lifetime}.")

    async def check_health(self, settings: ConnectionSettings) -> HealthCheckResult:
        """Проверяет доступность сервера по endpoint здоровья из настроек."""
        normalized = settings.normalized()
        errors = normalized.validate()
        if errors:
            return HealthCheckResult(ok=False, status_code=None, message=errors[0])

        url = normalized.health_check_url
        headers = {}
        if normalized.api_token:
            headers["Authorization"] = f"Bearer {normalized.api_token}"

        try:
            async with self._create_client(normalized.timeout) as client:
                response = await client.get(url, headers=headers)
        except httpx.TimeoutException:
            return HealthCheckResult(
                ok=False,
                status_code=None,
                message=f"Таймаут после {normalized.timeout:g} сек",
            )
        except httpx.InvalidURL:
            return HealthCheckResult(
                ok=False,
                status_code=None,
                message="Некорректный адрес сервера",
            )
        except httpx.RequestError as error:
            return HealthCheckResult(
                ok=False,
                status_code=None,
                message=_request_error_message(error),
            )
        except Exception:
            return HealthCheckResult(
                ok=False,
                status_code=None,
                message="Неожиданная ошибка при проверке соединения",
            )

        if response.status_code in (401, 403):
            return HealthCheckResult(
                ok=False,
                status_code=response.status_code,
                message="Токен недействителен или истёк — выполните вход заново.",
            )
        if response.status_code == 429:
            return HealthCheckResult(
                ok=False,
                status_code=response.status_code,
                message="Слишком много запросов, попробуйте позже.",
            )

        if 200 <= response.status_code < 300:
            return HealthCheckResult(
                ok=True,
                status_code=response.status_code,
                message=f"Соединение установлено ({response.status_code})",
            )

        return HealthCheckResult(
            ok=False,
            status_code=response.status_code,
            message=f"Сервер ответил ошибкой ({response.status_code})",
        )
