"""Тесты служебных кнопок и индикатора подключения модулей."""

import asyncio

import flet as ft

from src.ui.styles import APP_BG, CHEVRON_COLLAPSED, CHEVRON_EXPANDED
from src.ui.views.settings_view import SettingsView


def test_device_id_field_copies_to_clipboard():
    """ID устройства показывается в поле с кнопкой копирования и подсказкой."""
    copied: list[str] = []

    async def copy(device_id: str):
        """Имитирует копирование ID устройства."""
        copied.append(device_id)

    view = SettingsView(on_copy_device_id=copy)
    device_id = "dev_" + "a" * 32
    view.set_device_id(device_id)
    assert view.device_id_field.value == device_id
    assert view.device_id_field.read_only
    assert view.device_id_field.border_radius == 10
    assert view.device_id_field.height == view.password_field.height
    assert view.device_id_field.height == view.username_field.height
    assert view.device_id_field.content_padding.right == 0
    copy_button = view.device_id_field.suffix
    assert isinstance(copy_button, ft.IconButton)
    assert copy_button.icon == ft.Icons.COPY
    assert copy_button.padding.right == 0
    form = view.controls[0].content.content.controls
    assert not any(
        isinstance(control, ft.Text)
        and control.value
        in ("Данные для входа", "Укажите адрес сервера без пути API — путь входа добавится автоматически.")
        for control in form
    )

    assert not view.device_id_status.visible  # не создаёт пустой пробел
    asyncio.run(copy_button.on_click(None))
    assert copied == [device_id]
    assert view.device_id_status.visible
    assert view.device_id_status.value == "ID устройства скопирован в буфер обмена"


def test_module_info_uses_installed_indicator():
    """Индикатор зелёный только у подключённого модуля."""
    view = SettingsView()
    view.set_installed_modules(["camera"])
    view.set_modules_info(
        {
            "total": 2,
            "present": 2,
            "enabled": 2,
            "modules": [
                {"name": "camera", "title": "Камера", "enabled": True},
                {"name": "health", "title": "Здоровье", "enabled": True},
            ],
        }
    )

    assert "подключено: 1" in view.modules_list.controls[0].value
    camera_dot = view.modules_list.controls[1].content.controls[0].controls[1]
    health_dot = view.modules_list.controls[2].content.controls[0].controls[1]
    assert isinstance(camera_dot, ft.Container)
    assert camera_dot.bgcolor == ft.Colors.GREEN_500
    assert camera_dot.tooltip == "Подключён"
    assert health_dot.bgcolor == ft.Colors.GREY_400
    assert health_dot.tooltip == "Не подключён"


def test_service_buttons_call_callbacks():
    """Кнопки удаления данных и папки вызывают свои колбэки."""
    cleared = []
    deleted = []
    shown = []

    async def clear():
        """Имитирует удаление учётных данных."""
        cleared.append("credentials")

    async def delete():
        """Имитирует удаление папки приложения."""
        deleted.append("storage")

    async def show():
        """Имитирует открытие просмотра логов."""
        shown.append("logs")

    view = SettingsView(
        on_clear_credentials=clear,
        on_delete_storage=delete,
        on_show_logs=show,
    )
    buttons = [
        control
        for control in view.controls[-1].content.content.controls
        if isinstance(control, ft.FilledTonalButton)
    ]
    assert [button.content for button in buttons] == [
        "Удалить учетные данные",
        "Удалить папку приложения",
        "Посмотреть логи",
    ]
    assert buttons[0].icon == ft.Icons.DELETE
    assert buttons[1].icon == ft.Icons.DELETE
    assert buttons[2].icon == ft.Icons.FOLDER
    assert all(button.style == view.login_button.style for button in buttons)
    assert all(button.expand is True for button in buttons)

    asyncio.run(buttons[0].on_click(None))
    asyncio.run(buttons[1].on_click(None))
    asyncio.run(buttons[2].on_click(None))
    assert cleared == ["credentials"]
    assert deleted == ["storage"]
    assert shown == ["logs"]


def test_unsaved_changes_and_save_settings():
    """Форма отслеживает изменения и сохраняет их через save_settings()."""
    view = SettingsView()
    assert not view.has_unsaved_changes()
    assert not hasattr(view, "save_button")

    view.api_url.value = "https://example.test"
    view._on_field_changed()
    assert view.has_unsaved_changes()

    assert view.save_settings()
    assert not view.has_unsaved_changes()


def test_saved_username_is_prefilled():
    """Сохранённый логин подставляется в поле без признака изменений."""
    from src.core.config import ConnectionSettings

    view = SettingsView(
        initial=ConnectionSettings(
            api_url="https://example.test", api_token="token", username="operator"
        )
    )

    assert view.username_field.value == "operator"
    assert not view.has_unsaved_changes()


def test_token_status_and_advanced_toggle():
    """Индикатор токена красный/зелёный, «Дополнительно» раскрывает поля."""
    view = SettingsView()
    form = view.controls[0].content.content.controls
    assert form.index(view.token_status_row) > form.index(view.device_id_field)
    assert view.token_status_row.controls[0].value == "Токен получен"
    assert view.token_status_circle.bgcolor == ft.Colors.RED_500

    view.api_token.value = "token"
    view._on_field_changed()
    assert view.token_status_circle.bgcolor == ft.Colors.GREEN_500

    assert view.advanced_content.bgcolor == ft.Colors.GREY_200
    assert view.advanced_content.margin.top == -4
    assert view.advanced_button.content.alignment == ft.MainAxisAlignment.CENTER
    assert view.advanced_button.content.controls[0].value == "Дополнительно"
    assert view.advanced_button.content.controls[1] is view.advanced_chevron
    assert view.api_token.bgcolor == ft.Colors.WHITE
    assert view.timeout.bgcolor == ft.Colors.WHITE
    assert view.advanced_chevron.icon == CHEVRON_COLLAPSED
    assert not view.advanced_content.visible
    view.advanced_button.on_click(None)
    assert view.advanced_content.visible
    assert view.advanced_chevron.icon == CHEVRON_EXPANDED
    view.advanced_button.on_click(None)
    assert not view.advanced_content.visible
    assert view.advanced_chevron.icon == CHEVRON_COLLAPSED
    assert APP_BG == "#008080"
    assert view.bgcolor == APP_BG
    assert view.refresh_modules_button.style == view.login_button.style


def test_destructive_buttons_can_be_disabled():
    """После удаления кнопки становятся серыми и неактивными."""
    view = SettingsView()
    view.update_destructive_buttons(
        credentials_present=False, folder_present=False
    )
    assert view.clear_credentials_button.disabled
    assert view.delete_storage_button.disabled
    assert view.clear_credentials_button.bgcolor == ft.Colors.GREY_400

    view.update_destructive_buttons(
        credentials_present=True, folder_present=True
    )
    assert not view.clear_credentials_button.disabled
    assert not view.delete_storage_button.disabled


def test_reset_credentials_clears_form():
    """После удаления данных форма пуста и карточка модулей скрыта."""
    from src.core.config import ConnectionSettings

    view = SettingsView(
        initial=ConnectionSettings(api_url="https://example.test", api_token="token")
    )
    view.reset_credentials()

    assert view.api_url.value == ""
    assert view.api_token.value == ""
    assert not view.modules_card.visible
