"""Экран настроек подключения: ввод, валидация, сохранение и вход."""


import flet as ft

from src.core.config import ConnectionSettings
from src.ui.styles import (
    APP_BG,
    CHEVRON_COLLAPSED,
    CHEVRON_EXPANDED,
    TONAL_BUTTON_STYLE,
)


class SettingsView(ft.Column):
    """Экран настроек подключения: ввод, валидация и сохранение."""

    def __init__(self, initial: ConnectionSettings | None = None, on_save=None, on_login=None, on_refresh_modules=None,
                 on_clear_credentials=None, on_delete_storage=None,
                 on_show_logs=None, on_copy_device_id=None):
        """Создаёт форму настроек и карточку результата действий."""
        super().__init__()
        self.on_save = on_save
        self.on_login = on_login
        self.on_refresh_modules = on_refresh_modules
        self.on_clear_credentials = on_clear_credentials
        self.on_delete_storage = on_delete_storage
        self.on_show_logs = on_show_logs
        self.on_copy_device_id = on_copy_device_id
        self._installed_modules: frozenset[str] = frozenset()
        self.expand = True
        self.bgcolor = APP_BG
        self.spacing = 16
        self.scroll = ft.ScrollMode.AUTO
        self.horizontal_alignment = ft.CrossAxisAlignment.STRETCH

        initial = (initial or ConnectionSettings()).normalized()
        self._saved = initial

        # Секция информации о модулях
        self.modules_info_text = ft.Text(
            "Информация о модулях",
            size=16,
            weight=ft.FontWeight.W_600,
        )
        self.modules_loading_text = ft.Text(
            "Загрузка информации о модулях...",
            size=14,
            color=ft.Colors.ON_SURFACE_VARIANT,
        )
        self.modules_list = ft.Column(spacing=8)
        self.refresh_modules_button = ft.FilledTonalButton(
            "Обновить информацию",
            icon=ft.Icons.REFRESH,
            on_click=self._on_refresh_modules,
            style=TONAL_BUTTON_STYLE,
        )
        
        self.modules_card = ft.Card(
            elevation=0,
            bgcolor=ft.Colors.SURFACE,
            shape=ft.RoundedRectangleBorder(
                radius=16,
                side=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT),
            ),
            content=ft.Container(
                padding=16,
                content=ft.Column(
                    spacing=12,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    controls=[
                        self.modules_info_text,
                        self.modules_loading_text,
                        self.refresh_modules_button,
                        self.modules_list,
                    ],
                ),
            ),
            visible=False,
        )

        # Инициализируем состояние кнопки и карточки по начальным настройкам
        has_connection = bool(initial.api_url and initial.api_token)
        self.refresh_modules_button.disabled = not has_connection
        self.modules_card.visible = has_connection

        self.api_url = ft.TextField(
            label="Адрес сервера",
            hint_text="https://entry.mibdev.crazedns.ru",
            value=initial.api_url,
            keyboard_type=ft.KeyboardType.URL,
            on_change=self._on_field_changed,
            border_radius=10,
        )
        self.username_field = ft.TextField(
            label="Логин",
            hint_text="Логин для входа в API",
            value=initial.username,
            on_change=self._on_field_changed,
            border_radius=10,
            height=56,
        )
        self.password_field = ft.TextField(
            label="Пароль",
            password=True,
            can_reveal_password=True,
            on_change=self._on_field_changed,
            border_radius=10,
            height=56,
        )
        self.api_token = ft.TextField(
            label="Токен",
            hint_text="Если токен получен вне приложения",
            value=initial.api_token,
            password=True,
            can_reveal_password=True,
            on_change=self._on_field_changed,
            border_radius=10,
            bgcolor=ft.Colors.WHITE,
        )
        self.timeout = ft.TextField(
            label="Таймаут",
            value=str(int(initial.timeout)) if initial.timeout.is_integer() else str(initial.timeout),
            suffix=ft.Text("сек"),
            keyboard_type=ft.KeyboardType.NUMBER,
            on_change=self._on_field_changed,
            border_radius=10,
            bgcolor=ft.Colors.WHITE,
        )
        self.save_session_checkbox = ft.Checkbox(
            label="Сохранить настройки сессии",
            value=initial.save_session,
            on_change=self._on_field_changed,
        )
        self.advanced_chevron = ft.Icon(
            CHEVRON_COLLAPSED,
            size=16,
            color=ft.Colors.ON_SURFACE,
        )
        advanced_style = ft.ButtonStyle(
            shape=ft.RoundedRectangleBorder(
                radius=ft.BorderRadius(
                    top_left=10, top_right=10, bottom_left=0, bottom_right=0
                )
            ),
            padding=ft.Padding.symmetric(vertical=14),
        )
        self.advanced_button = ft.FilledTonalButton(
            content=ft.Row(
                spacing=8,
                alignment=ft.MainAxisAlignment.CENTER,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[ft.Text("Дополнительно"), self.advanced_chevron],
            ),
            on_click=self._toggle_advanced,
            style=advanced_style,
        )
        self.advanced_content = ft.Container(
            visible=False,
            margin=ft.Margin(top=-4),
            padding=12,
            bgcolor=ft.Colors.GREY_200,
            border_radius=ft.BorderRadius(
                top_left=0, top_right=0, bottom_left=10, bottom_right=10
            ),
            content=ft.Column(
                spacing=12,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[self.api_token, self.timeout, self.save_session_checkbox],
            ),
        )
        self.advanced_tile = ft.Column(
            spacing=0,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=[self.advanced_button, self.advanced_content],
        )

        self.token_status_circle = ft.Container(
            width=10,
            height=10,
            border_radius=5,
            bgcolor=ft.Colors.RED_500,
        )
        self.token_status_row = ft.Row(
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Text(
                    "Токен получен",
                    size=13,
                    color=ft.Colors.ON_SURFACE_VARIANT,
                ),
                self.token_status_circle,
            ],
        )
        self.device_id_status = ft.Text("", size=12, visible=False)
        self.device_id_field = ft.TextField(
            label="ID устройства",
            value="",
            read_only=True,
            border_radius=10,
            height=56,
            content_padding=ft.Padding(left=12, top=12, right=0, bottom=12),
            suffix=ft.IconButton(
                icon=ft.Icons.COPY,
                tooltip="Скопировать ID устройства",
                on_click=self._on_copy_device_id,
                padding=ft.Padding(left=0, top=0, right=0, bottom=0),
                visual_density=ft.VisualDensity.COMPACT,
            ),
        )
        self.login_button = ft.FilledTonalButton(
            "Войти и получить токен",
            icon=ft.Icons.LOGIN,
            on_click=self._login,
            style=TONAL_BUTTON_STYLE,
        )

        form_card = ft.Card(
            elevation=0,
            bgcolor=ft.Colors.SURFACE,
            shape=ft.RoundedRectangleBorder(
                radius=16,
                side=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT),
            ),
            content=ft.Container(
                padding=16,
                content=ft.Column(
                    spacing=14,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    controls=[
                        ft.Text(
                            "Параметры подключения",
                            size=18,
                            weight=ft.FontWeight.W_600,
                        ),
                        self.api_url,
                        self.username_field,
                        self.password_field,
                        self.device_id_field,
                        self.device_id_status,
                        self.token_status_row,
                        self.login_button,
                        self.advanced_tile,
                    ],
                ),
            ),
        )

        self.clear_credentials_button = ft.FilledTonalButton(
            "Удалить учетные данные",
            icon=ft.Icons.DELETE,
            on_click=self._on_clear_credentials,
            style=TONAL_BUTTON_STYLE,
            expand=True,
        )
        self.delete_storage_button = ft.FilledTonalButton(
            "Удалить папку приложения",
            icon=ft.Icons.DELETE,
            on_click=self._on_delete_storage,
            style=TONAL_BUTTON_STYLE,
            expand=True,
        )
        self.show_logs_button = ft.FilledTonalButton(
            "Посмотреть логи",
            icon=ft.Icons.FOLDER,
            on_click=self._on_show_logs,
            style=TONAL_BUTTON_STYLE,
            expand=True,
        )

        service_card = ft.Card(
            elevation=0,
            bgcolor=ft.Colors.SURFACE,
            shape=ft.RoundedRectangleBorder(
                radius=16,
                side=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT),
            ),
            content=ft.Container(
                padding=16,
                content=ft.Column(
                    spacing=8,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    controls=[
                        ft.Text(
                            "Служебные действия",
                            size=16,
                            weight=ft.FontWeight.W_600,
                        ),
                        self.clear_credentials_button,
                        self.delete_storage_button,
                        self.show_logs_button,
                    ],
                ),
            ),
        )

        self.controls = [
            form_card,
            self.modules_card,
            service_card,
        ]
        self._update_token_status()

    def update_destructive_buttons(
        self, *, credentials_present: bool, folder_present: bool
    ) -> None:
        """Блокирует кнопки удаления, если удалять уже нечего."""
        self.clear_credentials_button.disabled = not credentials_present
        self.delete_storage_button.disabled = not folder_present
        for button in (self.clear_credentials_button, self.delete_storage_button):
            button.bgcolor = None if not button.disabled else ft.Colors.GREY_400
        self._safe_update()

    def set_installed_modules(self, names):
        """Запоминает подключённые модули для индикаторов в карточках."""
        self._installed_modules = frozenset(names)

    def reset_credentials(self):
        """Очищает поля формы после удаления сохранённых учётных данных."""
        self._saved = ConnectionSettings()
        self._apply_normalized(self._saved)
        self.update_connection_state(False)

    async def _on_clear_credentials(self, e=None):
        """Передаёт команду удаления учётных данных каркасу приложения."""
        if self.on_clear_credentials is not None:
            await self.on_clear_credentials()

    async def _on_delete_storage(self, e=None):
        """Передаёт команду удаления папки приложения каркасу."""
        if self.on_delete_storage is not None:
            await self.on_delete_storage()

    async def _on_show_logs(self, e=None):
        """Передаёт команду просмотра логов каркасу приложения."""
        if self.on_show_logs is not None:
            await self.on_show_logs()

    def set_identity_status(self, text: str) -> None:
        """Показывает подсказку о копировании ID устройства без лишнего пробела."""
        self.device_id_status.value = text
        self.device_id_status.visible = bool(text)
        self._safe_update()

    def set_device_id(self, device_id: str) -> None:
        """Показывает ID устройства в поле для копирования."""
        self.device_id_field.value = device_id
        self._safe_update()

    async def _on_copy_device_id(self, e=None):
        """Копирует ID устройства в буфер через нативный сервис."""
        device_id = self.device_id_field.value or ""
        if not device_id:
            self.set_identity_status("ID устройства ещё не получен")
            return
        if self.on_copy_device_id is not None:
            result = await self.on_copy_device_id(device_id)
            if result is not False:
                self.set_identity_status("ID устройства скопирован в буфер обмена")

    def has_unsaved_changes(self) -> bool:
        """Возвращает True, если форма отличается от сохранённых настроек."""
        current = ConnectionSettings(
            api_url=self.api_url.value or "",
            api_token=self.api_token.value or "",
            timeout=self._parse_timeout(),
            username=self.username_field.value or "",
            password=self.password_field.value or "",
            save_session=self.save_session_checkbox.value,
        ).normalized()
        return current != self._saved

    def revert(self):
        """Возвращает поля формы к сохранённым значениям."""
        self._apply_normalized(self._saved)

    def _parse_timeout(self) -> float:
        """Разбирает таймаут из поля ввода, при ошибке возвращает сохранённый."""
        timeout_raw = (self.timeout.value or "").strip()
        try:
            return float(timeout_raw)
        except ValueError:
            return self._saved.timeout

    def _read_form(self) -> tuple[ConnectionSettings | None, list[str]]:
        """Читает форму и возвращает настройки вместе со списком ошибок."""
        errors: list[str] = []
        timeout_raw = (self.timeout.value or "").strip()
        try:
            timeout = float(timeout_raw)
        except ValueError:
            errors.append("Таймаут должен быть числом.")
            timeout = 20.0

        settings = ConnectionSettings(
            api_url=self.api_url.value or "",
            api_token=self.api_token.value or "",
            timeout=timeout,
            username=(self.username_field.value or "").strip(),
            password=self.password_field.value or "",
            save_session=bool(self.save_session_checkbox.value),
        )
        errors.extend(settings.validate())
        if errors:
            return None, errors
        return settings.normalized(), []

    def _apply_normalized(self, settings: ConnectionSettings):
        """Заполняет поля формы нормализованными значениями."""
        self.api_url.value = settings.api_url
        self.api_token.value = settings.api_token
        self.timeout.value = (
            str(int(settings.timeout)) if settings.timeout.is_integer() else str(settings.timeout)
        )
        self.username_field.value = settings.username
        self.password_field.value = settings.password
        self.save_session_checkbox.value = settings.save_session
        self._update_token_status()

    def _update_token_status(self):
        """Меняет цвет кружка индикатора по наличию токена."""
        self.token_status_circle.bgcolor = (
            ft.Colors.GREEN_500
            if (self.api_token.value or "").strip()
            else ft.Colors.RED_500
        )

    def _toggle_advanced(self, e=None):
        """Раскрывает или скрывает дополнительные поля настроек."""
        expanded = not self.advanced_content.visible
        self.advanced_content.visible = expanded
        self.advanced_chevron.icon = (
            CHEVRON_EXPANDED if expanded else CHEVRON_COLLAPSED
        )
        self._safe_update()

    def _on_field_changed(self, e=None):
        """Обновляет индикатор токена после ввода."""
        self._update_token_status()
        self._safe_update()

    def save_settings(self) -> bool:
        """Валидирует и сохраняет настройки. Возвращает True при успехе."""
        settings, errors = self._read_form()
        if errors:
            return False

        self._apply_normalized(settings)
        self._saved = settings
        self._safe_update()
        if self.on_save:
            self.on_save(settings)
        return True

    async def _login(self, e):
        """Получает токен по логину и паролю и сохраняет его в настройках."""
        settings, errors = self._read_form()
        if errors:
            return

        username = (self.username_field.value or "").strip()
        password = self.password_field.value or ""
        if not username or not password:
            return
        if self.on_login is None:
            return

        self.login_button.disabled = True

        try:
            result = await self.on_login(settings, username, password)
        except Exception:
            return
        finally:
            self.login_button.disabled = False
            self.update()

        if not result.ok:
            return

        self.api_token.value = result.access_token
        self.save_settings()

    def set_modules_info(self, modules_info: dict, capabilities: list | None = None):
        """Обновляет информацию о модулях в интерфейсе."""
        self.modules_loading_text.visible = False
        self.modules_list.controls = []

        if not modules_info:
            self.modules_list.controls.append(
                ft.Text(
                    "Нет информации о модулях.",
                    size=14,
                    color=ft.Colors.ON_SURFACE_VARIANT,
                )
            )
        else:
            # Общая информация
            total = modules_info.get("total", 0)
            present = modules_info.get("present", 0)
            connected = len(self._installed_modules)

            self.modules_list.controls.append(
                ft.Text(
                    f"Всего модулей: {total} (на сервере: {present}, подключено: {connected})",
                    size=14,
                    color=ft.Colors.ON_SURFACE_VARIANT,
                )
            )

            # Информация о каждом модуле
            for module in modules_info.get("modules", []):
                module_card = self._build_module_info_card(module)
                self.modules_list.controls.append(module_card)

        self.modules_card.visible = True
        self.refresh_modules_button.disabled = False
        self._safe_update()

    def update_connection_state(self, has_connection: bool):
        """Блокирует кнопку и управляет видимостью карточки по подключению."""
        self.refresh_modules_button.disabled = not has_connection
        self.modules_card.visible = has_connection
        self._safe_update()

    def _build_module_info_card(self, module: dict):
        """Строит карточку с информацией о модуле."""
        connected = module.get("name", "") in self._installed_modules
        status_color = ft.Colors.GREEN_500 if connected else ft.Colors.GREY_400
        status_dot = ft.Container(
            width=12,
            height=12,
            border_radius=6,
            bgcolor=status_color,
            tooltip="Подключён" if connected else "Не подключён",
        )

        card = ft.Container(
            padding=12,
            bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
            border_radius=8,
            content=ft.Column(
                spacing=4,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Text(
                                module.get("title", module.get("name", "Без названия")),
                                size=14,
                                weight=ft.FontWeight.W_600,
                            ),
                            status_dot,
                        ],
                    ),
                    ft.Text(
                        module.get("description", ""),
                        size=12,
                        color=ft.Colors.ON_SURFACE_VARIANT,
                    ),
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Text(
                                f"Версия: {module.get('version', 'unknown')}",
                                size=11,
                                color=ft.Colors.ON_SURFACE_VARIANT,
                            ),
                            ft.Text(
                                f"Эндпоинтов: {module.get('endpoints_count', 0)}",
                                size=11,
                                color=ft.Colors.ON_SURFACE_VARIANT,
                            ),
                        ],
                    ),
                ],
            ),
        )
        return card

    async def _on_refresh_modules(self, e):
        """Обновляет информацию о модулях."""
        # Проверяем, заблокирована ли кнопка
        if self.refresh_modules_button.disabled:
            return
            
        # Проверяем, есть ли подключение перед обновлением
        if not (self._saved.api_url and self._saved.api_token):
            self.modules_loading_text.value = "Нет подключения к серверу"
            self.modules_loading_text.visible = True
            self._safe_update()
            return
            
        if self.on_refresh_modules:
            self.modules_loading_text.visible = True
            self.refresh_modules_button.disabled = True
            self._safe_update()
            
            try:
                await self.on_refresh_modules()
            except Exception:
                self.modules_loading_text.value = "Ошибка при загрузке информации о модулях."
            finally:
                self.modules_loading_text.visible = False
                self.refresh_modules_button.disabled = False
                self._safe_update()

    def _safe_update(self):
        """Обновляет экран, игнорируя ошибку вне активной страницы."""
        try:
            self.update()
        except RuntimeError:
            pass
