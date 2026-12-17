"""Тесты запасного пути генерации ключа устройства на старых Android."""

import asyncio
import base64

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from src.core import device_keys


def b64u(data: bytes) -> str:
    """Кодирует байты в base64url без заполнения."""
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


@pytest.fixture(autouse=True)
def private_storage(tmp_path, monkeypatch):
    """Направляет резервный ключ во временный каталог теста."""
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(tmp_path))


def test_fallback_key_is_generated_and_saved():
    """Резервный ключ создаётся, сохраняется и может подписывать данные."""
    public_key = device_keys.generate_fallback_key()
    fallback = device_keys._load_fallback()

    assert fallback is not None
    assert fallback["public_key"] == public_key
    assert (device_keys._fallback_path()).is_file()

    data = b64u(b"canonical-request")
    signature = device_keys.sign_with_fallback(data)
    padded_signature = signature + "=" * (-len(signature) % 4)
    padded_data = data + "=" * (-len(data) % 4)
    key = Ed25519PublicKey.from_public_bytes(
        base64.urlsafe_b64decode(public_key + "==")
    )
    key.verify(
        base64.urlsafe_b64decode(padded_signature),
        base64.urlsafe_b64decode(padded_data),
    )


def test_generate_uses_fallback_only_for_unsupported_keystore():
    """При ошибке 'no such algorithm: Ed25519' используется запасной путь."""
    unsupported = RuntimeError(
        "PlatformException(KEY_ERROR, no such algorithm: Ed25519 for provider "
        "AndroidKeyStore, null, null)"
    )

    class FakeService:
        """Заглушка сервиса с падающим нативным методом."""

        async def _invoke_method(self, name, args=None):
            """Имитирует отсутствие Ed25519 в Keystore."""
            raise unsupported

    public_key = asyncio.run(device_keys.DeviceKeys.generate(FakeService()))
    assert public_key == device_keys._load_fallback()["public_key"]

    class OtherErrorService:
        """Заглушка с другой нативной ошибкой."""

        async def _invoke_method(self, name, args=None):
            """Возвращает ошибку, не связанную с Ed25519."""
            raise RuntimeError("MissingPluginException")

    with pytest.raises(RuntimeError, match="MissingPluginException"):
        asyncio.run(device_keys.DeviceKeys.generate(OtherErrorService()))


def test_public_key_reads_fallback_without_native_call():
    """Если резервный ключ есть, нативный метод не вызывается."""
    expected = device_keys.generate_fallback_key()

    class FakeService:
        """Заглушка, которая не должна вызываться."""

        async def _invoke_method(self, name, args=None):
            """Падает при обращении к нативному методу."""
            raise AssertionError("native method must not be called")

    assert asyncio.run(device_keys.DeviceKeys.public_key(FakeService())) == expected
