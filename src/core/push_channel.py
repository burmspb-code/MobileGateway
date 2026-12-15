"""Парсер и валидатор самодостаточного конверта подключения v4."""

from __future__ import annotations

import base64
import binascii
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

ALLOWED_ACTIONS = frozenset({"push_channel_confirm"})
"""Разрешённые действия конверта."""

ENVELOPE_VERSION = 4
"""Поддерживаемая версия конверта."""

TICKET_TTL_SECONDS = 170
"""Максимальное время жизни заявки в QR/ссылке."""

LINK_HOST = "entry.mibdev.crazedns.ru"
"""Хост deep link приложения."""

LINK_PATH = "/app/push/link/"
"""Общий путь ссылки подключения для всех провайдеров."""

ROOT_PUBLIC_KEY = "xcQe-5ODL-_RohRyVa6JUKNtC8GHnrBfrdSoJTQdOUs"
"""Вшитый публичный root-ключ — якорь доверия."""

MAX_SENDER_LENGTH = 30
"""Максимальная длина имени отправителя в подтверждении."""


class EnvelopeError(ValueError):
    """Конверт QR-кода или ссылки не прошёл проверку."""


@dataclass(frozen=True, kw_only=True)
class PushChannelEnvelope:
    """Проверенный конверт v4 с подписанным сертификатом провайдера."""

    provider: str
    """Идентификатор провайдера; совпадает с `cert.provider`."""

    endpoint: str
    """HTTPS-адрес для подтверждения; подписан конвертом."""

    request_id: str
    """Одноразовый идентификатор заявки."""

    expires_at: str
    """Момент истечения заявки."""

    cert: dict
    """Подписанный root-ключом сертификат публичного ключа провайдера."""

    cert_sig: str
    """Подпись сертификата root-ключом."""

    version: int = ENVELOPE_VERSION
    """Версия формата конверта."""


def canonical_bytes(data: dict) -> bytes:
    """Возвращает канонические байты JSON для подписи."""
    return json.dumps(
        data, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def _b64url_decode(value: str) -> bytes:
    """Декодирует base64url без заполнения в байты."""
    padded = value + "=" * (-len(value) % 4)
    try:
        return base64.urlsafe_b64decode(padded.encode("ascii"))
    except (binascii.Error, UnicodeEncodeError, ValueError) as error:
        raise EnvelopeError("Некорректный base64url") from error


def _verify(data: dict, signature: str, public_key: str, what: str) -> None:
    """Проверяет Ed25519-подпись канонического JSON без поля sig."""
    if not isinstance(signature, str) or not signature:
        raise EnvelopeError(f"В {what} нет подписи")
    signed = {key: value for key, value in data.items() if key != "sig"}
    try:
        key = Ed25519PublicKey.from_public_bytes(_b64url_decode(public_key))
        key.verify(_b64url_decode(signature), canonical_bytes(signed))
    except (InvalidSignature, ValueError, TypeError) as error:
        raise EnvelopeError(f"Подпись {what} недействительна") from error


def _parse_iso(value: object, field: str) -> datetime:
    """Разбирает ISO 8601 и приводит к UTC."""
    if not isinstance(value, str) or not value:
        raise EnvelopeError(f"Поле {field} должно быть датой ISO 8601")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise EnvelopeError(f"Поле {field} не является датой ISO 8601") from error
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed


def verify_envelope(source: dict) -> str:
    """Проверяет сертификат и подпись конверта, возвращая ключ провайдера."""
    cert = source.get("cert")
    if not isinstance(cert, dict):
        raise EnvelopeError("В конверте нет сертификата провайдера")
    if cert.get("provider") != source.get("provider"):
        raise EnvelopeError("Сертификат принадлежит другому провайдеру")
    _verify(cert, str(source.get("cert_sig", "")), ROOT_PUBLIC_KEY, "сертификата")
    public_key = cert.get("pub_key")
    if not isinstance(public_key, str) or not public_key:
        raise EnvelopeError("В сертификате нет публичного ключа")
    _parse_iso(cert.get("expires_at"), "срока действия сертификата")
    _verify(source, str(source.get("sig", "")), public_key, "конверта")
    return public_key


def parse_envelope(source: str | bytes | dict) -> PushChannelEnvelope:
    """Разбирает конверт v4 и проверяет обе подписи и срок заявки."""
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

    provider = source.get("provider")
    if not isinstance(provider, str) or not provider.strip():
        raise EnvelopeError("В конверте нет провайдера")
    request_id = source.get("request_id")
    if not isinstance(request_id, str) or not request_id.strip():
        raise EnvelopeError("В конверте нет идентификатора заявки")

    expires = _parse_iso(source.get("expires_at"), "срока действия заявки")
    age = expires - datetime.now(UTC)
    if age <= timedelta(0) or age > timedelta(seconds=TICKET_TTL_SECONDS):
        raise EnvelopeError("Срок действия заявки истёк или слишком длинный")

    endpoint = _validate_endpoint(source.get("endpoint"))
    verify_envelope(source)

    return PushChannelEnvelope(
        provider=provider.strip(),
        endpoint=endpoint,
        request_id=request_id.strip(),
        expires_at=str(source["expires_at"]),
        cert=dict(source["cert"]),
        cert_sig=str(source["cert_sig"]),
    )


def parse_link(link: str) -> PushChannelEnvelope:
    """Декодирует `d`, проверяет конверт и обе подписи."""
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
    return parse_envelope(_b64url_decode(values[0]))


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
