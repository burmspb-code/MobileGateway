"""Тестовый провайдер: ключи, сертификат v4 и подпись конверта."""

import base64
from datetime import UTC, datetime

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from src.core.push_channel import canonical_bytes


def b64u(data: bytes) -> str:
    """Кодирует байты в base64url без заполнения."""
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def raw_public_key(key: Ed25519PrivateKey) -> str:
    """Возвращает сырой Ed25519-ключ в base64url."""
    return b64u(
        key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
    )


ROOT_KEY = Ed25519PrivateKey.generate()
"""Тестовый root-ключ: приватная часть только в памяти тестов."""

PROVIDER_KEY = Ed25519PrivateKey.generate()
"""Тестовый ключ провайдера: приватная часть только в памяти тестов."""

ROOT_PUBLIC_KEY = raw_public_key(ROOT_KEY)
"""Публичный root-ключ для подмены вшитого якоря в тестах."""

PROVIDER_PUBLIC_KEY = raw_public_key(PROVIDER_KEY)
"""Публичный ключ тестового провайдера."""

PROVIDER_ID = "daily_journal"
"""Идентификатор тестового провайдера."""

PROVIDER_SENDER = "Daily Journal"
"""Имя отправителя тестового провайдера."""

KID = "dj-test-1"
"""Идентификатор ключа тестового провайдера."""

CERT = {
    "provider": PROVIDER_ID,
    "kid": KID,
    "pub_key": PROVIDER_PUBLIC_KEY,
    "expires_at": "2027-12-15T00:00:00Z",
}
"""Сертификат тестового провайдера."""

CERT_SIG = b64u(ROOT_KEY.sign(canonical_bytes(CERT)))
"""Подпись сертификата тестовым root-ключом."""

ENDPOINT_HOST = "journal.mibdev.crazedns.ru"
"""Хост confirm-эндпоинта тестового провайдера."""

ENDPOINT = f"https://{ENDPOINT_HOST}/users/api/v1/push-channel/confirm/"
"""Confirm-эндпоинт тестового провайдера."""

LINK_HOST = "entry.mibdev.crazedns.ru"
"""Хост тестовой ссылки подключения."""


def sign_envelope(envelope: dict) -> dict:
    """Добавляет сертификат и подпись провайдера в конверт v4."""
    signed = dict(envelope)
    signed["cert"] = dict(CERT)
    signed["cert_sig"] = CERT_SIG
    signed["sig"] = b64u(PROVIDER_KEY.sign(canonical_bytes(signed)))
    return signed


def ticket(**changes) -> dict:
    """Возвращает валидный конверт v4 с возможными правками."""
    expires = (datetime.now(UTC).timestamp() + 120)
    envelope = {
        "v": 4,
        "action": "push_channel_confirm",
        "provider": PROVIDER_ID,
        "endpoint": ENDPOINT,
        "request_id": "req_test_123456789",
        "expires_at": datetime.fromtimestamp(expires, UTC).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        ),
    }
    envelope.update(changes)
    return sign_envelope(envelope)
