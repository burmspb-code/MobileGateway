"""Парсер и валидатор универсального конверта подключения к push-каналам."""

from __future__ import annotations

import base64
import binascii
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlparse

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from src.core.push_providers import DEFAULT_REGISTRY, ProviderError, ProviderRegistry

ALLOWED_ACTIONS = frozenset({"push_channel_confirm"})
"""Разрешённые действия конверта."""

ENVELOPE_VERSION = 2
"""Поддерживаемая версия универсального конверта."""

LINK_HOST = "entry.mibdev.crazedns.ru"
"""Хост deep link приложения; уточняется при согласовании с разработчиками."""

LINK_PATH = "/app/push/link/"
"""Общий путь ссылки подключения для всех провайдеров."""

MAX_SENDER_LENGTH = 30
"""Максимальная длина имени отправителя."""


class EnvelopeError(ValueError):
    """Конверт QR-кода или ссылки не прошёл проверку."""


@dataclass(frozen=True, kw_only=True)
class PushChannelEnvelope:
    """Проверенный универсальный конверт с кодом активации канала."""

    provider: str
    """Идентификатор провайдера из реестра; источник уведомлений."""

    endpoint: str
    """Адрес POST-запроса подтверждения."""

    code: str = field(repr=False)
    """Код активации: намеренно скрыт из repr, чтобы не попасть в логи."""

    sender: str
    """Имя отправителя из конверта."""

    expires_at: str | None = None
    """Срок действия кода; сервер может передать null."""

    version: int = ENVELOPE_VERSION
    """Версия формата конверта."""

    key_id: str | None = None
    """Идентификатор ключа подписи из поля kid."""


def canonical_envelope_bytes(envelope: dict) -> bytes:
    """Возвращает канонический JSON конверта без поля подписи."""
    signed_data = {key: value for key, value in envelope.items() if key != "sig"}
    return json.dumps(
        signed_data, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def verify_envelope_signature(
    envelope: dict,
    public_key_pem: str | bytes | None = None,
    *,
    registry: ProviderRegistry | None = None,
) -> None:
    """Проверяет подпись конверта ключом провайдера из реестра."""
    signature = envelope.get("sig")
    if not isinstance(signature, str) or not signature:
        raise EnvelopeError("В конверте нет подписи")
    registry = registry or DEFAULT_REGISTRY
    try:
        provider = registry.get(str(envelope.get("provider", "")))
    except ProviderError as error:
        raise EnvelopeError(str(error)) from error

    key_id = envelope.get("kid")
    if not isinstance(key_id, str) or not key_id:
        raise EnvelopeError("В конверте нет идентификатора ключа")
    if key_id != provider.kid:
        raise EnvelopeError(f"Неизвестный идентификатор ключа: {key_id!r}")

    raw_key = public_key_pem or provider.public_key_pem
    raw = raw_key.encode("utf-8") if isinstance(raw_key, str) else raw_key
    try:
        key = serialization.load_pem_public_key(raw)
    except (ValueError, TypeError) as error:
        raise EnvelopeError("Публичный ключ провайдера недействителен") from error
    if not isinstance(key, Ed25519PublicKey):
        raise EnvelopeError("Публичный ключ должен быть Ed25519")
    try:
        padded = signature + "=" * (-len(signature) % 4)
        key.verify(base64.urlsafe_b64decode(padded), canonical_envelope_bytes(envelope))
    except (InvalidSignature, ValueError, binascii.Error, TypeError) as error:
        raise EnvelopeError("Подпись QR-кода или ссылки недействительна") from error


def parse_envelope(
    source: str | bytes | dict,
    *,
    require_signature: bool = True,
    public_key_pem: str | bytes | None = None,
    registry: ProviderRegistry | None = None,
) -> PushChannelEnvelope:
    """Разбирает универсальный JSON-конверт и проверяет провайдера и подпись."""
    registry = registry or DEFAULT_REGISTRY
    if isinstance(source, bytes):
        try:
            source = source.decode("utf-8")
        except UnicodeDecodeError as error:
            raise EnvelopeError("Конверт не в UTF-8") from error
    if isinstance(source, str):
        try:
            source = json.loads(source)
        except json.JSONDecodeError as error:
            raise EnvelopeError("QR-код не содержит корректный JSON") from error
    if not isinstance(source, dict):
        raise EnvelopeError("Конверт должен быть объектом JSON")

    version = source.get("v")
    if isinstance(version, bool) or version != ENVELOPE_VERSION:
        raise EnvelopeError(f"Неподдерживаемая версия конверта: {version!r}")
    action = source.get("action")
    if action not in ALLOWED_ACTIONS:
        raise EnvelopeError(f"Неизвестное действие конверта: {action!r}")

    provider_id = source.get("provider")
    if not isinstance(provider_id, str) or not provider_id.strip():
        raise EnvelopeError("В конверте нет провайдера")
    provider_id = provider_id.strip()
    try:
        provider = registry.get(provider_id)
    except ProviderError as error:
        raise EnvelopeError(str(error)) from error

    payload = source.get("payload")
    if not isinstance(payload, dict):
        raise EnvelopeError("В конверте нет payload")

    endpoint = _validate_endpoint(source.get("endpoint"))
    if not provider.allows_endpoint(endpoint):
        raise EnvelopeError(f"Хост endpoint не разрешён провайдеру {provider_id!r}")

    code = payload.get("code")
    if not isinstance(code, str) or not code.strip():
        raise EnvelopeError("В конверте нет кода активации")
    sender = payload.get("sender")
    if not isinstance(sender, str) or not sender.strip():
        raise EnvelopeError("В конверте нет имени отправителя")
    sender = sender.strip()
    if len(sender) > MAX_SENDER_LENGTH:
        raise EnvelopeError("Имя отправителя длиннее 30 символов")
    if sender != provider.sender:
        raise EnvelopeError("Отправитель не соответствует провайдеру")

    expires_at = payload.get("expires_at")
    if expires_at is not None:
        if not isinstance(expires_at, str):
            raise EnvelopeError("expires_at должен быть строкой или null")
        _validate_expiration(expires_at)

    if require_signature:
        verify_envelope_signature(source, public_key_pem, registry=registry)
    return PushChannelEnvelope(
        provider=provider_id,
        endpoint=endpoint,
        code=code.strip(),
        sender=sender,
        expires_at=expires_at,
        key_id=source.get("kid"),
    )


def parse_link(
    link: str,
    *,
    require_signature: bool = True,
    public_key_pem: str | bytes | None = None,
    registry: ProviderRegistry | None = None,
) -> PushChannelEnvelope:
    """Декодирует `d`, проверяет конверт, провайдера и подпись."""
    registry = registry or DEFAULT_REGISTRY
    if not isinstance(link, str) or not link.strip():
        raise EnvelopeError("Ссылка пустая")
    raw_link = link.strip()
    if raw_link.startswith("/"):
        raw_link = f"https://{LINK_HOST}{raw_link}"

    parsed = urlparse(raw_link)
    if parsed.scheme != "https" or not parsed.hostname:
        raise EnvelopeError("Ссылка должна быть HTTPS-адресом с хостом")
    if parsed.path.rstrip("/") != LINK_PATH.rstrip("/"):
        raise EnvelopeError("Неверный путь ссылки подключения")

    values = parse_qs(parsed.query, keep_blank_values=True).get("d", [])
    if len(values) != 1 or not values[0]:
        raise EnvelopeError("В ссылке нет параметра d")
    return parse_envelope(
        _decode_base64url(values[0]),
        require_signature=require_signature,
        public_key_pem=public_key_pem,
        registry=registry,
    )


def looks_like_link(value: str) -> bool:
    """Определяет, что распознанный текст — ссылка, а не JSON QR-кода."""
    stripped = value.strip()
    return stripped.startswith(("https://", "http://", "/"))


def link_from_route(route: str) -> str | None:
    """Превращает маршрут Flet в ссылку подключения, если это deep link."""
    if not route or not isinstance(route, str):
        return None
    if "app/push/link/" not in route or "d=" not in route:
        return None
    if route.startswith(("https://", "http://")):
        return route
    return f"https://{LINK_HOST}{route if route.startswith('/') else '/' + route}"


def _validate_endpoint(value: object) -> str:
    """Проверяет, что endpoint — HTTPS-адрес без учётных данных."""
    if not isinstance(value, str) or not value.strip():
        raise EnvelopeError("В конверте нет endpoint")
    endpoint = value.strip()
    parsed = urlparse(endpoint)
    if parsed.scheme != "https":
        raise EnvelopeError("Endpoint должен использовать HTTPS")
    if not parsed.hostname:
        raise EnvelopeError("В endpoint не указан хост")
    if parsed.username or parsed.password:
        raise EnvelopeError("Endpoint не должен содержать учётные данные")
    if not parsed.path.startswith("/"):
        raise EnvelopeError("Endpoint должен содержать путь")
    return endpoint


def _validate_expiration(expires_at: str) -> None:
    """Проверяет, что срок действия кода ещё не истёк."""
    try:
        expires = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
    except ValueError as error:
        raise EnvelopeError("expires_at не является датой ISO 8601") from error
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=UTC)
    if expires <= datetime.now(UTC):
        raise EnvelopeError("Срок действия кода истёк, запросите новый QR")


def _decode_base64url(value: str) -> bytes:
    """Декодирует канонический JSON из URL-safe base64 без заполнения."""
    padded = value + "=" * (-len(value) % 4)
    try:
        return base64.urlsafe_b64decode(padded.encode("ascii"))
    except (binascii.Error, UnicodeEncodeError, ValueError) as error:
        raise EnvelopeError("Параметр d не является base64url") from error
