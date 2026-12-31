"""Тесты рабочего окна камеры."""

import asyncio
import inspect
import struct
from unittest.mock import AsyncMock

import flet as ft

from src.core.api_client import LiveStreamUnavailableError
from src.ui.views.camera_view import CameraView


class _Picker:
    """Имитация системного диалога сохранения файла."""

    def __init__(self, path: str = "/downloads/media"):
        """Запоминает возвращаемый путь и параметры вызовов."""
        self.path = path
        self.calls: list[dict] = []

    async def save_file(self, **kwargs) -> str:
        """Фиксирует параметры и возвращает путь сохранённого файла."""
        self.calls.append(kwargs)
        return self.path


def _mp4_clip_bytes() -> bytes:
    """Собирает минимальный MP4 с параметрами клипа для теста UI."""
    def box(kind: str, payload: bytes) -> bytes:
        """Создаёт MP4-бокс с заданным типом."""
        return struct.pack(">I", len(payload) + 8) + kind.encode("ascii") + payload

    mvhd = box(
        "mvhd",
        b"\x00\x00\x00\x00" + b"\x00" * 8
        + struct.pack(">II", 1000, 12500) + b"\x00" * 80,
    )
    visual = box(
        "hvc1", b"\x00" * 24 + struct.pack(">HH", 1280, 720) + b"\x00" * 70
    )
    stsd = box("stsd", b"\x00" * 4 + struct.pack(">I", 1) + visual)
    trak = box("trak", box("mdia", box("minf", box("stbl", stsd))))
    return box("moov", mvhd + trak)


def _view(
    status: dict,
    events: list,
    control_result: dict,
    live_url: str = "http://x/live.m3u8",
    expires_in: int = 600,
    quality: str = "main",
    playlist: str = "",
    snapshot_bytes: bytes = b"snapshot",
    clip_bytes: bytes = b"clip",
    picker=None,
):
    """Создаёт окно камеры с предсказуемыми ответами API."""
    return CameraView(
        on_status=AsyncMock(return_value=status),
        on_events=AsyncMock(return_value=events),
        on_control=AsyncMock(return_value=control_result),
        on_live=AsyncMock(
            return_value={
                "url": live_url,
                "expires_in": expires_in,
                "quality": quality,
                "playlist": playlist,
            }
        ),
        on_snapshot=AsyncMock(return_value="http://x/snapshot.jpg"),
        on_clip=AsyncMock(return_value="http://x/clip.mp4"),
        on_save_snapshot=AsyncMock(return_value=snapshot_bytes),
        on_save_clip=AsyncMock(return_value=clip_bytes),
        file_picker=picker or _Picker(),
    )


def test_camera_view_shows_status_events_and_toggles_arm():
    """Окно показывает статус, события и переключает профиль одной кнопкой."""
    view = _view(
        {
            "profile": "armed",
            "camera_online": True,
            "camera_fps": 12.5,
            "connection_quality": "good",
            "detection_enabled": True,
            "reconnects_last_hour": 1,
            "review_queue_bytes": 0,
            "server_time": "2026-12-06T12:00:00+03:00",
        },
        [
            {
                "id": "event-1",
                "time": 1796025539.0,
                "label": "person",
                "score": 0.75,
                "has_snapshot": True,
                "has_clip": True,
            }
        ],
        {"profile": "disarmed", "ok": True},
    )

    asyncio.run(view._show_status())
    assert "Профиль: armed" in view.result_text.value
    assert "онлайн" in view.result_text.value
    assert view.arm_button.icon == ft.Icons.LOCK

    asyncio.run(view._show_events())
    assert "Событий загружено: 1" in view.result_text.value
    assert len(view.events_list.controls) == 1

    asyncio.run(view._toggle_arm())
    assert "Профиль 'disarmed' установлен: успешно" in view.result_text.value
    assert view.arm_button.icon == ft.Icons.LOCK_OPEN
    view.on_control.assert_awaited_once_with("disarmed")


def test_camera_view_handles_empty_events_and_errors():
    """Пустой список и ошибка API выводятся без падения окна."""
    view = _view({}, [], {})
    asyncio.run(view._show_events())
    assert "Событий нет" in view.events_list.controls[0].value

    view.on_status = AsyncMock(side_effect=RuntimeError("нет сети"))
    asyncio.run(view._show_status())
    assert "Ошибка получения статуса" in view.result_text.value
    assert view.camera_indicator.bgcolor == ft.Colors.ORANGE_400

    view.on_live = AsyncMock(side_effect=RuntimeError("нет потока"))
    asyncio.run(view._show_live())
    assert "Ошибка открытия видео" in view.result_text.value
    assert view.camera_indicator.bgcolor == ft.Colors.ORANGE_400


def test_camera_buttons_use_same_filled_style_and_new_labels():
    """Все кнопки действий имеют такой же фон, как «Статус»."""
    view = _view({}, [], {})
    rows = [control for control in view.controls if isinstance(control, ft.Row)]
    buttons = [
        control
        for row in rows
        for control in row.controls
        if isinstance(control, ft.FilledButton)
    ]

    assert [button.content for button in buttons] == [
        "Статус",
        "События",
        "Охрана",
        "Просмотр видео",
    ]
    assert all(isinstance(button, ft.FilledButton) for button in buttons)
    assert all(button.bgcolor is None for button in buttons)
    assert all(inspect.iscoroutinefunction(button.on_click) for button in buttons)

    card = view.controls[-1]
    assert card.bgcolor == ft.Colors.TEAL_200
    clear_button = card.content.content.controls[0].controls[1]
    assert clear_button.content == "Очистить"
    assert clear_button.tooltip == "Очистить вывод"
    assert clear_button.disabled
    assert clear_button.bgcolor == ft.Colors.GREY_400

    view._set_result("Есть состояние")
    assert not clear_button.disabled
    assert clear_button.bgcolor == ft.Colors.RED_700


def test_live_opens_video():
    """Кнопка видео получает live-токен и показывает плеер."""
    view = _view({}, [], {}, live_url="http://example.test/live.m3u8?token=x")

    asyncio.run(view._show_live())

    assert view.video_container.visible
    assert view.video.playlist[0].resource == "http://example.test/live.m3u8?token=x"
    assert view.stream_info_above.value == "Основной поток"
    assert view.stream_info_overlay_text.value == "Основной поток"


def test_refresh_indicator_reads_status_without_changing_result():
    """Обновление индикатора не меняет текст результата и показывает ошибку."""
    view = _view({"camera_online": True}, [], {})
    before = view.result_text.value

    asyncio.run(view.refresh_indicator())

    assert view.camera_indicator.bgcolor == ft.Colors.GREEN_500
    assert view.result_text.value == before

    view.on_status = AsyncMock(side_effect=RuntimeError("нет связи"))
    asyncio.run(view.refresh_indicator())

    assert view.camera_indicator.bgcolor == ft.Colors.ORANGE_400
    assert view.camera_indicator.tooltip == "Нет доступа к камере"
    assert view.result_text.value == before


def test_refresh_indicator_restores_armed_lock():
    """При входе в окно замок отражает профиль armed из статуса."""
    view = _view({"camera_online": True, "profile": "armed"}, [], {})
    assert view.arm_button.icon == ft.Icons.LOCK_OPEN

    asyncio.run(view.refresh_indicator())

    assert view.arm_button.icon == ft.Icons.LOCK
    assert view.arm_button.tooltip == "Снять с охраны"
    assert view._armed is True


def test_live_refresh_reopens_stream():
    """По истечении задержки поток открывается заново с новым токеном."""
    view = _view({}, [], {})
    asyncio.run(view._show_live())
    view.on_live.reset_mock()

    asyncio.run(view._refresh_live(0))

    assert view.on_live.await_count == 1
    assert view.video_container.visible


def test_stop_live_cancels_refresh_and_clears_player():
    """Остановка live отменяет обновление токена, плеер и параметры потока."""
    view = _view({}, [], {})
    view._parent = lambda: ft.Column()

    async def scenario():
        """Открывает поток и останавливает его до истечения токена."""
        await view._show_live()
        task = view._live_refresh_task
        assert task is not None
        view.stop_live()
        await asyncio.sleep(0)
        assert task.cancelled()

    asyncio.run(scenario())

    assert not view._live_active
    assert view.video.playlist == []
    assert not view.video_container.visible
    assert view.stream_info_above.value == ""


def test_live_message_shows_stream_parameters():
    """Над видео выводятся поток, FPS, RTSP, разрешение, битрейт и кодек."""
    view = _view(
        {"camera_online": True, "camera_fps": 5.0, "connection_quality": "excellent"},
        [],
        {},
        live_url="http://x/sub.m3u8?token=x",
        quality="sub",
        playlist=(
            "#EXTM3U\n#EXT-X-STREAM-INF:RESOLUTION=1920x1080,"
            'BANDWIDTH=192000,CODECS="hvc1.1.6.L153.B0"\n'
        ),
    )

    asyncio.run(view._show_live())

    message = view.stream_info_above.value
    assert message.startswith("Экономный поток")
    assert "FPS: 5.0" in message
    assert "качество RTSP: excellent" in message
    assert "разрешение: 1920x1080" in message
    assert "192 кбит/с" in message
    assert "HEVC" in message
    assert "токен" not in message


def test_live_message_uses_info_from_live_endpoint():
    """Параметры потока берутся из ответа /live/info, а не из плейлиста."""
    view = _view(
        {"camera_online": True, "camera_fps": 5.0, "connection_quality": "excellent"},
        [],
        {},
    )
    view.on_live = AsyncMock(
        return_value={
            "url": "http://x/live/hls/playlist.m3u8?id=07&token=hls",
            "expires_in": 300,
            "quality": "main",
            "playlist": "",
            "codec": "hvc1.1.6.L153.B0",
            "bitrate_bps": 192000,
            "width": 1280,
            "height": 720,
        }
    )

    asyncio.run(view._show_live())

    message = view.stream_info_above.value
    assert "разрешение: 1280x720" in message
    assert "192 кбит/с" in message
    assert "HEVC" in message
    assert view.video.playlist[0].resource.endswith("id=07&token=hls")


def test_live_unavailable_schedules_retry_without_player():
    """При 503 плеер не открывается, а повтор запланирован через 2 секунды."""
    view = _view({}, [], {})
    scheduled: list[int] = []
    view._schedule_live_refresh = lambda delay, quality="main": scheduled.append(delay)
    view.on_live = AsyncMock(
        side_effect=LiveStreamUnavailableError("Поток камеры недоступен.")
    )

    asyncio.run(view._show_live())

    assert not view.video_container.visible
    assert "Повторим через 2 секунды" in view.result_text.value
    assert view._live_retrying
    assert scheduled == [2]
    view._cancel_live_refresh()


def test_stream_info_checkbox_shows_params_only_when_checked():
    """Параметры видео скрыты до включения галочки и показываются поверх плеера."""
    view = _view({}, [], {})
    asyncio.run(view._show_live())

    assert view.stream_info_checkbox.label == "Параметры видео"
    assert not view.stream_info_checkbox.value
    assert not view.stream_info_above.visible
    assert not view.stream_info_overlay.visible

    view.stream_info_checkbox.value = True
    view._toggle_stream_info()

    assert not view.stream_info_above.visible
    assert view.stream_info_overlay.visible
    assert view.stream_info_overlay.content.value == view.stream_info_above.value

    view.stream_info_checkbox.value = False
    view._toggle_stream_info()

    assert not view.stream_info_above.visible
    assert not view.stream_info_overlay.visible


def test_stream_overlay_occupies_only_top_corner():
    """Оверлей имеет фиксированную ширину и не закрывает весь плеер."""
    view = _view({}, [], {})

    assert view.stream_info_overlay.width == 260
    assert view.stream_info_overlay.align == ft.Alignment.TOP_LEFT


def test_camera_indicator_shows_online_and_offline():
    """Индикатор отражает онлайн и оффлайн статус камеры."""
    view = _view({"profile": "armed", "camera_online": True}, [], {})

    asyncio.run(view._show_status())
    assert view.camera_indicator.bgcolor == ft.Colors.GREEN_500
    assert view.camera_indicator.tooltip == "Камера онлайн"

    view.on_status = AsyncMock(return_value={"profile": "armed", "camera_online": False})
    asyncio.run(view._show_status())
    assert view.camera_indicator.bgcolor == ft.Colors.RED_500
    assert view.camera_indicator.tooltip == "Камера оффлайн"


def test_live_blocked_when_camera_offline():
    """При оффлайн камере live не открывается и показывается причина."""
    view = _view({"camera_online": False}, [], {})

    asyncio.run(view._show_live())

    assert not view.video_container.visible
    assert "Камера оффлайн" in view.result_text.value
    view.on_live.assert_not_awaited()


def test_event_media_buttons_are_active():
    """Кнопки снимка и клипа активны и открывают медиа события."""
    view = _view({}, [], {})
    event = {
        "id": "e1",
        "time": 1796025539.0,
        "label": "person",
        "score": 0.8,
        "has_snapshot": True,
        "has_clip": True,
    }
    row = view._build_event_row(event).content.controls[2]
    snapshot_button, clip_button, save_snapshot, save_clip = row.controls
    assert not snapshot_button.disabled
    assert not clip_button.disabled
    assert not save_snapshot.disabled
    assert not save_clip.disabled

    asyncio.run(snapshot_button.on_click(None))
    assert view.snapshot_container.visible
    assert view.snapshot_image.src == "http://x/snapshot.jpg"
    view.on_snapshot.assert_awaited_once_with(event)

    asyncio.run(clip_button.on_click(None))
    assert view.video_container.visible
    assert view.video.playlist[0].resource == "http://x/clip.mp4"
    assert clip_button.disabled
    view.on_clip.assert_awaited_once_with(event)


def test_clip_parameters_are_read_from_mp4_by_client():
    """Параметры клипа определяются клиентом из MP4 и скрыты до галочки."""
    view = _view({}, [], {})
    view.on_save_clip = AsyncMock(return_value=_mp4_clip_bytes())

    asyncio.run(view._open_clip({"id": "e1"}))

    message = view.stream_info_above.value
    assert message.startswith("Клип события")
    assert "12.5 с" in message
    assert "1280x720" in message
    assert "HEVC" in message
    assert not view.stream_info_above.visible
    assert not view.stream_info_overlay.visible

    view.stream_info_checkbox.value = True
    view._toggle_stream_info()
    assert view.stream_info_overlay.visible
    assert view.stream_info_overlay.content.value == message


def test_save_snapshot_and_clip_write_bytes():
    """Кнопки сохранения передают скачанные байты в диалог сохранения."""
    picker = _Picker("/downloads/media")
    view = _view({}, [], {}, picker=picker)
    event = {"id": "e1/2", "has_snapshot": True, "has_clip": True}
    row = view._build_event_row(event).content.controls[2]
    _snapshot_button, _clip_button, save_snapshot, save_clip = row.controls

    asyncio.run(save_snapshot.on_click(None))

    assert picker.calls[0]["file_name"] == "e1_2.jpg"
    assert picker.calls[0]["src_bytes"] == b"snapshot"
    assert "Файл сохранён" in view.result_text.value

    asyncio.run(save_clip.on_click(None))

    assert picker.calls[1]["file_name"] == "e1_2.mp4"
    assert picker.calls[1]["src_bytes"] == b"clip"


def test_save_shows_progress_until_download_finishes():
    """Во время загрузки файла видны прогресс и уведомление, затем они скрываются."""
    view = _view({}, [], {})
    seen: list[tuple[bool, str]] = []

    async def download(event):
        """Фиксирует состояние индикации в момент загрузки."""
        seen.append((view.save_progress.visible, view.result_text.value))
        return b"snapshot"

    view.on_save_snapshot = AsyncMock(side_effect=download)
    asyncio.run(view._save_snapshot({"id": "e1"}))

    assert seen == [(True, "Загружаю снимок…")]
    assert not view.save_progress.visible
    assert "Файл сохранён" in view.result_text.value


def test_save_hides_progress_when_media_is_empty():
    """При пустом ответе сервера прогресс скрывается и показывается ошибка."""
    view = _view({}, [], {}, snapshot_bytes=b"")

    asyncio.run(view._save_snapshot({"id": "e1"}))

    assert not view.save_progress.visible
    assert "пустое медиа" in view.result_text.value


def test_hide_result_clears_state_and_video():
    """Кнопка «Очистить» убирает состояние, события и видео, но не индикатор."""
    view = _view(
        {"camera_online": True},
        [{"id": "e1", "time": 1796025539.0, "label": "person"}],
        {},
    )
    asyncio.run(view._show_events())
    asyncio.run(view._show_live())
    assert len(view.events_list.controls) == 1
    assert view.video_container.visible
    assert view.camera_indicator.bgcolor == ft.Colors.GREEN_500

    view._hide_result()

    assert view.result_text.value == "Выберите действие с камерой."
    assert view.events_list.controls == []
    assert not view.video_container.visible
    assert not view.video_section.visible
    assert view.video.playlist == []
    assert view.stream_info_above.value == ""
    assert view.stream_info_overlay_text.value == ""
    assert not view.snapshot_container.visible
    assert view.snapshot_image.src == ""
    assert view.camera_indicator.bgcolor == ft.Colors.GREEN_500
    assert view.camera_indicator.tooltip == "Камера онлайн"
    assert view.clear_button.disabled


def test_video_uses_software_decoding():
    """Плеер настроен на программное декодирование и логирует загрузку."""
    view = _view({}, [], {})
    assert view.video.configuration.hardware_decoding_api == "no"

    asyncio.run(view._show_live())
    assert view._live_hwdec == "no"
    assert view._live_url_safe == "http://x/live.m3u8"
    view._video_load()
    from src.core.app_log import LOGGER

    assert "camera_video_load" in LOGGER.content()


def test_video_error_logs_detail_and_falls_back_to_sub(monkeypatch):
    """Ошибка плеера логируется с деталями и один раз пробует экономный поток."""
    from src.core.app_log import LOGGER

    view = _view({}, [], {}, live_url="http://x/live.m3u8?token=secret")
    asyncio.run(view._show_live())
    scheduled = []

    def schedule(delay, quality="main"):
        """Запоминает запланированный повтор без создания задачи."""
        scheduled.append((delay, quality))

    monkeypatch.setattr(view, "_schedule_live_refresh", schedule)

    class _Error:
        """Имитация события ошибки Flet с текстом от плеера."""

        data = "Failed to decode HEVC"

    view._video_error(_Error())

    text = LOGGER.content()
    assert "camera_video_error" in text
    assert "Failed to decode HEVC" in text
    assert "token=secret" not in text
    assert scheduled == [(1, "sub")]
    assert view.camera_indicator.bgcolor == ft.Colors.ORANGE_400
    assert "экономный" in view.result_text.value

    view._video_error(_Error())
    assert scheduled == [(1, "sub")]
    assert "Не удалось воспроизвести видео" in view.result_text.value
