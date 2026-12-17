"""Тесты служебных кнопок и индикатора подключения модулей."""

import asyncio

import flet as ft

from src.ui.views.settings_view import SettingsView


def test_device_id_is_shown_and_selectable():
    """ID устройства показывается в настройках как выделяемый текст."""
    view = SettingsView()
    view.set_device_id("dev_" + "a" * 32)
    assert view.device_id_text.value == "dev_" + "a" * 32
    assert view.device_id_text.selectable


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

    copied: list[str] = []

    async def copy(device_id: str):
        """Имитирует копирование ID устройства."""
        copied.append(device_id)

    view = SettingsView(
        on_clear_credentials=clear,
        on_delete_storage=delete,
        on_show_logs=show,
        on_copy_device_id=copy,
    )
    buttons = [
        control
        for control in view.controls[-1].content.content.controls
        if isinstance(control, ft.OutlinedButton)
    ]
    assert [button.content for button in buttons] == [
        "Удалить учетные данные",
        "Удалить папку приложения",
        "Посмотреть логи",
        "Скопировать ID устройства",
    ]
    assert buttons[0].icon == ft.Icons.DELETE
    assert buttons[1].icon == ft.Icons.DELETE
    assert buttons[2].icon == ft.Icons.FOLDER

    view.set_device_id("dev_" + "a" * 32)
    asyncio.run(buttons[0].on_click(None))
    asyncio.run(buttons[1].on_click(None))
    asyncio.run(buttons[2].on_click(None))
    asyncio.run(buttons[3].on_click(None))
    assert cleared == ["credentials"]
    assert deleted == ["storage"]
    assert shown == ["logs"]
    assert copied == ["dev_" + "a" * 32]


def test_save_button_tracks_unsaved_changes():
    """Кнопка сохранения активна только при изменениях в форме."""
    view = SettingsView()
    assert view.save_button.disabled

    view.api_url.value = "https://example.test"
    view._on_field_changed()
    assert not view.save_button.disabled

    assert view.save_settings()
    assert view.save_button.disabled


def test_saved_username_is_prefilled_and_save_stays_disabled():
    """Сохранённый логин подставляется в поле, кнопка сохранения не активна."""
    from src.core.config import ConnectionSettings

    view = SettingsView(
        initial=ConnectionSettings(
            api_url="https://example.test", api_token="token", username="operator"
        )
    )

    assert view.username_field.value == "operator"
    assert not view.has_unsaved_changes()
    assert view.save_button.disabled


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
