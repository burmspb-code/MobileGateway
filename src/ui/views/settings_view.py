"""Экран настроек подключения: ввод, валидация, сохранение и вход."""


import flet as ft

from src.core.config import LOGIN_ENDPOINT, ConnectionSettings


class SettingsView(ft.Column):
    """Экран настроек подключения: ввод, валидация и сохранение."""

    def __init__(self, initial: ConnectionSettings | None = None, on_save=None, on_login=None, on_refresh_modules=None,
                 on_clear_credentials=None, on_delete_storage=None,
                 on_show_logs=None, on_enroll=None, on_pair_request=None,
                 on_pair_confirm=None):
        """Создаёт форму настроек и карточку результата действий."""
        super().__init__()
        self.on_save = on_save
        self.on_login = on_login
        self.on_refresh_modules = on_refresh_modules
        self.on_clear_credentials = on_clear_credentials
        self.on_delete_storage = on_delete_storage
        self.on_show_logs = on_show_logs
        self.on_enroll = on_enroll
        self.on_pair_request = on_pair_request
        self.on_pair_confirm = on_pair_confirm
        self._installed_modules: frozenset[str] = frozenset()
        self.expand = True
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
        self.refresh_modules_button = ft.OutlinedButton(
            "Обновить информацию",
            icon=ft.Icons.REFRESH,
            on_click=self._on_refresh_modules,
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
        self.login_url_hint = ft.Text(
            "",
            size=12,
            color=ft.Colors.ON_SURFACE_VARIANT,
        )
        self.username_field = ft.TextField(
            label="Логин",
            hint_text="Логин для входа в API",
            value=initial.username,
            on_change=self._on_field_changed,
            border_radius=10,
        )
        self.password_field = ft.TextField(
            label="Пароль",
            password=True,
            can_reveal_password=True,
            on_change=self._on_field_changed,
            border_radius=10,
        )
        self.api_token = ft.TextField(
            label="Токен",
            hint_text="Если токен получен вне приложения",
            value=initial.api_token,
            password=True,
            can_reveal_password=True,
            on_change=self._on_field_changed,
            border_radius=10,
        )
        self.timeout = ft.TextField(
            label="Таймаут",
            value=str(int(initial.timeout)) if initial.timeout.is_integer() else str(initial.timeout),
            suffix=ft.Text("сек"),
            keyboard_type=ft.KeyboardType.NUMBER,
            on_change=self._on_field_changed,
            border_radius=10,
        )
        self.save_session_checkbox = ft.Checkbox(
            label="Сохранить настройки сессии",
            value=initial.save_session,
            on_change=self._on_field_changed,
        )
        self.advanced_tile = ft.ExpansionTile(
            title=ft.Text("Дополнительно", size=14),
            subtitle=ft.Text("Токен и таймаут", size=12),
            controls=[
                ft.Column(
                    spacing=16,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    controls=[self.api_token, self.timeout, self.save_session_checkbox],
                )
            ],
            controls_padding=ft.Padding.symmetric(horizontal=16, vertical=12),
        )

        self.token_status_text = ft.Text(
            "Токен не получен — нажмите «Войти и получить токен».",
            size=13,
            color=ft.Colors.ON_SURFACE_VARIANT,
        )

        self.save_button = ft.FilledButton(
            "Сохранить",
            icon=ft.Icons.SAVE,
            on_click=self._save,
            style=ft.ButtonStyle(
                shape=ft.RoundedRectangleBorder(radius=10),
                padding=ft.Padding.symmetric(vertical=14),
            ),
        )
        self.login_button = ft.FilledTonalButton(
            "Войти и получить токен",
            icon=ft.Icons.LOGIN,
            on_click=self._login,
            style=ft.ButtonStyle(
                shape=ft.RoundedRectangleBorder(radius=10),
                padding=ft.Padding.symmetric(vertical=14),
            ),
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
                        self.login_url_hint,
                        ft.Text("Данные для входа", size=14, color=ft.Colors.ON_SURFACE_VARIANT),
                        self.username_field,
                        self.password_field,
                        self.save_button,
                        self.login_button,
                        self.token_status_text,
                        self.advanced_tile,
                    ],
                ),
            ),
        )

        self.clear_credentials_button = ft.OutlinedButton(
            "Удалить учетные данные",
            icon=ft.Icons.DELETE,
            on_click=self._on_clear_credentials,
        )
        self.delete_storage_button = ft.OutlinedButton(
            "Удалить папку приложения",
            icon=ft.Icons.DELETE,
            on_click=self._on_delete_storage,
        )

        self.identity_code = ft.TextField(
            label="Код регистрации устройства",
            text_size=12,
        )
        self.enroll_button = ft.OutlinedButton(
            "Привязать устройство",
            icon=ft.Icons.LINK,
            on_click=self._on_enroll,
        )
        self.pair_code = ft.TextField(
            label="Код связывания второго устройства",
            text_size=12,
        )
        self.pair_request_button = ft.OutlinedButton(
            "Показать свой код",
            icon=ft.Icons.QR_CODE,
            on_click=self._on_pair_request,
        )
        self.pair_confirm_button = ft.OutlinedButton(
            "Подтвердить код",
            icon=ft.Icons.CHECK,
            on_click=self._on_pair_confirm,
        )
        self.identity_status = ft.Text("", size=12)
        self.device_id_text = ft.Text("", size=12, selectable=True)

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
                    controls=[
                        ft.Text(
                            "Служебные действия",
                            size=16,
                            weight=ft.FontWeight.W_600,
                        ),
                        self.clear_credentials_button,
                        self.delete_storage_button,
                        ft.OutlinedButton(
                            "Посмотреть логи",
                            icon=ft.Icons.FOLDER,
                            on_click=self._on_show_logs,
                        ),
                    ],
                ),
            ),
        )

        identity_card = ft.Card(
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
                    controls=[
                        ft.Text(
                            "Устройство и связывание",
                            size=16,
                            weight=ft.FontWeight.W_600,
                        ),
                        self.identity_code,
                        self.enroll_button,
                        self.pair_request_button,
                        self.pair_code,
                        self.pair_confirm_button,
                        ft.Text("ID устройства", size=12, weight=ft.FontWeight.W_600),
                        self.device_id_text,
                        ft.Text(
                            "Укажите этот ID в Daily Journal, которое запрашивает push-канал",
                            size=11,
                            color=ft.Colors.ON_SURFACE_VARIANT,
                        ),
                        self.identity_status,
                    ],
                ),
            ),
        )
        self.controls = [form_card, self.modules_card, identity_card, service_card]
        self._update_login_hint()
        self._update_token_status()
        self.save_button.disabled = not self.has_unsaved_changes()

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
        self.save_button.disabled = True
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
        """Показывает результат операций с удостоверением устройства."""
        self.identity_status.value = text
        self._safe_update()

    def set_device_id(self, device_id: str) -> None:
        """Показывает ID устройства для ручного ввода в Daily Journal."""
        self.device_id_text.value = device_id
        self._safe_update()

    async def _on_enroll(self, e=None):
        """Передаёт код регистрации identity-сервису."""
        code = (self.identity_code.value or "").strip()
        if not code:
            self.set_identity_status("Введите код регистрации")
            return
        self.set_identity_status("Привязка устройства...")
        if self.on_enroll is not None:
            await self.on_enroll(code)

    async def _on_pair_request(self, e=None):
        """Запрашивает короткий код для связывания этого устройства."""
        self.set_identity_status("Запрос кода связывания...")
        if self.on_pair_request is not None:
            await self.on_pair_request()

    async def _on_pair_confirm(self, e=None):
        """Подтверждает код другого устройства."""
        code = (self.pair_code.value or "").strip()
        if not code:
            self.set_identity_status("Введите код связывания")
            return
        self.set_identity_status("Подтверждение кода...")
        if self.on_pair_confirm is not None:
            await self.on_pair_confirm(code)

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
        self.save_button.disabled = True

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
        self._update_login_hint()
        self.api_token.value = settings.api_token
        self.timeout.value = (
            str(int(settings.timeout)) if settings.timeout.is_integer() else str(settings.timeout)
        )
        self.username_field.value = settings.username
        self.password_field.value = settings.password
        self.save_session_checkbox.value = settings.save_session
        self._update_token_status()

    def _update_token_status(self):
        """Показывает факт наличия токена, не выводя само его значение."""
        if (self.api_token.value or "").strip():
            self.token_status_text.value = "Токен получен, действует 30 дней."
            self.token_status_text.color = ft.Colors.ON_SURFACE
        else:
            self.token_status_text.value = "Токен не получен — нажмите «Войти и получить токен»."
            self.token_status_text.color = ft.Colors.ON_SURFACE_VARIANT

    def _on_field_changed(self, e=None):
        """Обновляет подсказку и состояние кнопки сохранения после ввода."""
        self._update_login_hint()
        self.save_button.disabled = not self.has_unsaved_changes()
        self._safe_update()

    def _update_login_hint(self):
        """Показывает итоговый адрес входа, который получится из адреса сервера."""
        base = ConnectionSettings(api_url=self.api_url.value or "").normalized().api_url
        if base:
            self.login_url_hint.value = f"Адрес входа: {base}{LOGIN_ENDPOINT}"
        else:
            self.login_url_hint.value = (
                "Укажите адрес сервера без пути API — путь входа добавится автоматически."
            )

    def save_settings(self) -> bool:
        """Валидирует и сохраняет настройки. Возвращает True при успехе."""
        settings, errors = self._read_form()
        if errors:
            return False

        self._apply_normalized(settings)
        self._saved = settings
        self.save_button.disabled = True
        self._safe_update()
        if self.on_save:
            self.on_save(settings)
        return True

    def _save(self, e):
        """Обработчик кнопки сохранения настроек."""
        self.save_settings()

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
