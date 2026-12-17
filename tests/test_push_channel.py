"""Тесты разбора и проверки конверта v4."""

import base64
import json
from datetime import UTC, datetime, timedelta

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from src.core import push_channel
from src.core.push_channel import (
    LINK_PATH,
    EnvelopeError,
    PushChannelEnvelope,
    link_from_route,
    looks_like_link,
    parse_envelope,
    parse_link,
)
from tests.push_data import (
    CERT,
    CERT_SIG,
    ENDPOINT_HOST,
    LINK_HOST,
    PROVIDER_ID,
    ROOT_KEY,
    ROOT_PUBLIC_KEY,
    b64u,
    canonical_bytes,
    ticket,
)


@pytest.fixture(autouse=True)
def embedded_root(monkeypatch):
    """Подменяет вшитый root-ключ тестовым на время каждого теста."""
    monkeypatch.setattr(push_channel, "ROOT_PUBLIC_KEY", ROOT_PUBLIC_KEY)


def make_link(envelope, host=LINK_HOST):
    """Кодирует конверт в каноническую ссылку с параметром d."""
    canonical = json.dumps(envelope, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    encoded = base64.urlsafe_b64encode(canonical.encode()).decode().rstrip("=")
    return f"https://{host}{LINK_PATH}?d={encoded}"


def test_ticket_is_parsed_and_certificate_is_kept():
    """Конверт разбирается, сертификат и обе подписи сохраняются."""
    envelope = parse_envelope(json.dumps(ticket()))
    assert isinstance(envelope, PushChannelEnvelope)
    assert envelope.provider == PROVIDER_ID
    assert envelope.request_id == "req_test_123456789"
    assert envelope.cert == CERT
    assert envelope.cert_sig == CERT_SIG
    assert envelope.endpoint.startswith(f"https://{ENDPOINT_HOST}/")


def test_new_provider_with_own_cert_is_accepted():
    """Новый провайдер с сертификатом, подписанным root, не требует правки кода."""
    other_key = Ed25519PrivateKey.generate()
    other_cert = {
        "provider": "brand_new",
        "kid": "new-1",
        "pub_key": b64u(
            other_key.public_key().public_bytes(
                serialization.Encoding.Raw, serialization.PublicFormat.Raw
            )
        ),
        "expires_at": "2027-12-15T00:00:00Z",
    }
    cert_sig = b64u(ROOT_KEY.sign(canonical_bytes(other_cert)))
    envelope = ticket(provider="brand_new")
    envelope.pop("sig", None)
    envelope["cert"] = other_cert
    envelope["cert_sig"] = cert_sig
    envelope["sig"] = b64u(other_key.sign(canonical_bytes(envelope)))

    parsed = parse_envelope(envelope)
    assert parsed.provider == "brand_new"


def test_tampered_signature_or_cert_is_rejected():
    """Подмена подписи, сертификата или адреса ломает проверку."""
    envelope = ticket()
    with pytest.raises(EnvelopeError, match="конверта недействительна"):
        parse_envelope({**envelope, "sig": "AAAA"})
    with pytest.raises(EnvelopeError, match="сертификата недействительна"):
        parse_envelope({**envelope, "cert_sig": "AAAA"})
    with pytest.raises(EnvelopeError, match="другому провайдеру"):
        parse_envelope({**envelope, "cert": {**CERT, "provider": "other"}})


@pytest.mark.parametrize(
    "changes",
    [
        {"v": 3},
        {"v": 5},
        {"action": "unknown"},
        {"provider": ""},
        {"request_id": ""},
        {"endpoint": "http://journal.mibdev.crazedns.ru/confirm/"},
        {"expires_at": "2020-01-01T00:00:00Z"},
        {"expires_at": (datetime.now(UTC) + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")},
    ],
)
def test_invalid_envelopes_are_rejected(changes):
    """Неверная версия, поля или срок заявки отвергаются."""
    with pytest.raises(EnvelopeError):
        parse_envelope(ticket(**changes))


def test_any_https_endpoint_host_is_allowed():
    """endpoint объявляет провайдер и защищён подписью; whitelist не нужна."""
    envelope = ticket(endpoint="https://other.example.org/confirm/")
    assert parse_envelope(envelope).endpoint.startswith("https://other.example.org/")


def test_link_is_decoded_with_same_checks():
    """Ссылка с d декодируется в тот же конверт и проходит обе проверки."""
    envelope = ticket()
    parsed = parse_link(make_link(envelope))
    assert parsed.request_id == envelope["request_id"]
    assert parsed.provider == PROVIDER_ID


def test_route_link_is_extracted():
    """Маршрут Flet с deep link превращается в ссылку подключения."""
    route = f"{LINK_PATH}?d=abc"
    assert link_from_route(route) == f"https://{LINK_HOST}{LINK_PATH}?d=abc"
    assert link_from_route("/") is None
    assert looks_like_link(route)


def test_invalid_link_is_rejected():
    """Ссылка без корректного d или со старым путём не подходит."""
    with pytest.raises(EnvelopeError):
        parse_link(f"https://{LINK_HOST}{LINK_PATH}?d=!!!")
    with pytest.raises(EnvelopeError):
        parse_link(f"https://{LINK_HOST}{LINK_PATH}")
    with pytest.raises(EnvelopeError):
        parse_link("https://burm-server.com/users/push-channel/link/?d=abc")
