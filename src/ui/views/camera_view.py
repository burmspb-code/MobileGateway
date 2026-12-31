"""Окно работы с камерой: статус, события и управление профилем."""

import asyncio
import re
from datetime import datetime

import flet as ft
import flet_video as fv

from src.core.api_client import LiveStreamUnavailableError, LiveTokenExpiredError
from src.core.app_log import LOGGER, safe_url
from src.core.media_info import parse_mp4_info


def _event_error_detail(e) -> str:
    """Извлекает текст ошибки из события Flet для служебного лога."""
    if e is None:
        return ""
    data = getattr(e, "data", None)
    return str(data)[:300] if data is not None else ""


class CameraView(ft.Column):
    """Рабочее окно модуля камеры с действиями по его API-эндпоинтам."""

    MODULE_ID = "camera"
    """Идентификатор модуля в реестре папок."""

    STORAGE_KINDS = ("video", "photo", "logs", "events")
    """Типы данных, которые сохраняет модуль камеры."""

    def __init__(
        self,
        on_status,
        on_events,
        on_control,
        on_live,
        on_snapshot,
        on_clip,
        on_save_snapshot=None,
        on_save_clip=None,
        file_picker=None,
    ):
        """Собирает кнопки действий, состояние, снимок, видео и сохранение медиа."""
        super().__init__()
        self.on_status = on_status
        self.on_events = on_events
        self.on_control = on_control
        self.on_live = on_live
        self.on_snapshot = on_snapshot
        self.on_clip = on_clip
        self.on_save_snapshot = on_save_snapshot
        self.on_save_clip = on_save_clip
        self.file_picker = file_picker
        self._armed = False
        self._live_active = False
        self._live_refresh_task = None
        self._live_retrying = False
        self._live_fallback_used = False
        self._live_url_safe = ""
        self._live_quality = "main"
        self._live_codec = ""
        self._live_hwdec = "no"
        self._clip_info: dict = {}
        self.expand = True
        self.scroll = ft.ScrollMode.AUTO
        self.spacing = 12
        self.horizontal_alignment = ft.CrossAxisAlignment.STRETCH

        self.result_text = ft.Text(
            "Выберите действие с камерой.",
            size=13,
            color=ft.Colors.BLACK_54,
            selectable=True,
        )
        self.save_progress = ft.ProgressRing(width=16, height=16, visible=False)
        self.stream_info_checkbox = ft.Checkbox(
            label="Параметры видео",
            value=False,
            on_change=self._toggle_stream_info,
        )
        self.stream_info_above = ft.Text(
            "", size=12, color=ft.Colors.BLACK_87, selectable=True, visible=False
        )
        self.stream_info_overlay_text = ft.Text("", size=12, color=ft.Colors.WHITE)
        self.stream_info_overlay = ft.Container(
            visible=False,
            content=self.stream_info_overlay_text,
            bgcolor=ft.Colors.with_opacity(0.65, ft.Colors.BLACK),
            padding=8,
            width=260,
            align=ft.Alignment.TOP_LEFT,
        )
        self.events_list = ft.Column(spacing=6)
        self.camera_indicator = ft.Container(
            width=12,
            height=12,
            border_radius=6,
            bgcolor=ft.Colors.GREY_400,
            tooltip="Состояние камеры не проверялось",
        )
        self.video = fv.Video(
            playlist=[],
            autoplay=True,
            expand=True,
            configuration=fv.VideoConfiguration(hardware_decoding_api="no"),
            on_load=self._video_load,
            on_error=self._video_error,
        )
        self.video_container = ft.Container(
            visible=False,
            height=260,
            content=ft.Stack(
                controls=[self.video, self.stream_info_overlay],
                expand=True,
            ),
        )
        self.video_section = ft.Column(
            visible=False,
            spacing=4,
            controls=[
                self.stream_info_checkbox,
                self.stream_info_above,
                self.video_container,
            ],
        )
        self.snapshot_image = ft.Image(src="", fit=ft.BoxFit.CONTAIN)
        self.snapshot_container = ft.Container(
            visible=False,
            height=220,
            content=self.snapshot_image,
        )
        self.arm_button = ft.FilledButton(
            "Охрана",
            icon=ft.Icons.LOCK_OPEN,
            tooltip="Поставить на охрану",
            on_click=self._make_handler(self._toggle_arm),
        )
        self.clear_button = ft.FilledButton(
            "Очистить",
            disabled=True,
            bgcolor=ft.Colors.GREY_400,
            color=ft.Colors.WHITE,
            tooltip="Очистить вывод",
            on_click=self._hide_result,
        )

        self.controls = [
            ft.Row(
                controls=[
                    ft.Text("Камера", size=20, weight=ft.FontWeight.W_600),
                    self.camera_indicator,
                ]
            ),
            ft.Text(
                "Статус, события и управление профилем.",
                size=13,
                color=ft.Colors.ON_SURFACE_VARIANT,
            ),
            ft.Row(
                wrap=True,
                controls=[
                    ft.FilledButton(
                        "Статус",
                        icon=ft.Icons.MONITOR_HEART,
                        on_click=self._make_handler(self._show_status),
                    ),
                    ft.FilledButton(
                        "События",
                        icon=ft.Icons.EVENT,
                        on_click=self._make_handler(self._show_events),
                    ),
                ],
            ),
            ft.Row(
                wrap=True,
                controls=[
                    self.arm_button,
                    ft.FilledButton(
                        "Просмотр видео",
                        icon=ft.Icons.LIVE_TV,
                        on_click=self._make_handler(self._show_live),
                    ),
                ],
            ),
            ft.Card(
                elevation=0,
                bgcolor=ft.Colors.TEAL_200,
                content=ft.Container(
                    padding=12,
                    content=ft.Column(
                        spacing=8,
                        controls=[
                            ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    ft.Text(
                                        "Состояние",
                                        size=14,
                                        weight=ft.FontWeight.W_600,
                                    ),
                                    self.clear_button,
                                ],
                            ),
                            ft.Row(
                                controls=[self.result_text, self.save_progress],
                                spacing=8,
                            ),
                            self.events_list,
                            self.snapshot_container,
                            self.video_section,
                        ],
                    ),
                ),
            ),
        ]

    def _make_handler(self, callback, *args, disable=None):
        """Создаёт асинхронный обработчик клика с опциональным отключением кнопки."""

        async def handler(e=None):
            """Отключает кнопку на время действия и ждёт завершения колбэка."""
            if disable is not None:
                disable.disabled = True
                self._update_control(disable)
            await callback(*args)

        return handler

    def _video_load(self, e=None):
        """Логирует успешную инициализацию плеера и параметры потока."""
        LOGGER.debug(
            "camera_video_load",
            url=self._live_url_safe,
            quality=self._live_quality,
            codec=self._live_codec,
            hwdec=self._live_hwdec,
        )

    def _video_error(self, e=None):
        """Логирует ошибку плеера и пробует экономный поток один раз."""
        LOGGER.log(
            "camera_video_error",
            level="ERROR",
            detail=_event_error_detail(e),
            url=self._live_url_safe,
            quality=self._live_quality,
            codec=self._live_codec,
            hwdec=self._live_hwdec,
            live_active=self._live_active,
        )
        self._set_camera_unavailable()
        if (
            self._live_active
            and self._live_quality == "main"
            and not self._live_fallback_used
        ):
            self._live_fallback_used = True
            LOGGER.log("camera_video_fallback", from_quality="main", to_quality="sub")
            try:
                self._schedule_live_refresh(1, quality="sub")
            except RuntimeError:
                LOGGER.debug("camera_video_fallback_no_loop")
            else:
                self._set_result(
                    "Основной поток не воспроизвёлся — пробуем экономный.",
                    error=True,
                )
                return
        self._set_result(
            "Не удалось воспроизвести видео: проверьте поток на сервере.",
            error=True,
        )

    def _set_result(self, message: str, *, error: bool = False):
        """Выводит текстовый результат действия в окне камеры."""
        self.result_text.value = message
        self.result_text.color = ft.Colors.RED_900 if error else ft.Colors.BLACK_87
        self.clear_button.disabled = False
        self.clear_button.bgcolor = ft.Colors.RED_700
        self._safe_update()

    def _hide_result(self, e=None):
        """Скрывает состояние, события и видео, сохраняя индикатор камеры."""
        self.result_text.value = "Выберите действие с камерой."
        self.result_text.color = ft.Colors.BLACK_54
        self.events_list.controls = []
        self._cancel_live_refresh()
        self._live_active = False
        self._live_fallback_used = False
        self.video.playlist = []
        self._set_video_visible(False)
        self._set_stream_info("")
        self.snapshot_container.visible = False
        self.snapshot_image.src = ""
        self.clear_button.disabled = True
        self.clear_button.bgcolor = ft.Colors.GREY_400
        self._safe_update()

    def _update_control(self, control):
        """Обновляет отдельный контрол, игнорируя ошибку вне активной страницы."""
        try:
            control.update()
        except RuntimeError:
            pass

    def _toggle_stream_info(self, e=None):
        """Показывает параметры видео только при включённой галочке."""
        show = bool(self.stream_info_checkbox.value)
        self.stream_info_overlay.visible = show
        self.stream_info_above.visible = False
        self._update_control(self.stream_info_overlay)
        self._update_control(self.stream_info_above)

    def _set_video_visible(self, visible: bool):
        """Показывает или скрывает блок видео вместе с его параметрами."""
        self.video_section.visible = visible
        self.video_container.visible = visible
        self._toggle_stream_info()
        self._update_control(self.video_section)

    def _set_stream_info(self, message: str):
        """Записывает параметры потока в оба варианта отображения."""
        self.stream_info_above.value = message
        self.stream_info_overlay_text.value = message

    def _safe_update(self):
        """Обновляет окно, игнорируя ошибку вне активной страницы."""
        try:
            self.update()
        except RuntimeError:
            pass

    def _cancel_live_refresh(self):
        """Отменяет запланированное обновление токена или повтор потока."""
        task = self._live_refresh_task
        self._live_refresh_task = None
        self._live_retrying = False
        if task is None or task.done():
            return
        try:
            current = asyncio.current_task()
        except RuntimeError:
            current = None
        if task is not current:
            task.cancel()

    def stop_live(self) -> None:
        """Останавливает live-поток и отменяет обновление его токена."""
        self._cancel_live_refresh()
        self._live_active = False
        self._live_fallback_used = False
        self.video.playlist = []
        self._set_video_visible(False)
        self._set_stream_info("")
        self._safe_update()

    def _set_camera_online(self, online: bool | None):
        """Подсвечивает индикатор камеры по результату проверки статуса."""
        if online is None:
            color = ft.Colors.GREY_400
            tooltip = "Состояние камеры не проверялось"
        elif online:
            color = ft.Colors.GREEN_500
            tooltip = "Камера онлайн"
        else:
            color = ft.Colors.RED_500
            tooltip = "Камера оффлайн"
        self.camera_indicator.bgcolor = color
        self.camera_indicator.tooltip = tooltip

    def _set_camera_unavailable(self):
        """Помечает индикатор, что доступ к камере потерян из-за ошибки."""
        self.camera_indicator.bgcolor = ft.Colors.ORANGE_400
        self.camera_indicator.tooltip = "Нет доступа к камере"

    async def refresh_indicator(self):
        """Обновляет индикатор и замок охраны при входе в окно."""
        try:
            status = await self.on_status()
        except Exception:
            self._set_camera_unavailable()
            self._safe_update()
            return
        self._set_camera_online(status.get("camera_online"))
        self._update_arm_state(status.get("profile") == "armed")
        self._safe_update()

    def _format_status(self, status: dict) -> str:
        """Форматирует статус камеры в читаемый текст."""
        lines = [
            f"Профиль: {status.get('profile', 'unknown')}",
            f"Камера: {'онлайн' if status.get('camera_online') else 'оффлайн'}",
            f"FPS: {status.get('camera_fps', 0)}",
            f"Качество: {status.get('connection_quality', 'unknown')}",
            f"Обнаружение: {'включено' if status.get('detection_enabled') else 'выключено'}",
            f"Реконнектов за час: {status.get('reconnects_last_hour', 0)}",
            f"Очередь проверки: {status.get('review_queue_bytes', 0)} байт",
            f"Время сервера: {status.get('server_time', 'неизвестно')}",
        ]
        return "\n".join(lines)

    async def _show_status(self):
        """Запрашивает и показывает статус камеры."""
        try:
            status = await self.on_status()
        except Exception as error:
            self._set_camera_unavailable()
            self._set_result(f"Ошибка получения статуса: {error}", error=True)
            return
        self.events_list.controls = []
        self._set_camera_online(status.get("camera_online"))
        self._update_arm_state(status.get("profile") == "armed")
        self._set_result(self._format_status(status))

    def _event_time(self, event: dict) -> str:
        """Преобразует метку времени события в локальную дату и время."""
        try:
            return datetime.fromtimestamp(float(event.get("time", 0))).strftime(
                "%Y-%m-%d %H:%M:%S"
            )
        except (TypeError, ValueError, OSError):
            return str(event.get("time", "неизвестно"))

    def _build_event_row(self, event: dict) -> ft.Control:
        """Строит строку события с кнопками снимка и клипа."""
        clip_button = ft.FilledButton(
            "Клип",
            disabled=not event.get("has_clip"),
            tooltip="Воспроизвести клип события",
        )
        clip_button.on_click = self._make_handler(
            self._open_clip, event, disable=clip_button
        )
        return ft.Container(
            padding=8,
            bgcolor=ft.Colors.SURFACE,
            border_radius=8,
            content=ft.Column(
                spacing=4,
                controls=[
                    ft.Text(
                        f"{self._event_time(event)} · {event.get('label', 'unknown')}",
                        size=12,
                        weight=ft.FontWeight.W_600,
                    ),
                    ft.Text(
                        f"ID: {event.get('id', '')} · доверие: {event.get('score', 0):.2f}",
                        size=11,
                        color=ft.Colors.ON_SURFACE_VARIANT,
                        selectable=True,
                    ),
                    ft.Row(
                        controls=[
                            ft.FilledButton(
                                "Снимок",
                                disabled=not event.get("has_snapshot"),
                                tooltip="Открыть снимок события",
                                on_click=self._make_handler(self._open_snapshot, event),
                            ),
                            clip_button,
                            ft.IconButton(
                                ft.Icons.DOWNLOAD,
                                disabled=(
                                    not event.get("has_snapshot")
                                    or self.on_save_snapshot is None
                                ),
                                tooltip="Сохранить снимок на устройстве",
                                on_click=self._make_handler(self._save_snapshot, event),
                            ),
                            ft.IconButton(
                                ft.Icons.VIDEO_CALL,
                                disabled=(
                                    not event.get("has_clip")
                                    or self.on_save_clip is None
                                ),
                                tooltip="Сохранить клип на устройстве",
                                on_click=self._make_handler(self._save_clip, event),
                            ),
                        ],
                    ),
                ],
            ),
        )

    async def _show_events(self):
        """Загружает и показывает последние события камеры."""
        try:
            events = await self.on_events(20)
        except Exception as error:
            self._set_camera_unavailable()
            self._set_result(f"Ошибка получения событий: {error}", error=True)
            return
        self.events_list.controls = (
            [self._build_event_row(event) for event in events]
            if events
            else [ft.Text("Событий нет.", size=12)]
        )
        self._set_result(f"Событий загружено: {len(events)}")

    def _update_arm_state(self, armed: bool):
        """Меняет иконку и подсказку кнопки охраны по текущему профилю."""
        self._armed = armed
        self.arm_button.icon = ft.Icons.LOCK if armed else ft.Icons.LOCK_OPEN
        self.arm_button.tooltip = (
            "Снять с охраны" if armed else "Поставить на охрану"
        )

    async def _toggle_arm(self):
        """Переключает профиль камеры между охраной и снятием с охраны."""
        profile = "disarmed" if self._armed else "armed"
        try:
            result = await self.on_control(profile)
        except Exception as error:
            self._set_camera_unavailable()
            self._set_result(f"Ошибка управления камерой: {error}", error=True)
            return
        actual = result.get("profile", profile)
        self._update_arm_state(actual == "armed")
        state = "успешно" if result.get("ok") else "без подтверждения"
        self._set_result(f"Профиль '{actual}' установлен: {state}")
        self._safe_update()

    def _format_stream_message(
        self, status: dict | None, quality: str, info: dict | str
    ) -> str:
        """Собирает сообщение над видео с параметрами потока."""
        quality_name = "Экономный поток" if quality == "sub" else "Основной поток"
        parts = [quality_name]
        if status:
            fps = status.get("camera_fps")
            if fps:
                parts.append(f"FPS: {fps}")
            connection = status.get("connection_quality")
            if connection and connection != "unknown":
                parts.append(f"качество RTSP: {connection}")
        if isinstance(info, dict) and any(
            key in info for key in ("codec", "bitrate_bps", "width", "height")
        ):
            width = info.get("width")
            height = info.get("height")
            params = {
                "bitrate": info.get("bitrate_bps"),
                "codec": info.get("codec") or None,
                "resolution": f"{width}x{height}" if width and height else None,
            }
        else:
            # Старый ответ с текстом мастер-плейлиста ещё может прийти от сервера.
            playlist = info.get("playlist", "") if isinstance(info, dict) else info
            params = self._parse_stream_params(playlist)
        resolution = params["resolution"]
        if resolution:
            parts.append(f"разрешение: {resolution}")
        bitrate = self._format_bitrate(params["bitrate"])
        if bitrate:
            parts.append(bitrate)
        codec = self._format_codec(params["codec"])
        if codec:
            parts.append(codec)
        return " · ".join(parts)

    @staticmethod
    def _parse_stream_params(playlist: str) -> dict:
        """Извлекает битрейт и кодек из мастер-плейлиста HLS."""
        bitrate_match = re.search(r"BANDWIDTH=(\d+)", playlist)
        codec_match = re.search(r'CODECS="([^"]+)"', playlist)
        resolution_match = re.search(r"RESOLUTION=(\d+)x(\d+)", playlist)
        resolution = (
            f"{resolution_match.group(1)}x{resolution_match.group(2)}"
            if resolution_match
            else None
        )
        return {
            "bitrate": int(bitrate_match.group(1)) if bitrate_match else None,
            "codec": codec_match.group(1) if codec_match else None,
            "resolution": resolution,
        }

    @staticmethod
    def _format_bitrate(bitrate: int | None) -> str:
        """Форматирует битрейт потока в читаемый вид."""
        if not bitrate:
            return ""
        if bitrate >= 1_000_000:
            return f"{bitrate / 1_000_000:.1f} Мбит/с".replace(".", ",")
        return f"{bitrate // 1000} кбит/с"

    @staticmethod
    def _format_codec(codec: str | None) -> str:
        """Превращает кодек из плейлиста в короткое название."""
        if not codec:
            return ""
        if codec.startswith("hvc"):
            return "HEVC"
        if codec.startswith("avc"):
            return "H.264"
        return codec.split(",")[0]

    @classmethod
    def _format_clip_message(cls, info: dict) -> str:
        """Формирует параметры клипа из данных, прочитанных из MP4."""
        parts = ["Клип события"]
        duration = info.get("duration_s")
        if duration:
            parts.append(f"{duration:g} с")
        width = info.get("width")
        height = info.get("height")
        if width and height:
            parts.append(f"разрешение: {width}x{height}")
        codec = cls._format_codec(info.get("codec"))
        if codec:
            parts.append(codec)
        return " · ".join(parts)

    def _schedule_live_refresh(self, expires_in: int, quality: str = "main"):
        """Планирует обновление HLS-токена до окончания срока действия."""
        if self.parent is None:
            return
        self._cancel_live_refresh()
        delay = max(int(expires_in) - 30, 5)
        self._live_refresh_task = asyncio.create_task(
            self._refresh_live(delay, quality=quality)
        )

    async def _refresh_live(self, delay: float, quality: str = "main"):
        """Обновляет токен или повторяет открытие потока после ошибки."""
        await asyncio.sleep(delay)
        if not self._live_active and not self._live_retrying:
            return
        self._live_retrying = False
        await self._show_live(quality=quality)

    async def _show_live(self, quality: str = "main"):
        """Проверяет камеру, получает HLS-токен и открывает поток."""
        LOGGER.debug("camera_live_open", quality=quality)
        if quality == "main":
            self._live_fallback_used = False
        try:
            status = await self.on_status()
        except Exception as error:
            status = None
            self._set_camera_unavailable()
            LOGGER.debug("camera_live_status_failed", error=f"{type(error).__name__}: {error}")
        if status is not None:
            online = status.get("camera_online")
            self._set_camera_online(online)
            if online is False:
                LOGGER.debug("camera_live_offline", quality=quality)
                self._cancel_live_refresh()
                self._live_active = False
                self._set_result("Камера оффлайн — поток недоступен.", error=True)
                return
        try:
            data = await self.on_live(quality=quality)
        except LiveStreamUnavailableError as error:
            LOGGER.debug("camera_live_unavailable", quality=quality, detail=str(error))
            self._set_camera_unavailable()
            self._set_result(f"{error} Повторим через 2 секунды.", error=True)
            self._live_retrying = True
            self._schedule_live_refresh(2, quality=quality)
            return
        except LiveTokenExpiredError as error:
            LOGGER.debug("camera_live_token_expired", quality=quality, detail=str(error))
            self._set_camera_unavailable()
            self._set_result(f"{error} Запросим новый токен.", error=True)
            self._live_retrying = True
            self._schedule_live_refresh(1, quality=quality)
            return
        except Exception as error:
            LOGGER.log(
                "camera_live_open_failed",
                level="ERROR",
                quality=quality,
                error=f"{type(error).__name__}: {error}",
            )
            self._set_camera_unavailable()
            self._set_result(f"Ошибка открытия видео: {error}", error=True)
            return
        if isinstance(data, dict):
            url = data.get("url", "")
            expires_in = int(data.get("expires_in", 300))
            quality = data.get("quality", quality)
            codec = str(data.get("codec", ""))
            hwdec = str(data.get("hwdec", "no"))
            info = data
        else:
            url = data
            expires_in = 300
            codec = ""
            hwdec = "no"
            info = ""
        if not url:
            LOGGER.log("camera_live_url_missing", level="ERROR", quality=quality)
            self._set_result("Сервер не вернул адрес live-потока.", error=True)
            return
        self._live_url_safe = safe_url(url)
        self._live_quality = quality
        self._live_codec = codec
        self._live_hwdec = hwdec
        LOGGER.debug(
            "camera_live_player_set",
            url=self._live_url_safe,
            quality=quality,
            codec=codec,
            hwdec=hwdec,
            expires_in=expires_in,
        )
        self.video.playlist = [fv.VideoMedia(resource=url)]
        self._set_video_visible(True)
        self._live_active = True
        self._schedule_live_refresh(expires_in, quality=quality)
        self._set_stream_info(self._format_stream_message(status, quality, info))
        self._set_result("Видео открыто.")
        LOGGER.debug("camera_live_opened", quality=quality, url=self._live_url_safe)

    async def _open_snapshot(self, event: dict):
        """Открывает снимок выбранного события."""
        try:
            url = await self.on_snapshot(event)
        except Exception as error:
            self._set_camera_unavailable()
            self._set_result(f"Ошибка открытия снимка: {error}", error=True)
            return
        self.snapshot_image.src = url
        self.snapshot_container.visible = True
        self._set_result("Снимок события открыт.")

    async def _open_clip(self, event: dict):
        """Воспроизводит клип и читает его параметры из MP4 на клиенте."""
        try:
            url = await self.on_clip(event)
        except Exception as error:
            self._set_camera_unavailable()
            self._set_result(f"Ошибка открытия клипа: {error}", error=True)
            return
        self._clip_info = {}
        if self.on_save_clip is not None:
            try:
                clip_bytes = await self.on_save_clip(event)
            except Exception:
                clip_bytes = b""
            self._clip_info = parse_mp4_info(clip_bytes)
        self._cancel_live_refresh()
        self._live_active = False
        self.video.playlist = [fv.VideoMedia(resource=url)]
        self._set_video_visible(True)
        self._set_stream_info(self._format_clip_message(self._clip_info))
        self._set_result("Клип события открыт.")

    @staticmethod
    def _safe_media_name(event: dict, suffix: str) -> str:
        """Формирует имя файла из ID события для сохранения."""
        raw = str(event.get("id", "camera")).replace("/", "_").replace("\\", "_")
        return f"{raw}.{suffix}"

    async def _save_media(
        self,
        event: dict,
        callback,
        suffix: str,
        title: str,
        allowed_extensions: list[str],
        label: str,
    ):
        """Скачивает медиа и сохраняет его, показывая прогресс пользователю."""
        if callback is None or self.file_picker is None:
            self._set_result("Сохранение недоступно.", error=True)
            return
        self.save_progress.visible = True
        self._set_result(f"Загружаю {label}…")
        try:
            try:
                data = await callback(event)
            except Exception as error:
                self._set_camera_unavailable()
                self._set_result(f"Ошибка загрузки медиа: {error}", error=True)
                return
            if not data:
                self._set_result("Сервер вернул пустое медиа.", error=True)
                return
            self._set_result(f"Сохраняю {label}…")
            try:
                path = await self.file_picker.save_file(
                    dialog_title=title,
                    file_name=self._safe_media_name(event, suffix),
                    file_type=ft.FilePickerFileType.CUSTOM,
                    allowed_extensions=allowed_extensions,
                    src_bytes=data,
                )
            except Exception as error:
                self._set_result(f"Ошибка сохранения файла: {error}", error=True)
                return
            if path:
                self._set_result(f"Файл сохранён: {path}")
            else:
                self._set_result("Сохранение отменено.")
        finally:
            self.save_progress.visible = False
            self._safe_update()

    async def _save_snapshot(self, event: dict):
        """Сохраняет снимок события на устройстве."""
        await self._save_media(
            event,
            self.on_save_snapshot,
            "jpg",
            "Сохранить снимок",
            ["jpg"],
            "снимок",
        )

    async def _save_clip(self, event: dict):
        """Сохраняет клип события на устройстве."""
        await self._save_media(
            event,
            self.on_save_clip,
            "mp4",
            "Сохранить клип",
            ["mp4"],
            "клип",
        )
