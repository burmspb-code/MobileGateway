"""Окно работы с камерой: статус, события и управление профилем."""

from datetime import datetime

import flet as ft
import flet_video as fv


class CameraView(ft.Column):
    """Рабочее окно модуля камеры с действиями по его API-эндпоинтам."""

    def __init__(self, on_status, on_events, on_control, on_live, on_snapshot, on_clip):
        """Собирает кнопки действий, состояние, снимок и видеоплеер."""
        super().__init__()
        self.on_status = on_status
        self.on_events = on_events
        self.on_control = on_control
        self.on_live = on_live
        self.on_snapshot = on_snapshot
        self.on_clip = on_clip
        self._armed = False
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
        self.events_list = ft.Column(spacing=6)
        self.video = fv.Video(
            playlist=[],
            autoplay=True,
            expand=True,
            on_error=self._video_error,
        )
        self.video_container = ft.Container(
            visible=False,
            height=260,
            content=self.video,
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
            ft.Text("Камера", size=20, weight=ft.FontWeight.W_600),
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
                            self.result_text,
                            self.events_list,
                            self.snapshot_container,
                            self.video_container,
                        ],
                    ),
                ),
            ),
        ]

    def _make_handler(self, callback, *args):
        """Создаёт асинхронный обработчик клика для Flet."""

        async def handler(e=None):
            """Вызывает колбэк и дожидается его завершения."""
            await callback(*args)

        return handler

    def _video_error(self, e=None):
        """Сообщает, что сервер или плеер не смог открыть видео."""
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
        """Скрывает состояние, события и видео."""
        self.result_text.value = "Выберите действие с камерой."
        self.result_text.color = ft.Colors.BLACK_54
        self.events_list.controls = []
        self.video.playlist = []
        self.video_container.visible = False
        self.snapshot_container.visible = False
        self.snapshot_image.src = ""
        self.clear_button.disabled = True
        self.clear_button.bgcolor = ft.Colors.GREY_400
        self._safe_update()

    def _safe_update(self):
        """Обновляет окно, игнорируя ошибку вне активной страницы."""
        try:
            self.update()
        except RuntimeError:
            pass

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
            self._set_result(f"Ошибка получения статуса: {error}", error=True)
            return
        self.events_list.controls = []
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
                            ft.FilledButton(
                                "Клип",
                                disabled=not event.get("has_clip"),
                                tooltip="Воспроизвести клип события",
                                on_click=self._make_handler(self._open_clip, event),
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
            self._set_result(f"Ошибка управления камерой: {error}", error=True)
            return
        actual = result.get("profile", profile)
        self._update_arm_state(actual == "armed")
        state = "успешно" if result.get("ok") else "без подтверждения"
        self._set_result(f"Профиль '{actual}' установлен: {state}")
        self._safe_update()

    async def _show_live(self):
        """Получает live-токен и открывает видео в текущем времени."""
        try:
            url = await self.on_live()
        except Exception as error:
            self._set_result(f"Ошибка открытия видео: {error}", error=True)
            return
        self.video.playlist = [fv.VideoMedia(resource=url)]
        self.video_container.visible = True
        self._set_result("Live-поток открыт. Токен действует 5 минут.")

    async def _open_snapshot(self, event: dict):
        """Открывает снимок выбранного события."""
        try:
            url = await self.on_snapshot(event)
        except Exception as error:
            self._set_result(f"Ошибка открытия снимка: {error}", error=True)
            return
        self.snapshot_image.src = url
        self.snapshot_container.visible = True
        self._set_result("Снимок события открыт.")

    async def _open_clip(self, event: dict):
        """Воспроизводит клип выбранного события."""
        try:
            url = await self.on_clip(event)
        except Exception as error:
            self._set_result(f"Ошибка открытия клипа: {error}", error=True)
            return
        self.video.playlist = [fv.VideoMedia(resource=url)]
        self.video_container.visible = True
        self._set_result("Клип события открыт.")
