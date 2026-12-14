"""HTTP-клиент для взаимодействия с API mib_server."""

import base64
import json
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

from src.core import app_log
from src.core.config import (
    CAMERA_LIVE_INFO_ENDPOINT,
    CAMERA_LIVE_TOKEN_ENDPOINT,
    CORE_CAPABILITIES_ENDPOINT,
    CORE_MODULES_ENDPOINT,
    CORE_ROUTES_ENDPOINT,
    CORE_STATUS_ENDPOINT,
    LOGIN_ENDPOINT,
    MODULE_DISABLE_ENDPOINT,
    MODULE_ENABLE_ENDPOINT,
    ConnectionSettings,
)


def _safe_url(url: httpx.URL | str) -> str:
    """Убирает query-часть URL, где могут быть media/hls-токены."""
    parsed = urlsplit(str(url))
    if not parsed.scheme:
        return parsed.path
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path}"


class _DebugAsyncClient(httpx.AsyncClient):
    """Асинхронный клиент, пишущий все запросы в отладочный лог."""

    async def request(self, method: str, url: httpx.URL | str, *args, **kwargs):
        """Логирует метод, путь, статус и время каждого запроса."""
        started = time.monotonic()
        try:
            response = await super().request(method, url, *args, **kwargs)
        except Exception as error:
            app_log.LOGGER.debug(
                "api_error",
                method=method,
                url=_safe_url(url),
                error=type(error).__name__,
            )
            raise
        app_log.LOGGER.debug(
            "api_response",
            method=method,
            url=_safe_url(url),
            status=response.status_code,
            ms=int((time.monotonic() - started) * 1000),
        )
        return response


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


def _first_int(data: dict, *keys: str) -> int:
    """Возвращает первое целочисленное значение из списка ключей ответа."""
    for key in keys:
        value = data.get(key)
        if isinstance(value, (int, float)):
            return int(value)
    return 0


def _format_health_check_result(check_name: str, result: HealthCheck | dict) -> str:
    """Форматирует результат проверки здоровья в читаемое сообщение."""
    if isinstance(result, dict):
        status = result.get("status", "unknown")
        detail = result.get("detail", "Неизвестная ошибка")
    else:
        status = result.status
        detail = result.detail or "Неизвестная ошибка"

    if status == "ok":
        return f"Проверка '{check_name}' прошла успешно"
    if status == "degraded":
        return f"Проверка '{check_name}' работает с degraded состоянием"
    return f"Проверка '{check_name}' провалилась: {detail}"


class LiveStreamUnavailableError(ValueError):
    """Ошибка: поток камеры временно недоступен (503)."""


class LiveTokenExpiredError(ValueError):
    """Ошибка: HLS-токен недействителен или истёк (401)."""


@dataclass
class HealthCheck:
    """Результат выполнения проверки здоровья сервера."""

    name: str
    ok: bool
    status: str
    detail: str
    duration_ms: float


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


@dataclass
class ModuleInfo:
    """Информация о модуле из API-server 2.0."""

    name: str
    title: str
    description: str
    prefix: str
    version: str
    enabled: bool
    present: bool
    endpoints_count: int
    panels_count: int
    instructions: str = ""
    client_description: str = ""


@dataclass
class Capability:
    """Возможность модуля для построения динамического UI."""

    key: str
    path: str
    method: str
    title: str
    description: str
    panel_group: str | None
    sort_order: int
    is_panel: bool


@dataclass
class ModuleStatus:
    """Состояние модулей и их возможностей."""

    total: int
    present: int
    enabled: int
    modules: list[ModuleInfo]
    capabilities: list[Capability]


def _format_token_remaining(seconds: int) -> str:
    """Форматирует оставшееся время токена в часах и минутах."""
    if seconds >= 3600:
        hours, remainder = divmod(seconds, 3600)
        minutes = remainder // 60
        return f"{hours} ч {minutes} мин" if minutes else f"{hours} ч"
    if seconds >= 60:
        return f"{seconds // 60} мин"
    return f"{seconds} сек"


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
        """Создаёт HTTP-клиент с отладочным логированием запросов."""
        client_class = _DebugAsyncClient if app_log.DEBUG_LOGGING else httpx.AsyncClient
        return client_class(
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

        return TokenCheckResult(
            True,
            f"Токен действителен ещё {_format_token_remaining(remaining)}.",
        )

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

    async def get_core_status(self, settings: ConnectionSettings) -> dict:
        """Получает состояние сервиса и счётчики модулей."""
        normalized = settings.normalized()
        errors = normalized.validate()
        if errors:
            raise ValueError(errors[0])

        url = f"{normalized.api_url}{CORE_STATUS_ENDPOINT}"
        headers = {}
        if normalized.api_token:
            headers["Authorization"] = f"Bearer {normalized.api_token}"

        try:
            async with self._create_client(normalized.timeout) as client:
                response = await client.get(url, headers=headers)
        except httpx.RequestError as error:
            raise ValueError(_request_error_message(error))
        except Exception:
            raise ValueError("Неожиданная ошибка при проверке статуса")

        if response.status_code == 401:
            raise ValueError("Токен недействителен или истёк — выполните вход заново.")
        if response.status_code == 429:
            raise ValueError("Слишком много запросов, попробуйте позже.")
        if not 200 <= response.status_code < 300:
            raise ValueError(f"Сервер ответил ошибкой ({response.status_code})")

        try:
            return response.json()
        except ValueError:
            raise ValueError("Сервер вернул некорректный ответ.")

    async def get_modules_info(self, settings: ConnectionSettings) -> ModuleStatus:
        """Получает информацию о всех модулях и их возможностях."""
        normalized = settings.normalized()
        errors = normalized.validate()
        if errors:
            raise ValueError(errors[0])

        url = f"{normalized.api_url}{CORE_MODULES_ENDPOINT}"
        headers = {}
        if normalized.api_token:
            headers["Authorization"] = f"Bearer {normalized.api_token}"

        try:
            async with self._create_client(normalized.timeout) as client:
                response = await client.get(url, headers=headers)
        except httpx.RequestError as error:
            raise ValueError(_request_error_message(error))
        except Exception:
            raise ValueError("Неожиданная ошибка при получении информации о модулях")

        if response.status_code == 401:
            raise ValueError("Токен недействителен или истёк — выполните вход заново.")
        if response.status_code == 429:
            raise ValueError("Слишком много запросов, попробуйте позже.")
        if not 200 <= response.status_code < 300:
            raise ValueError(f"Сервер ответил ошибкой ({response.status_code})")

        try:
            data = response.json()
        except ValueError:
            raise ValueError("Сервер вернул некорректный ответ.")

        modules = []
        for module_data in data.get("modules", []):
            modules.append(ModuleInfo(
                name=module_data.get("name", ""),
                title=module_data.get("title", ""),
                description=module_data.get("description", ""),
                prefix=module_data.get("prefix", ""),
                version=module_data.get("version", ""),
                enabled=module_data.get("enabled", False),
                present=module_data.get("present", False),
                endpoints_count=_first_int(
                    module_data, "endpoints", "endpoints_count"
                ),
                panels_count=_first_int(module_data, "panels", "panels_count"),
                instructions=module_data.get("instructions", ""),
                client_description=module_data.get("client_description", ""),
            ))

        return ModuleStatus(
            total=data.get("total", 0),
            present=data.get("present", 0),
            enabled=data.get("enabled", 0),
            modules=modules,
            capabilities=[],
        )

    async def get_capabilities(self, settings: ConnectionSettings) -> list[Capability]:
        """Получает панели включённых модулей из /core/capabilities."""
        normalized = settings.normalized()
        errors = normalized.validate()
        if errors:
            raise ValueError(errors[0])

        url = f"{normalized.api_url}{CORE_CAPABILITIES_ENDPOINT}"
        headers = {}
        if normalized.api_token:
            headers["Authorization"] = f"Bearer {normalized.api_token}"

        try:
            async with self._create_client(normalized.timeout) as client:
                response = await client.get(url, headers=headers)
        except httpx.RequestError as error:
            raise ValueError(_request_error_message(error))
        except Exception:
            raise ValueError("Неожиданная ошибка при получении возможностей модулей")

        if response.status_code == 401:
            raise ValueError("Токен недействителен или истёк — выполните вход заново.")
        if response.status_code == 429:
            raise ValueError("Слишком много запросов, попробуйте позже.")
        if not 200 <= response.status_code < 300:
            raise ValueError(f"Сервер ответил ошибкой ({response.status_code})")

        try:
            data = response.json()
        except ValueError:
            raise ValueError("Сервер вернул некорректный ответ.")

        capabilities = []
        for module_data in data:
            for panel in module_data.get("panels", []):
                capabilities.append(Capability(
                    key=panel.get("key", ""),
                    path=panel.get("path", ""),
                    method=panel.get("method", "GET"),
                    title=panel.get("title", ""),
                    description=panel.get("description", ""),
                    panel_group=panel.get("group") or panel.get("panel_group"),
                    sort_order=_first_int(panel, "order", "sort_order"),
                    is_panel=True,
                ))
        return capabilities

    async def get_routes(self, settings: ConnectionSettings) -> dict:
        """Получает дерево маршрутов подключённых модулей."""
        normalized = settings.normalized()
        errors = normalized.validate()
        if errors:
            raise ValueError(errors[0])

        url = f"{normalized.api_url}{CORE_ROUTES_ENDPOINT}"
        headers = {}
        if normalized.api_token:
            headers["Authorization"] = f"Bearer {normalized.api_token}"

        try:
            async with self._create_client(normalized.timeout) as client:
                response = await client.get(url, headers=headers)
        except httpx.RequestError as error:
            raise ValueError(_request_error_message(error))
        except Exception:
            raise ValueError("Неожиданная ошибка при получении маршрутов")

        if response.status_code == 401:
            raise ValueError("Токен недействителен или истёк — выполните вход заново.")
        if response.status_code == 429:
            raise ValueError("Слишком много запросов, попробуйте позже.")
        if not 200 <= response.status_code < 300:
            raise ValueError(f"Сервер ответил ошибкой ({response.status_code})")

        try:
            return response.json()
        except ValueError:
            raise ValueError("Сервер вернул некорректный ответ.")

    async def enable_module(self, settings: ConnectionSettings, module_name: str) -> dict:
        """Включает модуль (применится после рестарта)."""
        normalized = settings.normalized()
        errors = normalized.validate()
        if errors:
            raise ValueError(errors[0])

        url = f"{normalized.api_url}{MODULE_ENABLE_ENDPOINT.format(name=module_name)}"
        headers = {}
        if normalized.api_token:
            headers["Authorization"] = f"Bearer {normalized.api_token}"

        try:
            async with self._create_client(normalized.timeout) as client:
                response = await client.post(url, headers=headers)
        except httpx.RequestError as error:
            raise ValueError(_request_error_message(error))
        except Exception:
            raise ValueError("Неожиданная ошибка при включении модуля")

        if response.status_code == 401:
            raise ValueError("Токен недействителен или истёк — выполните вход заново.")
        if response.status_code == 429:
            raise ValueError("Слишком много запросов, попробуйте позже.")
        if not 200 <= response.status_code < 300:
            raise ValueError(f"Сервер ответил ошибкой ({response.status_code})")

        try:
            return response.json()
        except ValueError:
            raise ValueError("Сервер вернул некорректный ответ.")

    async def disable_module(self, settings: ConnectionSettings, module_name: str) -> dict:
        """Отключает модуль (применится после рестарта)."""
        normalized = settings.normalized()
        errors = normalized.validate()
        if errors:
            raise ValueError(errors[0])

        url = f"{normalized.api_url}{MODULE_DISABLE_ENDPOINT.format(name=module_name)}"
        headers = {}
        if normalized.api_token:
            headers["Authorization"] = f"Bearer {normalized.api_token}"

        try:
            async with self._create_client(normalized.timeout) as client:
                response = await client.post(url, headers=headers)
        except httpx.RequestError as error:
            raise ValueError(_request_error_message(error))
        except Exception:
            raise ValueError("Неожиданная ошибка при отключении модуля")

        if response.status_code == 401:
            raise ValueError("Токен недействителен или истёк — выполните вход заново.")
        if response.status_code == 429:
            raise ValueError("Слишком много запросов, попробуйте позже.")
        if not 200 <= response.status_code < 300:
            raise ValueError(f"Сервер ответил ошибкой ({response.status_code})")

        try:
            return response.json()
        except ValueError:
            raise ValueError("Сервер вернул некорректный ответ.")

    async def get_media_token(self, settings: ConnectionSettings, url: str) -> dict:
        """Получает короткоживущий токен для доступа к медиа."""
        normalized = settings.normalized()
        errors = normalized.validate()
        if errors:
            raise ValueError(errors[0])

        # Извлекаем путь из URL для запроса токена, убирая дубли базового пути
        parsed = urlsplit(url)
        path = parsed.path
        base_path = urlsplit(normalized.api_url).path.rstrip("/")
        if base_path and path.startswith(f"{base_path}/"):
            path = path[len(base_path):]
        token_url = f"{normalized.api_url}{path}"
        
        headers = {}
        if normalized.api_token:
            headers["Authorization"] = f"Bearer {normalized.api_token}"

        try:
            async with self._create_client(normalized.timeout) as client:
                response = await client.get(token_url, headers=headers)
        except httpx.RequestError as error:
            raise ValueError(_request_error_message(error))
        except Exception:
            raise ValueError("Неожиданная ошибка при получении медиа-токена")

        if response.status_code == 401:
            raise ValueError("Токен недействителен или истёк — выполните вход заново.")
        if response.status_code == 429:
            raise ValueError("Слишком много запросов, попробуйте позже.")
        if not 200 <= response.status_code < 300:
            raise ValueError(f"Сервер ответил ошибкой ({response.status_code})")

        try:
            return response.json()
        except ValueError:
            raise ValueError("Сервер вернул некорректный ответ.")

    async def get_health_checks(self, settings: ConnectionSettings) -> list:
        """Получает список настроенных проверок сервера."""
        normalized = settings.normalized()
        errors = normalized.validate()
        if errors:
            raise ValueError(errors[0])

        url = f"{normalized.api_url}/api/mib/health/checks"
        headers = {}
        if normalized.api_token:
            headers["Authorization"] = f"Bearer {normalized.api_token}"

        try:
            async with self._create_client(normalized.timeout) as client:
                response = await client.get(url, headers=headers)
        except httpx.RequestError as error:
            raise ValueError(_request_error_message(error))
        except Exception:
            raise ValueError("Неожиданная ошибка при получении списка проверок")

        if response.status_code == 401:
            raise ValueError("Токен недействителен или истёк — выполните вход заново.")
        if response.status_code == 429:
            raise ValueError("Слишком много запросов, попробуйте позже.")
        if not 200 <= response.status_code < 300:
            raise ValueError(f"Сервер ответил ошибкой ({response.status_code})")

        try:
            return response.json()
        except ValueError:
            raise ValueError("Сервер вернул некорректный ответ.")

    async def run_health_check(self, settings: ConnectionSettings, check_name: str) -> HealthCheck:
        """Выполняет одну проверку сервера."""
        normalized = settings.normalized()
        errors = normalized.validate()
        if errors:
            raise ValueError(errors[0])

        url = f"{normalized.api_url}/api/mib/health/checks/{check_name}"
        headers = {}
        if normalized.api_token:
            headers["Authorization"] = f"Bearer {normalized.api_token}"

        try:
            async with self._create_client(normalized.timeout) as client:
                response = await client.get(url, headers=headers)
        except httpx.RequestError as error:
            raise ValueError(_request_error_message(error))
        except Exception:
            raise ValueError("Неожиданная ошибка при выполнении проверки")

        if response.status_code == 401:
            raise ValueError("Токен недействителен или истёк — выполните вход заново.")
        if response.status_code == 429:
            raise ValueError("Слишком много запросов, попробуйте позже.")
        if response.status_code == 503:
            # Ожидаемая ошибка при провале проверки
            try:
                data = response.json()
                return HealthCheck(
                    name=check_name,
                    ok=data.get("ok", False),
                    status=data.get("status", "unknown"),
                    detail=data.get("detail", ""),
                    duration_ms=data.get("duration_ms", 0.0)
                )
            except ValueError:
                raise ValueError("Проверка провалилась, но сервер вернул некорректный ответ.")
        if not 200 <= response.status_code < 300:
            raise ValueError(f"Сервер ответил ошибкой ({response.status_code})")

        try:
            data = response.json()
            return HealthCheck(
                name=check_name,
                ok=data.get("ok", False),
                status=data.get("status", "unknown"),
                detail=data.get("detail", ""),
                duration_ms=data.get("duration_ms", 0.0)
            )
        except ValueError:
            raise ValueError("Сервер вернул некорректный ответ.")

    async def get_security_report(self, settings: ConnectionSettings) -> dict:
        """Получает отчёт о безопасности сервера."""
        normalized = settings.normalized()
        errors = normalized.validate()
        if errors:
            raise ValueError(errors[0])

        url = f"{normalized.api_url}/api/mib/health/security"
        headers = {}
        if normalized.api_token:
            headers["Authorization"] = f"Bearer {normalized.api_token}"

        try:
            async with self._create_client(normalized.timeout) as client:
                response = await client.get(url, headers=headers)
        except httpx.RequestError as error:
            raise ValueError(_request_error_message(error))
        except Exception:
            raise ValueError("Неожиданная ошибка при получении отчёта безопасности")

        if response.status_code == 401:
            raise ValueError("Токен недействителен или истёк — выполните вход заново.")
        if response.status_code == 429:
            raise ValueError("Слишком много запросов, попробуйте позже.")
        if response.status_code == 503:
            # Ожидаемая ошибка при критических проблемах безопасности
            try:
                return response.json()
            except ValueError:
                raise ValueError("Отчёт безопасности содержит критические проблемы, но сервер вернул некорректный ответ.")
        if not 200 <= response.status_code < 300:
            raise ValueError(f"Сервер ответил ошибкой ({response.status_code})")

        try:
            return response.json()
        except ValueError:
            raise ValueError("Сервер вернул некорректный ответ.")

    # Методы для модуля camera
    async def get_camera_live_token(self, settings: ConnectionSettings) -> dict:
        """Получает короткоживущий HLS-токен и адрес live-потока."""
        return await self.get_media_token(settings, CAMERA_LIVE_TOKEN_ENDPOINT)

    async def get_camera_live_info(
        self,
        settings: ConnectionSettings,
        token: str,
        quality: str = "main",
    ) -> dict:
        """Бронирует поток и возвращает параметры с готовым URL плейлиста."""
        if quality not in ("main", "sub"):
            raise ValueError("Неизвестное качество live-потока.")
        if not token:
            raise ValueError("HLS-токен не получен.")

        normalized = settings.normalized()
        errors = normalized.validate()
        if errors:
            raise ValueError(errors[0])

        url = f"{normalized.api_url}{CAMERA_LIVE_INFO_ENDPOINT}"
        try:
            async with self._create_client(normalized.timeout) as client:
                response = await client.get(
                    url, params={"token": token, "quality": quality}
                )
        except httpx.RequestError as error:
            raise ValueError(_request_error_message(error))
        except Exception:
            raise ValueError("Неожиданная ошибка при получении параметров потока")

        if response.status_code == 401:
            raise LiveTokenExpiredError("Токен потока недействителен или истёк.")
        if response.status_code == 503:
            raise LiveStreamUnavailableError(
                "Поток камеры недоступен — попробуйте позже."
            )
        if response.status_code == 429:
            raise ValueError("Слишком много запросов, попробуйте позже.")
        if not 200 <= response.status_code < 300:
            raise ValueError(f"Сервер ответил ошибкой ({response.status_code})")

        try:
            data = response.json()
        except ValueError:
            raise ValueError("Сервер вернул некорректный ответ.")
        return data

    async def get_camera_live_playlist(
        self, settings: ConnectionSettings, quality: str, token: str
    ) -> str:
        """Получает мастер-плейлист live-потока с параметрами кодирования."""
        if quality not in ("main", "sub"):
            raise ValueError("Неизвестное качество live-потока.")
        normalized = settings.normalized()
        errors = normalized.validate()
        if errors:
            raise ValueError(errors[0])

        url = f"{normalized.api_url}/api/mib/camera/live/{quality}.m3u8"
        try:
            async with self._create_client(normalized.timeout) as client:
                response = await client.get(url, params={"token": token})
        except httpx.RequestError as error:
            raise ValueError(_request_error_message(error))
        except Exception:
            raise ValueError("Неожиданная ошибка при получении плейлиста")

        if response.status_code == 401:
            raise LiveTokenExpiredError("Токен потока недействителен или истёк.")
        if response.status_code in (404, 503):
            raise LiveStreamUnavailableError(
                "Поток камеры недоступен — попробуйте позже."
            )
        if response.status_code == 429:
            raise ValueError("Слишком много запросов, попробуйте позже.")
        if not 200 <= response.status_code < 300:
            raise ValueError(f"Сервер ответил ошибкой ({response.status_code})")
        return response.text

    async def get_camera_status(self, settings: ConnectionSettings) -> dict:
        """Получает статус камеры."""
        normalized = settings.normalized()
        errors = normalized.validate()
        if errors:
            raise ValueError(errors[0])

        url = f"{normalized.api_url}/api/mib/camera/status"
        headers = {}
        if normalized.api_token:
            headers["Authorization"] = f"Bearer {normalized.api_token}"

        try:
            async with self._create_client(normalized.timeout) as client:
                response = await client.get(url, headers=headers)
        except httpx.RequestError as error:
            raise ValueError(_request_error_message(error))
        except Exception:
            raise ValueError("Неожиданная ошибка при получении статуса камеры")

        if response.status_code == 401:
            raise ValueError("Токен недействителен или истёк — выполните вход заново.")
        if response.status_code == 429:
            raise ValueError("Слишком много запросов, попробуйте позже.")
        if not 200 <= response.status_code < 300:
            raise ValueError(f"Сервер ответил ошибкой ({response.status_code})")

        try:
            return response.json()
        except ValueError:
            raise ValueError("Сервер вернул некорректный ответ.")

    async def get_camera_events(self, settings: ConnectionSettings, limit: int = 20) -> list:
        """Получает события камеры."""
        normalized = settings.normalized()
        errors = normalized.validate()
        if errors:
            raise ValueError(errors[0])

        url = f"{normalized.api_url}/api/mib/camera/events"
        headers = {}
        if normalized.api_token:
            headers["Authorization"] = f"Bearer {normalized.api_token}"
        
        params = {"limit": limit}

        try:
            async with self._create_client(normalized.timeout) as client:
                response = await client.get(url, headers=headers, params=params)
        except httpx.RequestError as error:
            raise ValueError(_request_error_message(error))
        except Exception:
            raise ValueError("Неожиданная ошибка при получении событий камеры")

        if response.status_code == 401:
            raise ValueError("Токен недействителен или истёк — выполните вход заново.")
        if response.status_code == 429:
            raise ValueError("Слишком много запросов, попробуйте позже.")
        if not 200 <= response.status_code < 300:
            raise ValueError(f"Сервер ответил ошибкой ({response.status_code})")

        try:
            return response.json()
        except ValueError:
            raise ValueError("Сервер вернул некорректный ответ.")

    async def get_camera_media(
        self,
        settings: ConnectionSettings,
        url: str,
        range_header: str | None = None,
    ) -> bytes:
        """Загружает снимок или клип по готовому URL из ответа /events."""
        normalized = settings.normalized()
        errors = normalized.validate()
        if errors:
            raise ValueError(errors[0])

        target = url if url.startswith(("http://", "https://")) else (
            f"{normalized.api_url}{url}"
        )
        headers = {}
        if "token=" not in urlsplit(target).query and normalized.api_token:
            headers["Authorization"] = f"Bearer {normalized.api_token}"
        if range_header:
            headers["Range"] = range_header

        try:
            async with self._create_client(normalized.timeout) as client:
                response = await client.get(target, headers=headers)
        except httpx.RequestError as error:
            raise ValueError(_request_error_message(error))
        except Exception:
            raise ValueError("Неожиданная ошибка при получении медиа")

        if response.status_code == 401:
            raise ValueError("Токен недействителен или истёк — выполните вход заново.")
        if response.status_code == 429:
            raise ValueError("Слишком много запросов, попробуйте позже.")
        if response.status_code == 404:
            raise ValueError("Сервер ответил ошибкой (404)")
        if not 200 <= response.status_code < 300:
            raise ValueError(f"Сервер ответил ошибкой ({response.status_code})")

        return response.content

    async def get_camera_snapshot(self, settings: ConnectionSettings, event_id: str) -> bytes:
        """Получает снимок события по его ID."""
        normalized = settings.normalized()
        return await self.get_camera_media(
            settings,
            f"{normalized.api_url}/api/mib/camera/events/{event_id}/snapshot.jpg",
        )

    async def get_camera_clip(
        self,
        settings: ConnectionSettings,
        event_id: str,
        range_header: str | None = None,
    ) -> bytes:
        """Получает клип события по его ID, поддерживая Range."""
        normalized = settings.normalized()
        return await self.get_camera_media(
            settings,
            f"{normalized.api_url}/api/mib/camera/events/{event_id}/clip.mp4",
            range_header=range_header,
        )

    async def control_camera(self, settings: ConnectionSettings, profile: str) -> dict:
        """Управляет камерой (смена профиля)."""
        normalized = settings.normalized()
        errors = normalized.validate()
        if errors:
            raise ValueError(errors[0])

        url = f"{normalized.api_url}/api/mib/camera/control"
        headers = {}
        if normalized.api_token:
            headers["Authorization"] = f"Bearer {normalized.api_token}"
        
        payload = {"profile": profile}

        try:
            async with self._create_client(normalized.timeout) as client:
                response = await client.post(url, headers=headers, json=payload)
        except httpx.RequestError as error:
            raise ValueError(_request_error_message(error))
        except Exception:
            raise ValueError("Неожиданная ошибка при управлении камерой")

        if response.status_code == 401:
            raise ValueError("Токен недействителен или истёк — выполните вход заново.")
        if response.status_code == 429:
            raise ValueError("Слишком много запросов, попробуйте позже.")
        if not 200 <= response.status_code < 300:
            raise ValueError(f"Сервер ответил ошибкой ({response.status_code})")

        try:
            return response.json()
        except ValueError:
            raise ValueError("Сервер вернул некорректный ответ.")
