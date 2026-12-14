"""Тестовая подпись QR-конвертов с временной парой Ed25519-ключей."""

from __future__ import annotations

import base64

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from src.core import push_channel

PRIVATE_KEY = Ed25519PrivateKey.generate()
"""Временный приватный ключ только для тестов, в репозиторий не попадает."""

PUBLIC_KEY_ID = "test"
"""Идентификатор тестового ключа."""

PUBLIC_KEY_PEM = PRIVATE_KEY.public_key().public_bytes(
    serialization.Encoding.PEM,
    serialization.PublicFormat.SubjectPublicKeyInfo,
).decode("ascii")


def install_verifier() -> None:
    """Подменяет встроенный ключ приложения тестовым публичным ключом."""
    push_channel.PUBLIC_KEY_ID = PUBLIC_KEY_ID
    push_channel.PUBLIC_KEY_PEM = PUBLIC_KEY_PEM


def sign_envelope(envelope: dict) -> dict:
    """Добавляет kid и корректную подпись к конверту для тестов."""
    signed = dict(envelope)
    signed["kid"] = PUBLIC_KEY_ID
    signature = PRIVATE_KEY.sign(push_channel.canonical_envelope_bytes(signed))
    signed["sig"] = base64.urlsafe_b64encode(signature).decode("ascii").rstrip("=")
    return signed
