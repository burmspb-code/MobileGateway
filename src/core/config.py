import os
import re
from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit

from dotenv import load_dotenv

# Публичные эндпоинты API-приложения mib_server.
DEFAULT_HEALTH_ENDPOINT = "/api/mib/health"
LOGIN_ENDPOINT = "/api/mib/auth/login"
CORE_STATUS_ENDPOINT = "/api/mib/core/status"
CORE_MODULES_ENDPOINT = "/api/mib/core/modules"
CORE_CAPABILITIES_ENDPOINT = "/api/mib/core/capabilities"
CORE_ROUTES_ENDPOINT = "/api/mib/core/routes"
MODULE_ENABLE_ENDPOINT = "/api/mib/core/modules/{name}/enable"
MODULE_DISABLE_ENDPOINT = "/api/mib/core/modules/{name}/disable"
CAMERA_LIVE_TOKEN_ENDPOINT = "/api/mib/camera/live/token"
CAMERA_LIVE_INFO_ENDPOINT = "/api/mib/camera/live/info"

# Загружаем переменные из локального файла .env (если он существует в корне проекта).
# В упакованном мобильном приложении find_dotenv() может выбросить AssertionError,
# поэтому ошибку загрузки .env безопасно игнорируем — используются значения по умолчанию.
try:
    load_dotenv()
except Exception:
    pass


@dataclass
class ConnectionSettings:
    """Пользовательские настройки подключения к серверу."""

    api_url: str = ""
    api_token: str = ""
    timeout: float = 20.0
    username: str = ""
    password: str = ""
    save_session: bool = True

    def normalized(self) -> ConnectionSettings:
        """Приводит настройки к базовому адресу без пути API."""
        api_url = self.api_url.strip().rstrip("/")
        parts = urlsplit(api_url)
        if parts.scheme and parts.netloc and parts.path:
            marker = re.search(r"/api(?=/|$)", parts.path)
            if marker:
                prefix = parts.path[: marker.start()].rstrip("/")
                api_url = urlunsplit((parts.scheme, parts.netloc, prefix, "", ""))

        return ConnectionSettings(
            api_url=api_url,
            api_token=self.api_token.strip(),
            timeout=self.timeout,
            username=self.username.strip(),
            password=self.password,
            save_session=self.save_session,
        )

    def validate(self) -> list[str]:
        """Возвращает список ошибок в настройках подключения."""
        errors: list[str] = []
        url = self.api_url.strip()
        if not url:
            errors.append("Укажите адрес сервера.")
        elif not (url.startswith("http://") or url.startswith("https://")):
            errors.append("Адрес сервера должен начинаться с http:// или https://.")

        if self.timeout <= 0:
            errors.append("Таймаут должен быть больше 0.")
        if self.timeout > 60:
            errors.append("Таймаут не должен превышать 60 секунд.")

        return errors

    @property
    def health_check_url(self) -> str:
        """Возвращает полный URL проверки соединения."""
        normalized = self.normalized()
        if not normalized.api_url:
            return ""
        return f"{normalized.api_url}{DEFAULT_HEALTH_ENDPOINT}"


@dataclass(frozen=True)
class Settings:
    """Конфигурация приложения, читаемая из переменных окружения."""

    # Основная информация о приложении
    app_title: str = "Mobile Gateway"
    app_version: str = "0.1.0"

    # Сетевые настройки (адрес вашего сервера)
    api_url: str = os.getenv("API_URL", "http://192.168.1.100:8000")
    api_timeout: float = float(os.getenv("API_TIMEOUT", "20.0"))

    # Настройки мультимедиа и камер
    stream_url: str = os.getenv("STREAM_URL", "")
    snapshot_endpoint: str = os.getenv("SNAPSHOT_ENDPOINT", "/camera/snapshot")

    # Авторизация (если сервер использует токен или API-ключ)
    api_token: str = os.getenv("API_TOKEN", "")

    @property
    def full_snapshot_url(self) -> str:
        """Возвращает полный адрес для получения снимка с сервера."""
        base = self.api_url.rstrip("/")
        path = self.snapshot_endpoint.lstrip("/")
        return f"{base}/{path}"


# Единый объект настроек, который импортируется во все модули проекта
settings = Settings()