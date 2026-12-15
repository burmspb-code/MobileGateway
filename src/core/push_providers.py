"""Реестр провайдеров уведомлений и проверка его root-подписи."""

from __future__ import annotations

import base64
import binascii
import json
from dataclasses import dataclass
from urllib.parse import urlparse

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from src.core.push_channel_keys import FALLBACK_REGISTRY, ROOT_PUBLIC_KEY_PEM


class ProviderError(ValueError):
    """Реестр или запись провайдера не прошла проверку."""


@dataclass(frozen=True)
class Provider:
    """Запись реестра для независимого источника уведомлений."""

    provider_id: str
    """Идентификатор провайдера из поля `provider` конверта."""

    sender: str
    """Имя отправителя, обязательное для совпадения с конвертом."""

    kid: str
    """Идентификатор публичного ключа подписи конвертов."""

    public_key_pem: str
    """Публичный Ed25519-ключ проверки подписи конвертов."""

    allowed_endpoints: tuple[str, ...]
    """Разрешённые хосты confirm-эндпоинта."""

    def allows_endpoint(self, endpoint: str) -> bool:
        """Проверяет, что хост endpoint разрешён этой записью."""
        return (urlparse(endpoint).hostname or "") in self.allowed_endpoints


def canonical_registry_bytes(registry: dict) -> bytes:
    """Возвращает канонические байты реестра без поля подписи."""
    data = {key: value for key, value in registry.items() if key != "sig"}
    return json.dumps(
        data, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def _load_public_key(pem: str | bytes) -> Ed25519PublicKey:
    """Загружает Ed25519-ключ из PEM, отклоняя другие типы ключей."""
    raw = pem.encode("utf-8") if isinstance(pem, str) else pem
    key = serialization.load_pem_public_key(raw)
    if not isinstance(key, Ed25519PublicKey):
        raise ProviderError("Публичный ключ должен быть Ed25519")
    return key


def verify_registry_signature(
    registry: dict, root_key_pem: str | bytes = ROOT_PUBLIC_KEY_PEM
) -> None:
    """Проверяет подпись реестра root-ключом, вшитым в приложение."""
    if not root_key_pem:
        raise ProviderError("Root-ключ не настроен: обновления реестра недоступны")
    signature = registry.get("sig")
    if not isinstance(signature, str) or not signature:
        raise ProviderError("В реестре нет подписи")
    try:
        padded = signature + "=" * (-len(signature) % 4)
        _load_public_key(root_key_pem).verify(
            base64.urlsafe_b64decode(padded), canonical_registry_bytes(registry)
        )
    except (InvalidSignature, ValueError, binascii.Error, TypeError) as error:
        raise ProviderError("Подпись реестра провайдеров недействительна") from error


class ProviderRegistry:
    """Хранит проверенный реестр и выдаёт записи провайдеров."""

    def __init__(
        self,
        registry: dict | None = None,
        *,
        root_key_pem: str | bytes = ROOT_PUBLIC_KEY_PEM,
        require_signature: bool | None = None,
    ):
        """Проверяет реестр и разбирает записи провайдеров.

        Встроенный реестр доверен как часть APK и подпись не требует;
        загруженный с URL реестр проверяется root-ключом. Пустой реестр
        допустим: это означает, что подписок на уведомления пока нет.
        """
        embedded = registry is None
        data = FALLBACK_REGISTRY if embedded else registry
        if require_signature is None:
            require_signature = not embedded
        if require_signature:
            verify_registry_signature(data, root_key_pem)
        providers = data.get("providers")
        if not isinstance(providers, dict):
            raise ProviderError("В реестре нет раздела providers")
        self._providers = {
            str(provider_id): self._parse_provider(str(provider_id), item)
            for provider_id, item in providers.items()
        }

    @staticmethod
    def _parse_provider(provider_id: str, item: object) -> Provider:
        """Собирает запись провайдера из словаря реестра."""
        if not isinstance(item, dict):
            raise ProviderError(f"Запись провайдера {provider_id!r} не объект JSON")
        endpoints = item.get("allowed_endpoints")
        if not isinstance(endpoints, list) or not all(
            isinstance(host, str) and host for host in endpoints
        ):
            raise ProviderError(
                f"У провайдера {provider_id!r} нет списка разрешённых хостов"
            )
        return Provider(
            provider_id=provider_id,
            sender=str(item.get("sender", "") or ""),
            kid=str(item.get("kid", "") or ""),
            public_key_pem=str(item.get("public_key_pem", "") or ""),
            allowed_endpoints=tuple(endpoints),
        )

    def get(self, provider_id: str) -> Provider:
        """Возвращает запись провайдера или выбрасывает ProviderError."""
        try:
            return self._providers[provider_id]
        except KeyError as error:
            raise ProviderError(f"Неизвестный провайдер: {provider_id!r}") from error

    def by_kid(self, kid: str) -> Provider:
        """Находит провайдера по идентификатору ключа подписи."""
        for provider in self._providers.values():
            if provider.kid == kid:
                return provider
        raise ProviderError(f"Неизвестный идентификатор ключа: {kid!r}")

    def provider_ids(self) -> tuple[str, ...]:
        """Возвращает идентификаторы всех провайдеров реестра."""
        return tuple(self._providers)


DEFAULT_REGISTRY = ProviderRegistry()
"""Проверенный встроенный реестр, используемый парсером по умолчанию."""
