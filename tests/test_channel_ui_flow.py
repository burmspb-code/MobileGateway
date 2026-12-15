"""Тесты связки UI карточки уведомлений с сервисом push-каналов."""

import asyncio
import base64
import json

import httpx

from src.core.channel_store import ChannelStore
from src.core.push_channels import ChannelService
from src.core.qr_scanner import QrDetectedEvent
from src.ui.app_shell import AppShell
from tests.signing import (
    ENDPOINT,
    LINK_HOST,
    PROVIDER_ID,
    PROVIDER_SENDER,
    install_verifier,
    sign_envelope,
)

install_verifier()


class _Page:
    """Минимальная страница Flet с диалогами для теста сканера."""

    def __init__(self):
        """Создаёт страницу со списком открытых диалогов."""
        self.appbar = None
        self.services = []
        self.dialogs: list = []

    def update(self):
        """Пустое обновление страницы."""
        return None

    def run_task(self, coroutine, *args):
        """Выполняет задачу в тесте без работающего event loop."""
        asyncio.run(coroutine(*args))

    def show_dialog(self, dialog):
        """Запоминает открытый диалог."""
        self.dialogs.append(dialog)

    def pop_dialog(self):
        """Закрывает последний диалог."""
        return self.dialogs.pop() if self.dialogs else None


class _Push:
    """Заглушка RuStore SDK для проверки подписок."""

    def __init__(self):
        """Создаёт пустые списки вызовов SDK."""
        self.subscribed: list[str] = []

    async def subscribe_topic(self, topic: str) -> None:
        """Записывает подписку на топик."""
        self.subscribed.append(topic)

    async def unsubscribe_topic(self, topic: str) -> None:
        """Записывает отписку от топика."""
        self.subscribed.remove(topic)


def make_envelope():
    """Возвращает валидный QR-конверт контракта."""
    return sign_envelope(
        {
            "v": 2,
            "action": "push_channel_confirm",
            "provider": PROVIDER_ID,
            "endpoint": ENDPOINT,
            "payload": {
                "code": "djact_test",
                "expires_at": None,
                "sender": PROVIDER_SENDER,
            },
        }
    )


def make_link(envelope):
    """Кодирует конверт в ссылку с параметром d."""
    canonical = json.dumps(envelope, sort_keys=True, separators=(",", ":"))
    encoded = base64.urlsafe_b64encode(canonical.encode()).decode().rstrip("=")
    return f"https://{LINK_HOST}/app/push/link/?d={encoded}"


def make_shell(tmp_path):
    """Собирает AppShell с сервисом каналов на моковом HTTP-клиенте."""
    page = _Page()
    push = _Push()
    store = ChannelStore(tmp_path / "channels.json")

    def handler(request):
        """Возвращает успешный ответ confirm."""
        return httpx.Response(
            200,
            json={
                "detail": "Канал подтверждён.",
                "push_topic": "dj_1",
                "sender": "Daily Journal",
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    holder: list = []

    def emit_channels(channels):
        """Передаёт список каналов в карточку уведомлений."""
        if holder:
            holder[0].set_push_channels(channels)

    service = ChannelService(
        push,
        store,
        client=client,
        on_channels=emit_channels,
    )
    shell = AppShell(page, channel_service=service)
    holder.append(shell)
    return page, shell, service


def test_qr_detection_connects_channel(tmp_path):
    """Распознанный QR подтверждает канал и красит индикатор в зелёный."""
    page, shell, service = make_shell(tmp_path)
    shell.open_qr_scanner()
    assert len(page.dialogs) == 1

    asyncio.run(
        shell._on_qr_detected(
            QrDetectedEvent(
                name="detected", control=None, raw=json.dumps(make_envelope())
            )
        )
    )

    assert page.dialogs == []
    assert service.store.channels()[0].sender == "Daily Journal"
    view = shell.home_view.notifications_view
    assert view.channel_dot.bgcolor.value == "green500"
    assert len(view.channels_list.controls) == 1
    assert PROVIDER_ID in view.channels_list.controls[0].content


def test_no_debug_diagnostics_after_connect(tmp_path):
    """После подключения в карточке нет журнала, токена и копирования логов."""
    _, shell, _ = make_shell(tmp_path)
    asyncio.run(
        shell._on_qr_detected(
            QrDetectedEvent(
                name="detected", control=None, raw=json.dumps(make_envelope())
            )
        )
    )
    view = shell.home_view.notifications_view
    assert not hasattr(view, "statuses")
    assert not hasattr(view, "token_text")
    assert not hasattr(shell, "clipboard")
    assert view.subscribe_button.content == "Подписаться"
    assert view.qr_button.content == "По QR-коду"
    assert view.link_mode_button.content == "По ссылке"


def test_app_button_opens_history_and_unsubscribe(tmp_path):
    """Кнопка приложения раскрывает уведомления и кнопку «Отписаться»."""
    _, shell, service = make_shell(tmp_path)
    asyncio.run(shell.handle_channel_link(make_link(make_envelope())))
    view = shell.home_view.notifications_view
    assert not view.unsubscribe_button.visible

    view.channels_list.controls[0].on_click(None)
    assert view.unsubscribe_button.visible
    assert "Уведомления: Daily Journal" in view.messages_list.controls[0].value

    view.unsubscribe_button.on_click(None)
    assert service.store.channels() == []
    assert not view.unsubscribe_button.visible


def test_link_uses_same_confirm_handler(tmp_path):
    """Ссылка с d проходит через тот же обработчик, что и QR."""
    _, shell, service = make_shell(tmp_path)
    asyncio.run(shell.handle_channel_link(make_link(make_envelope())))
    assert service.store.channels()[0].topic == "dj_1"


def test_link_button_connects_channel(tmp_path):
    """Ссылка, вставленная в поле под кнопкой QR, подключает канал."""
    _, shell, service = make_shell(tmp_path)
    view = shell.home_view.notifications_view
    view.subscribe_button.on_click(None)
    view.link_mode_button.on_click(None)
    view.link_field.value = make_link(make_envelope())
    view.link_button.on_click(None)
    assert service.store.channels()[0].topic == "dj_1"


def test_empty_link_shows_error(tmp_path):
    """Пустое поле не отправляет запрос и показывает ошибку."""
    _, shell, service = make_shell(tmp_path)
    view = shell.home_view.notifications_view
    view.subscribe_button.on_click(None)
    view.link_mode_button.on_click(None)
    view.link_button.on_click(None)
    assert service.store.channels() == []
    assert "Вставьте ссылку подключения" in view.error_text.value


def test_invalid_link_shows_error(tmp_path):
    """Невалидная ссылка не создаёт канал и показывает ошибку пользователю."""
    _, shell, service = make_shell(tmp_path)
    asyncio.run(shell.handle_channel_link("https://example.com/other"))
    assert service.store.channels() == []
    assert "Некорректная ссылка подключения" in shell.home_view.notifications_view.error_text.value


def test_invalid_qr_shows_error(tmp_path):
    """Неверный QR не создаёт канал и показывает ошибку пользователю."""
    _, shell, service = make_shell(tmp_path)
    asyncio.run(shell._on_qr_detected(QrDetectedEvent(name="detected", control=None, raw="not json")))
    assert service.store.channels() == []
    assert "Ошибка" in shell.home_view.notifications_view.error_text.value
