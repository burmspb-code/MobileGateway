"""Генерирует модуль с ключом сборки перед сборкой APK."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "build_key.json"
TARGET = ROOT / "src/core/_build_key.py"


def main() -> None:
    """Читает локальный ключ и заменяет сгенерированный модуль константами."""
    if not SOURCE.is_file():
        raise SystemExit(
            f"Нет {SOURCE}. Создайте его: poetry run python scripts/generate_build_key.py"
        )
    data = json.loads(SOURCE.read_text(encoding="utf-8"))
    kid = str(data.get("kid", "") or "")
    private_key = str(data.get("private_key", "") or "")
    if not kid or not private_key:
        raise SystemExit(f"В {SOURCE} нет kid или private_key")
    TARGET.write_text(
        '"""Локальный ключ сборки, созданный scripts/prepare_build_key.py."""\n\n'
        f'BUILD_KEY_ID = "{kid}"\n'
        '"""Идентификатор ключа сборки, зарегистрированный в identity-сервисе."""\n\n'
        f'BUILD_PRIVATE_KEY_B64 = "{private_key}"\n'
        '"""Приватный Ed25519-ключ в base64url; в git не попадает."""\n',
        encoding="utf-8",
    )
    print(f"Ключ сборки {kid} подготовлен для APK")


if __name__ == "__main__":
    main()
