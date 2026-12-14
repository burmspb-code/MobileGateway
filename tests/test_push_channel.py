"""Тесты проверки QR-конверта и ссылки подключения push-канала."""

import base64
import json
from datetime import UTC, datetime, timedelta

import pytest

from src.core.push_channel import (
    EnvelopeError,
    PushChannelEnvelope,
    link_from_route,
    looks_like_link,
    parse_envelope,
    parse_link,
)
from tests.signing import install_verifier, sign_envelope

install_verifier()


def make_envelope(**changes):
    """Возвращает валидный конверт контракта с возможными правками."""
    payload = {
        "code": "djact_secret_code",
        "expires_at": None,
        "sender": "Daily Journal",
        # Поля веб-профиля: должны полностью игнорироваться приложением.
        "wait_endpoint": "https://attacker.example/status/",
        "wait_until": "2020-01-01T00:00:00+00:00",
        "poll_interval_ms": 2500,
    }
    payload.update(changes.pop("payload", {}))
    envelope = {
        "v": 1,
        "action": "push_channel_confirm",
        "endpoint": "https://194.58.223.7/users/api/v1/push-channel/confirm/",
        "payload": payload,
    }
    envelope.update(changes)
    return sign_envelope(envelope)


def make_link(envelope, host="burm-server.com"):
    """Кодирует конверт в каноническую ссылку с параметром d."""
    canonical = json.dumps(envelope, sort_keys=True, separators=(",", ":"))
    encoded = base64.urlsafe_b64encode(canonical.encode()).decode().rstrip("=")
    return f"https://{host}/users/push-channel/link/?d={encoded}"


def test_qr_envelope_is_parsed_and_web_fields_are_ignored():
    """QR разбирается, а поля wait_* не влияют на проверку срока."""
    envelope = parse_envelope(json.dumps(make_envelope()))
    assert isinstance(envelope, PushChannelEnvelope)
    assert envelope.sender == "Daily Journal"
    assert envelope.code == "djact_secret_code"
    assert envelope.endpoint.startswith("https://194.58.223.7/")


def test_unsigned_or_tampered_envelope_is_rejected():
    """Без подписи, с испорченной подписью или чужим kid конверт не проходит."""
    envelope = make_envelope()
    unsigned = {key: value for key, value in envelope.items() if key != "sig"}
    with pytest.raises(EnvelopeError, match="нет подписи"):
        parse_envelope(unsigned)

    tampered = {**envelope, "sig": "AAAA"}
    with pytest.raises(EnvelopeError, match="недействительна"):
        parse_envelope(tampered)

    with pytest.raises(EnvelopeError, match="Неизвестный идентификатор"):
        parse_envelope({**envelope, "kid": "other"})


def test_activation_code_is_not_exposed_in_repr():
    """Код активации не должен попадать в логи через repr конверта."""
    envelope = parse_envelope(make_envelope())
    assert "djact_secret_code" not in repr(envelope)


@pytest.mark.parametrize(
    "changes",
    [
        {"v": 2},
        {"action": "unknown"},
        {"endpoint": "http://194.58.223.7/confirm/"},
        {"payload": {"code": ""}},
        {"payload": {"sender": ""}},
        {"payload": {"sender": "x" * 31}},
    ],
)
def test_invalid_envelopes_are_rejected(changes):
    """Неверная версия, действие, хост или поля отвергаются."""
    with pytest.raises(EnvelopeError):
        parse_envelope(make_envelope(**changes))


@pytest.mark.parametrize(
    "host",
    [
        "journal.mibdev.crazedns.ru",
        "burm-server.com",
        "example.org",
        "194.58.223.7",
    ],
)
def test_any_https_endpoint_host_is_allowed(host):
    """По решению пользователя принимается любой HTTPS-хост из QR."""
    envelope = make_envelope(
        endpoint=f"https://{host}/users/api/v1/push-channel/confirm/"
    )
    assert parse_envelope(envelope).endpoint.startswith(f"https://{host}/")


def test_expired_envelope_is_rejected():
    """Истёкший expires_at требует нового QR, wait_until не считается сроком."""
    expired = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
    with pytest.raises(EnvelopeError, match="истёк"):
        parse_envelope(make_envelope(payload={"expires_at": expired}))


def test_link_is_decoded_with_same_checks():
    """Ссылка с d декодируется в тот же конверт и проходит те же проверки."""
    envelope = make_envelope()
    parsed = parse_link(make_link(envelope))
    assert parsed.code == envelope["payload"]["code"]
    assert parsed.sender == "Daily Journal"


def test_route_link_is_extracted():
    """Маршрут Flet с deep link превращается в ссылку подключения."""
    route = "/users/push-channel/link/?d=abc"
    assert link_from_route(route) == (
        "https://burm-server.com/users/push-channel/link/?d=abc"
    )
    assert link_from_route("/") is None
    assert looks_like_link(route)


def test_link_with_any_https_host_is_accepted():
    """Ссылка подключения не привязана к одному хосту."""
    parsed = parse_link(make_link(make_envelope(), host="journal.mibdev.crazedns.ru"))
    assert parsed.sender == "Daily Journal"


def test_invalid_link_is_rejected():
    """Ссылка без корректного d или с неверным путём не подходит."""
    with pytest.raises(EnvelopeError):
        parse_link("https://attacker.example/users/push-channel/link/?d=abc")
    with pytest.raises(EnvelopeError):
        parse_link("https://burm-server.com/users/push-channel/link/")
    with pytest.raises(EnvelopeError):
        parse_link("https://burm-server.com/users/push-channel/link/?d=!!!")
