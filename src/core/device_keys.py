"""Flet-сервис ключей устройства с запасным путём для старых Android."""

from __future__ import annotations

import base64
import binascii
import json
import os
from pathlib import Path

import flet as ft
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from src.core.app_log import LOGGER

FALLBACK_FILE = "device_key_fallback.json"
"""Имя файла с резервным ключом в приватном хранилище приложения."""


def _b64u(data: bytes) -> str:
    """Кодирует байты в base64url без заполнения."""
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _decode(value: str) -> bytes:
    """Декодирует base64url без заполнения в байты."""
    padded = value + "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(padded.encode("ascii"))


def _fallback_path() -> Path:
    """Возвращает путь к резервному ключу в приватном каталоге."""
    directory = os.getenv("FLET_APP_STORAGE_DATA") or "."
    return Path(directory) / FALLBACK_FILE


def _load_fallback() -> dict | None:
    """Читает резервный ключ; при повреждении возвращает None."""
    try:
        data = json.loads(_fallback_path().read_text(encoding="utf-8"))
    except (OSError, ValueError, binascii.Error, UnicodeEncodeError):
        return None
    if not isinstance(data, dict):
        return None
    if not isinstance(data.get("private_key"), str) or not isinstance(
        data.get("public_key"), str
    ):
        return None
    return data


def generate_fallback_key() -> str:
    """Создаёт Ed25519-ключ в Python и сохраняет его приватно."""
    key = Ed25519PrivateKey.generate()
    private_raw = key.private_bytes(
        serialization.Encoding.Raw,
        serialization.PrivateFormat.Raw,
        serialization.NoEncryption(),
    )
    public_raw = key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    path = _fallback_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {"private_key": _b64u(private_raw), "public_key": _b64u(public_raw)},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return _b64u(public_raw)


def sign_with_fallback(data: str) -> str:
    """Подписывает base64url-данные резервным ключом."""
    fallback = _load_fallback()
    if fallback is None:
        raise RuntimeError("Резервный ключ устройства не найден")
    key = Ed25519PrivateKey.from_private_bytes(_decode(fallback["private_key"]))
    return _b64u(key.sign(_decode(data)))


def _is_unsupported_keystore(error: Exception) -> bool:
    """Определяет ошибку Keystore из-за отсутствия поддержки Ed25519."""
    text = str(error)
    return "KEY_ERROR" in text and ("Ed25519" in text or "no such algorithm" in text)


@ft.control("DeviceKeys")
class DeviceKeys(ft.Service):
    """Сервис ключей устройства: Keystore с запасным путём для старых Android."""

    async def generate(self) -> str | None:
        """Создаёт ключ в Keystore или в приватном хранилище как запасной путь."""
        try:
            value = await self._invoke_method("generate")
        except Exception as error:
            if not _is_unsupported_keystore(error):
                LOGGER.log(
                    "device_keys_method_failed",
                    level="ERROR",
                    method="generate",
                    error=f"{type(error).__name__}: {error}",
                )
                raise
            LOGGER.log("device_keys_fallback_used", method="generate")
            return generate_fallback_key()
        return str(value) if value is not None else None

    async def public_key(self) -> str | None:
        """Возвращает публичный ключ устройства из Keystore или запасной."""
        fallback = _load_fallback()
        if fallback is not None:
            return str(fallback["public_key"])
        try:
            value = await self._invoke_method("publicKey")
        except Exception as error:
            if not _is_unsupported_keystore(error):
                LOGGER.log(
                    "device_keys_method_failed",
                    level="ERROR",
                    method="publicKey",
                    error=f"{type(error).__name__}: {error}",
                )
                raise
            LOGGER.log("device_keys_fallback_used", method="publicKey")
            return generate_fallback_key()
        return str(value) if value is not None else None

    async def sign(self, data: str) -> str | None:
        """Подписывает base64url-данные ключом устройства."""
        fallback = _load_fallback()
        if fallback is not None:
            return sign_with_fallback(data)
        try:
            value = await self._invoke_method("sign", {"data": data})
        except Exception as error:
            if not _is_unsupported_keystore(error):
                LOGGER.log(
                    "device_keys_method_failed",
                    level="ERROR",
                    method="sign",
                    error=f"{type(error).__name__}: {error}",
                )
                raise
            LOGGER.log("device_keys_fallback_used", method="sign")
            return sign_with_fallback(data)
        return str(value) if value is not None else None
