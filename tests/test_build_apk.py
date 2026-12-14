"""Тесты проверки однокомандной сборки APK."""

import pytest

from scripts import build_apk


def test_verify_requires_generated_file(monkeypatch, tmp_path):
    """Без сгенерированного проекта сборка не считается готовой."""
    monkeypatch.setattr(build_apk, "GENERATED", tmp_path / "flet_generated.dart")
    with pytest.raises(SystemExit):
        build_apk.verify()


def test_verify_requires_all_extensions(monkeypatch, tmp_path):
    """Отсутствие хотя бы одного расширения прерывает сборку."""
    generated = tmp_path / "flet_generated.dart"
    generated.write_text(build_apk.EXPECTED_EXTENSIONS[0], encoding="utf-8")
    monkeypatch.setattr(build_apk, "GENERATED", generated)
    with pytest.raises(SystemExit):
        build_apk.verify()


def test_verify_accepts_registered_extensions(monkeypatch, tmp_path):
    """Все расширения зарегистрированы — проверка проходит."""
    generated = tmp_path / "flet_generated.dart"
    generated.write_text(
        "\n".join(build_apk.EXPECTED_EXTENSIONS), encoding="utf-8"
    )
    monkeypatch.setattr(build_apk, "GENERATED", generated)
    build_apk.verify()
