"""Тесты клиента identity-сервиса: подпись, enroll и pairing."""

import asyncio
import base64
import json
from datetime import UTC, datetime

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

import src.core.identity as identity_module
from src.core.identity import (
    IdentityClient,
    IdentityError,
    IdentityRequestError,
    IdentityStore,
    canonical_bytes,
)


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


def sign_document(document: dict, key: Ed25519PrivateKey) -> dict:
    """Подписывает документ каноническим JSON без поля sig."""
    signed = {name: value for name, value in document.items() if name != "sig"}
    return {**document, "sig": b64u(key.sign(canonical_bytes(signed)))}


ROOT = Ed25519PrivateKey.generate()
ISSUER = Ed25519PrivateKey.generate()
DEVICE = Ed25519PrivateKey.generate()
OTHER = Ed25519PrivateKey.generate()

ROOT_KEY = raw_public_key(ROOT)
ISSUER_DOC = sign_document(
    {
        "v": 1,
        "kid": "iss-test",
        "pub_key": raw_public_key(ISSUER),
        "issued_at": "2026-12-15T00:00:00Z",
        "expires_at": "2027-12-15T00:00:00Z",
    },
    ROOT,
)


class FakeDeviceKeys:
    """Заглушка Keystore-сервиса с реальным Ed25519-ключом."""

    def __init__(self, key: Ed25519PrivateKey = DEVICE):
        """Сохраняет ключ для публичного доступа и подписи."""
        self.key = key
        self.public_value = raw_public_key(key)

    async def public_key(self) -> str:
        """Возвращает публичный ключ устройства."""
        return self.public_value

    async def generate(self) -> str:
        """Возвращает тот же ключ: генерация уже выполнена в тесте."""
        return self.public_value

    async def sign(self, data: str) -> str:
        """Подписывает base64url-байты канонического запроса."""
        padded = data + "=" * (-len(data) % 4)
        return b64u(self.key.sign(base64.urlsafe_b64decode(padded)))


def identity_doc(device_id: str, key: Ed25519PrivateKey = DEVICE) -> dict:
    """Собирает удостоверение устройства, подписанное intermediate."""
    return sign_document(
        {
            "v": 1,
            "kind": "device_identity",
            "device_id": device_id,
            "pub_key": raw_public_key(key),
            "issuer_kid": "iss-test",
            "issued_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "expires_at": "2027-12-15T00:00:00Z",
            "nonce": "nonce-1",
        },
        ISSUER,
    )


def make_client(tmp_path, handler, monkeypatch):
    """Создаёт IdentityClient с моковым HTTP-транспортом."""
    monkeypatch.setattr(identity_module, "ROOT_PUBLIC_KEY", ROOT_KEY)
    keys = FakeDeviceKeys()
    store = IdentityStore(tmp_path / "identity.json")
    transport = httpx.MockTransport(handler)
    http = httpx.AsyncClient(transport=transport)
    client = IdentityClient(keys, store, http, base_url="https://identity.test")
    return client, http, keys


def test_enroll_verifies_documents_and_saves_identity(tmp_path, monkeypatch):
    """Enroll проверяет root-подпись intermediate и подпись удостоверения."""
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        """Отдаёт ключи и удостоверение, запоминая запросы."""
        requests.append(request)
        if request.url.path == "/.well-known/identity/keys":
            return httpx.Response(200, json={"root_key": ROOT_KEY, "issuer": ISSUER_DOC})
        if request.url.path == "/identity/enroll":
            body = json.loads(request.content)
            return httpx.Response(200, json={"identity": identity_doc(body["device_id"])})
        return httpx.Response(404)

    client, http, _ = make_client(tmp_path, handler, monkeypatch)
    result = asyncio.run(client.enroll("CODE-123"))

    assert result["kind"] == "device_identity"
    assert client.identity == result
    assert IdentityStore(tmp_path / "identity.json").load()["identity"] == result
    body = json.loads(next(r for r in requests if r.url.path == "/identity/enroll").content)
    assert body["code"] == "CODE-123"
    assert body["device_id"] == client.device_id
    assert "nonce" in body and "timestamp" in body
    asyncio.run(http.aclose())


def test_enroll_rejects_forged_issuer(tmp_path, monkeypatch):
    """Подмена подписи intermediate отклоняется до создания удостоверения."""
    forged = {**ISSUER_DOC, "sig": "AAAA"}

    def handler(request: httpx.Request) -> httpx.Response:
        """Отдаёт подмененный intermediate-документ."""
        return httpx.Response(200, json={"root_key": ROOT_KEY, "issuer": forged})

    client, http, _ = make_client(tmp_path, handler, monkeypatch)
    with pytest.raises(IdentityError, match="недействительна"):
        asyncio.run(client.enroll("CODE"))
    asyncio.run(http.aclose())


def test_device_auth_signature_is_verifiable(tmp_path, monkeypatch):
    """Запросы renew подписаны ключом устройства и проверяются."""
    bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        """Запоминает тело подписанного запроса и отдаёт удостоверение."""
        body = json.loads(request.content)
        bodies.append(body)
        if request.url.path == "/identity/renew":
            return httpx.Response(200, json={"identity": identity_doc(client.device_id)})
        return httpx.Response(404)

    client, http, keys = make_client(tmp_path, handler, monkeypatch)
    client._state["issuer"] = ISSUER_DOC
    asyncio.run(client.renew())

    body = bodies[-1]
    signed = {name: value for name, value in body.items() if name != "sig"}
    padded = body["sig"] + "=" * (-len(body["sig"]) % 4)
    key = Ed25519PublicKey.from_public_bytes(base64.urlsafe_b64decode(keys.public_value + "=="))
    key.verify(base64.urlsafe_b64decode(padded), canonical_bytes(signed))
    asyncio.run(http.aclose())


def test_pair_status_uses_post_and_verifies_identity(tmp_path, monkeypatch):
    """Pair/status отправляется POST и проверяет удостоверение второго устройства."""
    methods: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        """Отдаёт удостоверение второго устройства."""
        methods.append(request.method)
        return httpx.Response(
            200,
            json={
                "identity": identity_doc("dev_other", OTHER),
                "proof": {"ok": True},
            },
        )

    client, http, _ = make_client(tmp_path, handler, monkeypatch)
    client._state["issuer"] = ISSUER_DOC
    result = asyncio.run(client.pair_status())

    assert methods == ["POST"]
    assert result["device_id"] == "dev_other"
    assert client._state["paired"]["identity"] == result
    asyncio.run(http.aclose())


def test_confirm_channel_verifies_signed_response(tmp_path, monkeypatch):
    """Confirm проверяет подпись ответа провайдера и возвращает topic/sender."""
    import src.core.push_channel as push_channel
    from tests.push_data import (
        PROVIDER_KEY,
        b64u,
        canonical_bytes,
        ticket,
    )
    from tests.push_data import (
        ROOT_PUBLIC_KEY as TEST_ROOT,
    )

    monkeypatch.setattr(push_channel, "ROOT_PUBLIC_KEY", TEST_ROOT)
    envelope = push_channel.parse_envelope(ticket())
    bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        """Проверяет proof и отдаёт подписанный ответ провайдера."""
        body = json.loads(request.content)
        bodies.append(body)
        response = {
            "v": 1,
            "provider": envelope.provider,
            "push_topic": "dj_1",
            "sender": "Daily Journal",
            "request_id": envelope.request_id,
            "issued_at": "2026-12-15T18:09:31Z",
        }
        response["sig"] = b64u(PROVIDER_KEY.sign(canonical_bytes(response)))
        return httpx.Response(200, json=response)

    client, http, keys = make_client(tmp_path, handler, monkeypatch)
    client._state["identity"] = identity_doc(client.device_id)
    result = asyncio.run(client.confirm_channel(envelope))

    assert result == {
        "provider": envelope.provider,
        "push_topic": "dj_1",
        "sender": "Daily Journal",
    }
    body = bodies[0]
    assert body["request_id"] == envelope.request_id
    assert body["identity"] == client.identity
    signed = {name: value for name, value in body.items() if name != "sig"}
    padded = body["sig"] + "=" * (-len(body["sig"]) % 4)
    key = Ed25519PublicKey.from_public_bytes(
        base64.urlsafe_b64decode(keys.public_value + "==")
    )
    key.verify(base64.urlsafe_b64decode(padded), canonical_bytes(signed))
    asyncio.run(http.aclose())


def test_confirm_channel_keeps_structured_error(tmp_path, monkeypatch):
    """Ошибка 403 сохраняет код и текст и не повторяется."""
    import src.core.push_channel as push_channel
    from tests.push_data import ROOT_PUBLIC_KEY as TEST_ROOT
    from tests.push_data import ticket

    monkeypatch.setattr(push_channel, "ROOT_PUBLIC_KEY", TEST_ROOT)
    envelope = push_channel.parse_envelope(ticket())
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        """Возвращает структурированную ошибку провайдера."""
        requests.append(request)
        return httpx.Response(
            403,
            json={"error": "device_not_allowed", "detail": "Устройство не доверенное"},
        )

    client, http, _ = make_client(tmp_path, handler, monkeypatch)
    client._state["identity"] = identity_doc(client.device_id)

    with pytest.raises(IdentityRequestError) as raised:
        asyncio.run(client.confirm_channel(envelope))

    assert raised.value.code == "device_not_allowed"
    assert raised.value.detail == "Устройство не доверенное"
    assert raised.value.status == 403
    assert str(raised.value) == "Устройство не доверенное"
    assert len(requests) == 1
    asyncio.run(http.aclose())


def test_confirm_channel_retries_429(tmp_path, monkeypatch):
    """На 429 запрос повторяется и второй ответ принимается."""
    import src.core.push_channel as push_channel
    from tests.push_data import (
        PROVIDER_KEY,
        b64u,
        canonical_bytes,
        ticket,
    )
    from tests.push_data import (
        ROOT_PUBLIC_KEY as TEST_ROOT,
    )

    monkeypatch.setattr(push_channel, "ROOT_PUBLIC_KEY", TEST_ROOT)
    envelope = push_channel.parse_envelope(ticket())
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        """Первый ответ — 429, второй — подписанное подтверждение."""
        requests.append(request)
        if len(requests) == 1:
            return httpx.Response(429, json={"error": "throttled", "detail": "лимит"})
        response = {
            "v": 1,
            "provider": envelope.provider,
            "push_topic": "dj_retried",
            "sender": "Daily Journal",
            "request_id": envelope.request_id,
            "issued_at": "2026-12-15T18:09:31Z",
        }
        response["sig"] = b64u(PROVIDER_KEY.sign(canonical_bytes(response)))
        return httpx.Response(200, json=response)

    client, http, _ = make_client(tmp_path, handler, monkeypatch)
    client._state["identity"] = identity_doc(client.device_id)
    result = asyncio.run(client.confirm_channel(envelope))

    assert result["push_topic"] == "dj_retried"
    assert len(requests) == 2
    asyncio.run(http.aclose())


def test_enroll_by_build_key_is_automatic(tmp_path, monkeypatch):
    """Первый запуск регистрирует устройство по ключу сборки без кода."""
    build_private = Ed25519PrivateKey.generate()
    build_private_b64 = b64u(
        build_private.private_bytes(
            serialization.Encoding.Raw,
            serialization.PrivateFormat.Raw,
            serialization.NoEncryption(),
        )
    )
    build_public_b64 = raw_public_key(build_private)
    monkeypatch.setattr(identity_module, "BUILD_KEY_ID", "mg-build-test")
    monkeypatch.setattr(identity_module, "BUILD_PRIVATE_KEY_B64", build_private_b64)

    bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        """Отдаёт удостоверение, проверяя подпись ключом сборки."""
        body = json.loads(request.content)
        bodies.append(body)
        signed = {name: value for name, value in body.items() if name != "sig"}
        public = Ed25519PublicKey.from_public_bytes(
            base64.urlsafe_b64decode(build_public_b64 + "==")
        )
        padded = body["sig"] + "=" * (-len(body["sig"]) % 4)
        public.verify(base64.urlsafe_b64decode(padded), canonical_bytes(signed))
        return httpx.Response(
            200,
            json={"identity": identity_doc(body["device_id"]), "issuer": ISSUER_DOC},
        )

    client, http, _ = make_client(tmp_path, handler, monkeypatch)
    asyncio.run(client.ensure_identity())

    assert client.identity is not None
    assert bodies[0]["kid"] == "mg-build-test"
    assert bodies[0]["device_id"] == client.device_id
    assert client.identity["device_id"] == client.device_id
    assert IdentityStore(tmp_path / "identity.json").load()["identity"] == client.identity
    asyncio.run(http.aclose())


def test_revocations_are_verified(tmp_path, monkeypatch):
    """Список отзывов проверяется подписью intermediate."""
    doc = sign_document(
        {"v": 1, "revoked": [{"device_id": "dev_bad", "revoked_at": "2026-12-15T00:00:00Z"}]},
        ISSUER,
    )

    def handler(request: httpx.Request) -> httpx.Response:
        """Отдаёт подписанный список отзывов."""
        return httpx.Response(200, json=doc)

    client, http, _ = make_client(tmp_path, handler, monkeypatch)
    client._state["issuer"] = ISSUER_DOC
    revoked = asyncio.run(client.revocations())
    assert revoked[0]["device_id"] == "dev_bad"
    asyncio.run(http.aclose())
