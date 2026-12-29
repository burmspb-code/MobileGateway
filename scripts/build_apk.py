"""Однокомандная сборка APK с подготовкой Flet-расширений."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GENERATED = ROOT / "build/flutter/lib/flet_generated.dart"
EXPECTED_EXTENSIONS = (
    "app_settings.Extension()",
    "qr_scanner.Extension()",
    "rustore_push.Extension()",
    "device_keys.Extension()",
    "clipboard.Extension()",
    "codec_probe.Extension()",
)
"""Расширения, которые обязательно должны попасть в финальную сборку."""


def run(command: list[str]) -> None:
    """Выполняет команду из корня проекта и прерывает сборку при ошибке."""
    result = subprocess.run(command, cwd=ROOT, check=False)
    if result.returncode != 0:
        raise SystemExit(
            f"Команда завершилась с кодом {result.returncode}: {' '.join(command)}"
        )


def verify() -> None:
    """Проверяет регистрацию расширений в сгенерированном Flutter-проекте."""
    if not GENERATED.is_file():
        raise SystemExit(f"Не найден сгенерированный файл: {GENERATED}")
    text = GENERATED.read_text(encoding="utf-8")
    missing = [name for name in EXPECTED_EXTENSIONS if name not in text]
    if missing:
        raise SystemExit("Не зарегистрированы расширения: " + ", ".join(missing))


def main() -> None:
    """Собирает APK: шаблон → расширения → финальная сборка."""
    argparse.ArgumentParser(description="Сборка APK MobileGateway").parse_args()
    os.environ["PYTHONIOENCODING"] = "utf-8"
    os.environ["PIP_NO_CACHE_DIR"] = "1"

    flet = shutil.which("flet")
    if flet is None:
        raise SystemExit("Flet CLI не найден — запустите сборку через `poetry run`")

    run([sys.executable, str(ROOT / "scripts/prepare_build_key.py")])
    run([flet, "build", "apk", "--arch", "arm64-v8a"])
    run([sys.executable, str(ROOT / "scripts/prepare_push.py")])
    run([flet, "build", "apk", "--arch", "arm64-v8a"])
    verify()

    apk = ROOT / "build/apk/mobilegateway.apk"
    if not apk.is_file():
        raise SystemExit(f"APK не создан: {apk}")
    print(f"APK готов: {apk} ({apk.stat().st_size / 1048576:.1f} МБ)")


if __name__ == "__main__":
    main()
