"""Генерирует локальный ключ сборки для фоновой регистрации устройств."""

from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PATH = ROOT / "build_key.json"


def b64u(data: bytes) -> str:
    """Кодирует байты в base64url без заполнения."""
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def main() -> None:
    """Создаёт приватный ключ локально и печатает публичный для регистрации."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", type=Path, default=DEFAULT_PATH)
    parser.add_argument("--kid", default="mg-build-1")
    args = parser.parse_args()

    private_key = Ed25519PrivateKey.generate()
    private_raw = private_key.private_bytes(
        serialization.Encoding.Raw,
        serialization.PrivateFormat.Raw,
        serialization.NoEncryption(),
    )
    public_raw = private_key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    payload = {
        "kid": args.kid,
        "private_key": b64u(private_raw),
        "public_key": b64u(public_raw),
    }
    args.path.parent.mkdir(parents=True, exist_ok=True)
    args.path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f" kid: {args.kid}")
    print(f" public_key: {b64u(public_raw)}")
    print(f" приватный ключ: {args.path} (в git не попадает)")
    print(
        "Зарегистрируйте публичный ключ на сервере: "
        "POST /admin/build-keys с X-Admin-Token, "
        'тело {"kid": "...", "pub_key": "...", "label": "MobileGateway"}'
    )


if __name__ == "__main__":
    main()
