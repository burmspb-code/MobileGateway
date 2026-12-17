"""Клиент identity-сервиса: регистрация устройства и pairing."""

from __future__ import annotations

import asyncio
import base64
import binascii
import hashlib
import json
import os
import secrets
import uuid
from datetime import UTC, datetime
from pathlib import Path

import httpx
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

try:
    from src.core._build_key import BUILD_KEY_ID, BUILD_PRIVATE_KEY_B64
except ImportError:
    BUILD_KEY_ID = ""
    BUILD_PRIVATE_KEY_B64 = ""

from src.core.app_log import LOGGER
from src.core.device_keys import DeviceKeys
from src.core.push_channel import MAX_SENDER_LENGTH, PushChannelEnvelope

IDENTITY_BASE_URL = "https://identity.mibdev.crazedns.ru"
"""Публичный адрес развёрнутого identity-сервиса."""

ROOT_PUBLIC_KEY = "xcQe-5ODL-_RohRyVa6JUKNtC8GHnrBfrdSoJTQdOUs"
"""Вшитый публичный root-ключ — якорь доверия приложения."""

STORE_FILE = "identity.json"
"""Имя файла с удостоверением в приватном хранилище приложения."""


class IdentityError(Exception):
    """Identity-сервис или удостоверение не прошли проверку."""


class IdentityRequestError(IdentityError):
    """Ошибка запроса с кодом, текстом и HTTP-статусом от сервера."""

    def __init__(self, code: str, detail: str, status: int):
        """Сохраняет код, текст ответа и HTTP-статус."""
        super().__init__(detail or code)
        self.code = code
        self.detail = detail
        self.status = status


def canonical_bytes(data: dict) -> bytes:
    """Возвращает канонические байты JSON для подписи и проверки."""
    return json.dumps(
        data, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def _b64url_decode(value: str) -> bytes:
    """Декодирует base64url без заполнения в байты."""
    padded = value + "=" * (-len(value) % 4)
    try:
        return base64.urlsafe_b64decode(padded.encode("ascii"))
    except (binascii.Error, UnicodeEncodeError, ValueError) as error:
        raise IdentityError("Некорректный base64url") from error


def _b64url_encode(value: bytes) -> str:
    """Кодирует байты в base64url без завершающих знаков равенства."""
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def verify_document(document: dict, public_key: str) -> None:
    """Проверяет подпись подписанного документа указанным ключом."""
    signature = document.get("sig")
    if not isinstance(signature, str) or not signature:
        raise IdentityError("В документе нет подписи")
    signed = {key: value for key, value in document.items() if key != "sig"}
    try:
        key = Ed25519PublicKey.from_public_bytes(_b64url_decode(public_key))
        key.verify(_b64url_decode(signature), canonical_bytes(signed))
    except (InvalidSignature, ValueError, TypeError) as error:
        raise IdentityError("Подпись документа недействительна") from error


class IdentityStore:
    """Хранит device_id, публичный ключ и удостоверения в локальном JSON."""

    def __init__(self, path: Path | str | None = None):
        """Открывает файл хранилища в приватном каталоге приложения."""
        if path is None:
            directory = os.getenv("FLET_APP_STORAGE_DATA") or "."
            path = Path(directory) / STORE_FILE
        self.path = Path(path)

    def load(self) -> dict:
        """Читает сохранённые данные, возвращая пустой словарь при ошибке."""
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def save(self, data: dict) -> None:
        """Атомарно записывает данные удостоверения в JSON."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_name(f"{self.path.name}.tmp")
        temp.write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        temp.replace(self.path)


class IdentityClient:
    """Вызывает API identity-сервиса и проверяет полученные документы."""

    def __init__(
        self,
        keys: DeviceKeys,
        store: IdentityStore | None = None,
        client: httpx.AsyncClient | None = None,
        base_url: str = IDENTITY_BASE_URL,
    ):
        """Создаёт клиента с сервисом ключей и опциональным HTTP-клиентом."""
        self.keys = keys
        self.store = store or IdentityStore()
        self._client = client
        self.base_url = base_url.rstrip("/")
        self._state = self.store.load()
        if not self._state.get("device_id"):
            self._state["device_id"] = f"dev_{uuid.uuid4().hex}"

    @property
    def device_id(self) -> str:
        """Возвращает идентификатор устройства, сохраняя его при первом доступе."""
        device_id = str(self._state["device_id"])
        self.store.save(self._state)
        return device_id

    @property
    def identity(self) -> dict | None:
        """Возвращает текущее удостоверение устройства, если оно есть."""
        return self._state.get("identity")

    async def _request_url(self, method: str, url: str, **kwargs) -> dict:
        """Выполняет запрос по абсолютному адресу и проверяет HTTP-статус."""
        if self._client is not None:
            response = await self._client.request(method, url, **kwargs)
        else:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.request(method, url, **kwargs)
        if response.status_code >= 400:
            code = ""
            detail = ""
            try:
                data = response.json()
            except ValueError:
                data = None
            if isinstance(data, dict):
                code = str(data.get("error", "") or "")
                detail = str(data.get("detail", "") or "")
            raise IdentityRequestError(
                code, detail or f"HTTP {response.status_code}", response.status_code
            )
        try:
            data = response.json()
        except ValueError as error:
            raise IdentityError("Сервис вернул некорректный JSON") from error
        if not isinstance(data, dict):
            raise IdentityError("Ответ сервиса не объект JSON")
        return data

    async def _request(self, method: str, path: str, **kwargs) -> dict:
        """Выполняет запрос к identity-сервису по его базовому адресу."""
        return await self._request_url(method, f"{self.base_url}{path}", **kwargs)

    async def confirm_channel(self, envelope: PushChannelEnvelope) -> dict:
        """Подтверждает тикет v4 у провайдера и возвращает topic и sender."""
        identity = self.identity
        if not isinstance(identity, dict):
            raise IdentityError("Устройство не зарегистрировано в identity-сервисе")
        if identity.get("device_id") != self.device_id:
            raise IdentityError("Удостоверение выдано другому устройству")
        body = {
            "request_id": envelope.request_id,
            "device_id": self.device_id,
            "identity": identity,
            "timestamp": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "nonce": secrets.token_urlsafe(16),
        }
        encoded = _b64url_encode(canonical_bytes(body))
        signature = await self.keys.sign(encoded)
        if not signature:
            raise IdentityError("Устройство не смогло подписать proof")
        identity_key = str(identity.get("pub_key", "") or "")
        LOGGER.log(
            "device_proof_keys",
            identity_fp=hashlib.sha256(identity_key.encode()).hexdigest()[:12],
            stored_fp=hashlib.sha256(
                str(self._state.get("pub_key", "") or "").encode()
            ).hexdigest()[:12],
        )
        try:
            Ed25519PublicKey.from_public_bytes(
                _b64url_decode(identity_key)
            ).verify(_b64url_decode(signature), canonical_bytes(body))
        except (InvalidSignature, ValueError, TypeError) as error:
            LOGGER.log(
                "device_proof_signature_mismatch",
                level="ERROR",
                error=f"{type(error).__name__}: {error}",
            )
            raise IdentityError(
                "Подпись proof не соответствует ключу удостоверения"
            ) from error
        body["sig"] = signature

        attempts = 3
        for attempt in range(attempts):
            try:
                data = await self._request_url("POST", envelope.endpoint, json=body)
            except IdentityRequestError as error:
                retryable = error.status == 429 or 500 <= error.status < 600
                if not retryable or attempt == attempts - 1:
                    raise
                await asyncio.sleep(0.5 * 2**attempt)
                continue
            break

        verify_document(data, envelope.cert["pub_key"])
        if data.get("provider") != envelope.provider:
            raise IdentityError("Подтверждение выдано другому провайдеру")
        if data.get("request_id") != envelope.request_id:
            raise IdentityError("Подтверждение относится к другой заявке")
        topic = str(data.get("push_topic", "") or "").strip()
        sender = str(data.get("sender", "") or "").strip()
        if not topic or not sender:
            raise IdentityError("В подтверждении нет топика или имени отправителя")
        if len(sender) > MAX_SENDER_LENGTH:
            raise IdentityError("Имя отправителя слишком длинное")
        return {"provider": envelope.provider, "push_topic": topic, "sender": sender}

    async def fetch_issuer(self) -> dict:
        """Загружает подписанный intermediate и проверяет его root-ключом."""
        data = await self._request("GET", "/.well-known/identity/keys")
        issuer = data.get("issuer")
        if not isinstance(issuer, dict):
            raise IdentityError("В ответе нет intermediate-ключа")
        verify_document(issuer, ROOT_PUBLIC_KEY)
        self._state["issuer"] = issuer
        self.store.save(self._state)
        return issuer

    def _issuer_key(self) -> str:
        """Возвращает публичный intermediate-ключ из сохранённого документа."""
        issuer = self._state.get("issuer")
        if not isinstance(issuer, dict) or not issuer.get("pub_key"):
            raise IdentityError("Нет проверенного intermediate-ключа")
        return str(issuer["pub_key"])

    async def _sign_body(self, body: dict) -> dict:
        """Подписывает тело запроса ключом устройства для доказательства владения."""
        signed = dict(body)
        signed["device_id"] = self.device_id
        signed["timestamp"] = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        signed["nonce"] = secrets.token_urlsafe(16)
        encoded = _b64url_encode(canonical_bytes(signed))
        signature = await self.keys.sign(encoded)
        if not signature:
            raise IdentityError("Устройство не смогло подписать запрос")
        signed["sig"] = signature
        return signed

    async def ensure_key(self) -> str:
        """Возвращает публичный ключ устройства, создавая его при отсутствии."""
        public_key = await self.keys.public_key()
        if not public_key:
            public_key = await self.keys.generate()
        if not public_key:
            raise IdentityError("Не удалось получить ключ устройства")
        self._state["pub_key"] = public_key
        self.store.save(self._state)
        return public_key

    async def enroll(self, code: str) -> dict:
        """Регистрирует устройство по одноразовому коду и сохраняет удостоверение."""
        public_key = await self.ensure_key()
        issuer = await self.fetch_issuer()
        body = {
            "code": code,
            "device_id": self.device_id,
            "pub_key": public_key,
            "timestamp": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "nonce": secrets.token_urlsafe(16),
        }
        data = await self._request("POST", "/identity/enroll", json=body)
        identity = data.get("identity")
        if not isinstance(identity, dict):
            raise IdentityError("В ответе нет удостоверения")
        verify_document(identity, str(issuer["pub_key"]))
        if identity.get("device_id") != self.device_id:
            raise IdentityError("Удостоверение выдано другому устройству")
        self._state["identity"] = identity
        self.store.save(self._state)
        return identity

    async def enroll_by_build_key(self) -> dict:
        """Регистрирует устройство по ключу сборки без действий пользователя."""
        if not BUILD_KEY_ID or not BUILD_PRIVATE_KEY_B64:
            raise IdentityError("Ключ сборки не настроен")
        LOGGER.log("device_registration_started", kid=BUILD_KEY_ID)
        public_key = await self.ensure_key()
        LOGGER.log("device_key_ready")
        body = {
            "kid": BUILD_KEY_ID,
            "device_id": self.device_id,
            "pub_key": public_key,
            "timestamp": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "nonce": secrets.token_urlsafe(16),
        }
        private_key = Ed25519PrivateKey.from_private_bytes(
            _b64url_decode(BUILD_PRIVATE_KEY_B64)
        )
        body["sig"] = _b64url_encode(private_key.sign(canonical_bytes(body)))

        data = await self._request("POST", "/identity/enroll-by-build-key", json=body)
        issuer = data.get("issuer")
        identity = data.get("identity")
        if not isinstance(issuer, dict) or not isinstance(identity, dict):
            raise IdentityError("В ответе нет удостоверения или intermediate-ключа")
        verify_document(issuer, ROOT_PUBLIC_KEY)
        verify_document(identity, str(issuer["pub_key"]))
        if identity.get("device_id") != self.device_id:
            raise IdentityError("Удостоверение выдано другому устройству")
        LOGGER.log("device_identity_received")
        self._state["issuer"] = issuer
        self._state["identity"] = identity
        self.store.save(self._state)
        LOGGER.log("device_identity_saved")
        return identity

    async def ensure_identity(self) -> None:
        """Обеспечивает удостоверение, регистрируя устройство при первом запуске."""
        if self.identity is not None:
            return
        await self.enroll_by_build_key()

    async def renew(self) -> dict:
        """Обновляет удостоверение устройства по подписи его ключом."""
        body = await self._sign_body({})
        data = await self._request("POST", "/identity/renew", json=body)
        identity = data.get("identity")
        if not isinstance(identity, dict):
            raise IdentityError("В ответе нет удостоверения")
        verify_document(identity, self._issuer_key())
        self._state["identity"] = identity
        self.store.save(self._state)
        return identity

    async def revoke(self) -> None:
        """Отзывает удостоверение своего устройства."""
        body = await self._sign_body({})
        await self._request("POST", "/identity/revoke", json=body)

    async def revocations(self) -> list[dict]:
        """Возвращает подписанный список отозванных устройств."""
        data = await self._request("GET", "/identity/revocations")
        signature = data.get("sig")
        if not isinstance(signature, str):
            raise IdentityError("В списке отзывов нет подписи")
        signed = {key: value for key, value in data.items() if key != "sig"}
        try:
            key = Ed25519PublicKey.from_public_bytes(_b64url_decode(self._issuer_key()))
            key.verify(_b64url_decode(signature), canonical_bytes(signed))
        except (InvalidSignature, ValueError, TypeError) as error:
            raise IdentityError("Подпись списка отзывов недействительна") from error
        revoked = data.get("revoked", [])
        return revoked if isinstance(revoked, list) else []

    async def pair_request(self) -> str:
        """Создаёт одноразовый короткий код для связывания этого устройства."""
        body = await self._sign_body({})
        data = await self._request("POST", "/pair/request", json=body)
        code = data.get("code")
        if not isinstance(code, str) or not code:
            raise IdentityError("Сервис не вернул код pairing")
        return code

    async def pair_confirm(self, code: str) -> dict:
        """Подтверждает код другого устройства и возвращает пару и удостоверение."""
        body = await self._sign_body({"code": code})
        data = await self._request("POST", "/pair/confirm", json=body)
        identity = data.get("identity")
        if not isinstance(identity, dict):
            raise IdentityError("В ответе нет удостоверения второго устройства")
        verify_document(identity, self._issuer_key())
        self._state["paired"] = {
            "identity": identity,
            "proof": data.get("proof"),
        }
        self.store.save(self._state)
        return identity

    async def pair_status(self) -> dict:
        """Забирает удостоверение и доказательство связи после подтверждения."""
        body = await self._sign_body({})
        data = await self._request("POST", "/pair/status", json=body)
        identity = data.get("identity")
        if not isinstance(identity, dict):
            raise IdentityError("В ответе нет удостоверения второго устройства")
        verify_document(identity, self._issuer_key())
        self._state["paired"] = {
            "identity": identity,
            "proof": data.get("proof"),
        }
        self.store.save(self._state)
        return identity
