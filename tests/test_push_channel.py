"""Тесты проверки универсального конверта v:2 и ссылки подключения."""

import base64
import json
from datetime import UTC, datetime, timedelta

import pytest

from src.core.push_channel import (
    LINK_PATH,
    EnvelopeError,
    PushChannelEnvelope,
    link_from_route,
    looks_like_link,
    parse_envelope,
    parse_link,
)
from src.core.push_providers import ProviderRegistry
from tests.signing import (
    ENDPOINT,
    ENDPOINT_HOST,
    LINK_HOST,
    PROVIDER_ID,
    PROVIDER_SENDER,
    install_verifier,
    sign_envelope,
)

install_verifier()


def make_envelope(**changes):
    """Возвращает валидный конверт v:2 с возможными правками."""
    payload = {
        "code": "djact_secret_code",
        "expires_at": None,
        "sender": PROVIDER_SENDER,
    }
    payload.update(changes.pop("payload", {}))
    envelope = {
        "v": 2,
        "action": "push_channel_confirm",
        "provider": PROVIDER_ID,
        "endpoint": ENDPOINT,
        "payload": payload,
    }
    envelope.update(changes)
    return sign_envelope(envelope)


def make_link(envelope, host=LINK_HOST):
    """Кодирует конверт в каноническую ссылку с параметром d."""
    canonical = json.dumps(envelope, sort_keys=True, separators=(",", ":"))
    encoded = base64.urlsafe_b64encode(canonical.encode()).decode().rstrip("=")
    return f"https://{host}{LINK_PATH}?d={encoded}"


def test_qr_envelope_is_parsed_and_provider_is_kept():
    """QR разбирается, а провайдер и код попадают в модель."""
    envelope = parse_envelope(json.dumps(make_envelope()))
    assert isinstance(envelope, PushChannelEnvelope)
    assert envelope.provider == PROVIDER_ID
    assert envelope.sender == PROVIDER_SENDER
    assert envelope.code == "djact_secret_code"
    assert envelope.endpoint.startswith(f"https://{ENDPOINT_HOST}/")


def test_unknown_payload_fields_are_ignored():
    """Поля старого веб-профиля не влияют на проверку конверта."""
    envelope = make_envelope(
        payload={
            "wait_endpoint": "https://attacker.example/status/",
            "wait_until": "2020-01-01T00:00:00+00:00",
            "poll_interval_ms": 2500,
        }
    )
    assert parse_envelope(envelope).code == "djact_secret_code"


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
        {"v": 1},
        {"v": 3},
        {"action": "unknown"},
        {"provider": ""},
        {"provider": "unknown_provider"},
        {"endpoint": "http://journal.mibdev.crazedns.ru/confirm/"},
        {"endpoint": "https://attacker.example/confirm/"},
        {"payload": {"code": ""}},
        {"payload": {"sender": ""}},
        {"payload": {"sender": "x" * 31}},
        {"payload": {"sender": "Other App"}},
    ],
)
def test_invalid_envelopes_are_rejected(changes):
    """Старая версия, неизвестный провайдер, домен и поля отвергаются."""
    with pytest.raises(EnvelopeError):
        parse_envelope(make_envelope(**changes))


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
    assert parsed.provider == PROVIDER_ID


def test_route_link_is_extracted():
    """Маршрут Flet с deep link превращается в ссылку подключения."""
    route = f"{LINK_PATH}?d=abc"
    assert link_from_route(route) == f"https://{LINK_HOST}{LINK_PATH}?d=abc"
    assert link_from_route("/") is None
    assert looks_like_link(route)


def test_link_with_other_host_is_accepted():
    """Хост ссылки не проверяется по реестру — важен только конверт."""
    parsed = parse_link(make_link(make_envelope(), host="other.example.org"))
    assert parsed.provider == PROVIDER_ID


def test_invalid_link_is_rejected():
    """Ссылка без корректного d или со старым путём не подходит."""
    with pytest.raises(EnvelopeError):
        parse_link(f"https://other.example{LINK_PATH}?d=abc".replace("?d=abc", "?d=!!!"))
    with pytest.raises(EnvelopeError):
        parse_link(f"https://{LINK_HOST}{LINK_PATH}")
    with pytest.raises(EnvelopeError):
        parse_link("https://burm-server.com/users/push-channel/link/?d=abc")


def test_empty_registry_is_allowed_and_rejects_connection():
    """Пустой реестр не ломает запуск, но не разрешает подключение."""
    empty = ProviderRegistry({"providers": {}}, require_signature=False)
    assert empty.provider_ids() == ()
    with pytest.raises(EnvelopeError, match="Неизвестный провайдер"):
        parse_envelope(make_envelope(), registry=empty)
