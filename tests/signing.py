"""Тестовые ключи: подпись реестра провайдеров и конвертов v:2."""

from __future__ import annotations

import base64
import json

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from src.core import push_channel, push_providers


def _public_pem(key: Ed25519PrivateKey) -> str:
    """Возвращает PEM публичного ключа для тестового реестра."""
    return key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("ascii")


ROOT_PRIVATE_KEY = Ed25519PrivateKey.generate()
"""Временный root-ключ только для тестов, в репозиторий не попадает."""

PROVIDER_PRIVATE_KEY = Ed25519PrivateKey.generate()
"""Временный ключ тестового провайдера, в репозиторий не попадает."""

ROOT_PUBLIC_KEY_PEM = _public_pem(ROOT_PRIVATE_KEY)
"""Публичный root-ключ для проверки тестового реестра."""

PROVIDER_PUBLIC_KEY_PEM = _public_pem(PROVIDER_PRIVATE_KEY)
"""Публичный ключ тестового провайдера."""

PROVIDER_ID = "daily_journal"
"""Идентификатор тестового провайдера."""

PROVIDER_KID = "dj-2026-1"
"""Идентификатор ключа тестового провайдера."""

PROVIDER_SENDER = "Daily Journal"
"""Имя отправителя в записи тестового провайдера."""

ENDPOINT_HOST = "journal.mibdev.crazedns.ru"
"""Разрешённый хост confirm-эндпоинта тестового провайдера."""

ENDPOINT = f"https://{ENDPOINT_HOST}/users/api/v1/push-channel/confirm/"
"""Confirm-эндпоинт тестового провайдера."""

LINK_HOST = "entry.mibdev.crazedns.ru"
"""Хост тестовой ссылки подключения."""

FALLBACK_REGISTRY = {
    "providers": {
        PROVIDER_ID: {
            "sender": PROVIDER_SENDER,
            "kid": PROVIDER_KID,
            "public_key_pem": PROVIDER_PUBLIC_KEY_PEM,
            "allowed_endpoints": [ENDPOINT_HOST],
        }
    }
}
"""Тестовый реестр до подписи root-ключом."""

_signed = dict(FALLBACK_REGISTRY)
_message = json.dumps(
    _signed, sort_keys=True, separators=(",", ":"), ensure_ascii=False
).encode("utf-8")
FALLBACK_REGISTRY["sig"] = base64.urlsafe_b64encode(
    ROOT_PRIVATE_KEY.sign(_message)
).decode("ascii").rstrip("=")
"""Подписанный root-ключом тестовый реестр провайдеров."""


def install_verifier() -> None:
    """Подменяет встроенные ключи и реестр тестовыми."""
    push_providers.ROOT_PUBLIC_KEY_PEM = ROOT_PUBLIC_KEY_PEM
    push_providers.FALLBACK_REGISTRY = FALLBACK_REGISTRY
    push_channel.DEFAULT_REGISTRY = push_providers.ProviderRegistry(
        FALLBACK_REGISTRY,
        root_key_pem=ROOT_PUBLIC_KEY_PEM,
        require_signature=True,
    )


def sign_envelope(envelope: dict) -> dict:
    """Добавляет `provider`, `kid` и подпись тестового провайдера."""
    signed = dict(envelope)
    signed.setdefault("provider", PROVIDER_ID)
    signed["kid"] = PROVIDER_KID
    signature = PROVIDER_PRIVATE_KEY.sign(
        push_channel.canonical_envelope_bytes(signed)
    )
    signed["sig"] = base64.urlsafe_b64encode(signature).decode("ascii").rstrip("=")
    return signed
