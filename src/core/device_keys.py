"""Flet-сервис ключей устройства, хранящихся в Android Keystore."""

import flet as ft


@ft.control("DeviceKeys")
class DeviceKeys(ft.Service):
    """Сервис генерации Ed25519-ключа и подписи данных на устройстве."""

    async def generate(self) -> str | None:
        """Создаёт ключ в Keystore и возвращает публичный ключ в base64url."""
        value = await self._invoke_method("generate")
        return str(value) if value is not None else None

    async def public_key(self) -> str | None:
        """Возвращает существующий публичный ключ или None, если ключа нет."""
        value = await self._invoke_method("publicKey")
        return str(value) if value is not None else None

    async def sign(self, data: str) -> str | None:
        """Подписывает base64url-данные и возвращает подпись в base64url."""
        value = await self._invoke_method("sign", {"data": data})
        return str(value) if value is not None else None
