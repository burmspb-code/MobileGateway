"""Окно работы с модулем здоровья сервера."""

import flet as ft


class HealthView(ft.Column):
    """Рабочее окно здоровья: проверки сервиса, списка проверок и безопасности."""

    def __init__(self, on_service, on_checks, on_check, on_security):
        """Собирает кнопки проверок и область вывода состояния."""
        super().__init__()
        self.on_service = on_service
        self.on_checks = on_checks
        self.on_check = on_check
        self.on_security = on_security
        self.expand = True
        self.scroll = ft.ScrollMode.AUTO
        self.spacing = 12
        self.horizontal_alignment = ft.CrossAxisAlignment.STRETCH

        self.result_text = ft.Text(
            "Выберите проверку сервера.",
            size=13,
            color=ft.Colors.BLACK_54,
            selectable=True,
        )
        self.checks_list = ft.Column(spacing=6)
        self.clear_button = ft.FilledButton(
            "Очистить",
            disabled=True,
            bgcolor=ft.Colors.GREY_400,
            color=ft.Colors.WHITE,
            tooltip="Очистить вывод",
            on_click=self._hide_result,
        )

        self.controls = [
            ft.Text("Здоровье сервера", size=20, weight=ft.FontWeight.W_600),
            ft.Text(
                "Самопроверка сервиса, проверки и отчёт безопасности.",
                size=13,
                color=ft.Colors.ON_SURFACE_VARIANT,
            ),
            ft.Row(
                wrap=True,
                controls=[
                    ft.FilledButton(
                        "Проверить сервис",
                        icon=ft.Icons.HEALTH_AND_SAFETY,
                        on_click=self._make_handler(self._show_service),
                    ),
                    ft.FilledButton(
                        "Список проверок",
                        icon=ft.Icons.FACT_CHECK,
                        on_click=self._make_handler(self._show_checks),
                    ),
                    ft.FilledButton(
                        "Отчёт безопасности",
                        icon=ft.Icons.SECURITY,
                        on_click=self._make_handler(self._show_security),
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
                            self.checks_list,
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

    def _set_result(self, message: str, *, error: bool = False):
        """Выводит текстовый результат проверки в окне здоровья."""
        self.result_text.value = message
        self.result_text.color = ft.Colors.RED_900 if error else ft.Colors.BLACK_87
        self.clear_button.disabled = False
        self.clear_button.bgcolor = ft.Colors.RED_700
        self._safe_update()

    def _hide_result(self, e=None):
        """Скрывает состояние и список проверок."""
        self.result_text.value = "Выберите проверку сервера."
        self.result_text.color = ft.Colors.BLACK_54
        self.checks_list.controls = []
        self.clear_button.disabled = True
        self.clear_button.bgcolor = ft.Colors.GREY_400
        self._safe_update()

    def _safe_update(self):
        """Обновляет окно, игнорируя ошибку вне активной страницы."""
        try:
            self.update()
        except RuntimeError:
            pass

    async def _show_service(self):
        """Выполняет публичную самопроверку сервиса."""
        try:
            result = await self.on_service()
        except Exception as error:
            self._set_result(f"Ошибка проверки сервиса: {error}", error=True)
            return
        self.checks_list.controls = []
        self._set_result(result.message, error=not result.ok)

    def _build_check_row(self, check: dict) -> ft.Control:
        """Строит строку проверки с кнопкой выполнения."""
        name = check.get("name", "")
        return ft.Container(
            padding=8,
            bgcolor=ft.Colors.SURFACE,
            border_radius=8,
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    ft.Text(
                        f"{name} · {check.get('type', '')}",
                        size=12,
                        weight=ft.FontWeight.W_600,
                    ),
                    ft.FilledButton(
                        "Выполнить",
                        icon=ft.Icons.PLAY_ARROW,
                        on_click=self._make_handler(self._run_check, name),
                    ),
                ],
            ),
        )

    async def _show_checks(self):
        """Загружает список настроенных проверок."""
        try:
            checks = await self.on_checks()
        except Exception as error:
            self._set_result(f"Ошибка получения проверок: {error}", error=True)
            return
        self.checks_list.controls = (
            [self._build_check_row(check) for check in checks]
            if checks
            else [ft.Text("Проверок нет.", size=12)]
        )
        self._set_result(f"Проверок найдено: {len(checks)}")

    async def _run_check(self, name: str):
        """Выполняет одну проверку и показывает результат."""
        try:
            result = await self.on_check(name)
        except Exception as error:
            self._set_result(f"Ошибка проверки '{name}': {error}", error=True)
            return
        self._set_result(result.message, error=not result.ok)

    def _format_flag(self, value) -> str:
        """Преобразует булево поле отчёта в «да»/«нет»/«неизвестно»."""
        if value is True:
            return "да"
        if value is False:
            return "нет"
        return "неизвестно"

    def _format_security(self, report: dict) -> str:
        """Форматирует отчёт безопасности в читаемый текст."""
        ports = report.get("ports", {})
        firewall = report.get("firewall", {})
        ssh = report.get("ssh", {})
        activity = report.get("activity", {})
        findings = report.get("findings", [])
        lines = [
            f"Статус: {report.get('status', 'unknown')} · "
            f"{'безопасно' if report.get('ok') else 'есть замечания'}",
            f"Проверено: {report.get('checked_at', 'неизвестно')}",
            f"Публичных портов: {ports.get('public_count', 0)}",
            f"Файервол активен: {self._format_flag(firewall.get('active'))}",
            f"SSH: пароль — {self._format_flag(ssh.get('password_auth'))}, "
            f"root — {self._format_flag(ssh.get('permit_root_login'))}",
            f"Ошибок входа: {activity.get('failed_auth', 0)}",
            f"Замечаний: {len(findings)}",
        ]
        for finding in findings[:5]:
            lines.append(
                f"- {finding.get('severity', 'info')}: {finding.get('message', '')}"
            )
        return "\n".join(lines)

    async def _show_security(self):
        """Загружает и показывает отчёт безопасности."""
        try:
            report = await self.on_security()
        except Exception as error:
            self._set_result(f"Ошибка отчёта безопасности: {error}", error=True)
            return
        self.checks_list.controls = []
        self._set_result(self._format_security(report))