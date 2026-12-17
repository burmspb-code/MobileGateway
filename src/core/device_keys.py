"""Flet-сервис ключей устройства, хранящихся в Android Keystore."""

import flet as ft

from src.core.app_log import LOGGER


@ft.control("DeviceKeys")
class DeviceKeys(ft.Service):
    """Сервис генерации Ed25519-ключа и подписи данных на устройстве."""

    async def generate(self) -> str | None:
        """Создаёт ключ в Keystore и возвращает публичный ключ в base64url."""
        try:
            value = await self._invoke_method("generate")
        except Exception as error:
            LOGGER.log(
                "device_keys_method_failed",
                level="ERROR",
                method="generate",
                error=f"{type(error).__name__}: {error}",
            )
            raise
        return str(value) if value is not None else None

    async def public_key(self) -> str | None:
        """Возвращает существующий публичный ключ или None, если ключа нет."""
        try:
            value = await self._invoke_method("publicKey")
        except Exception as error:
            LOGGER.log(
                "device_keys_method_failed",
                level="ERROR",
                method="publicKey",
                error=f"{type(error).__name__}: {error}",
            )
            raise
        return str(value) if value is not None else None

    async def sign(self, data: str) -> str | None:
        """Подписывает base64url-данные и возвращает подпись в base64url."""
        try:
            value = await self._invoke_method("sign", {"data": data})
        except Exception as error:
            LOGGER.log(
                "device_keys_method_failed",
                level="ERROR",
                method="sign",
                error=f"{type(error).__name__}: {error}",
            )
            raise
        return str(value) if value is not None else None
