"""Генерирует пару Ed25519-ключей для подписи QR-каналов RuStore."""

from __future__ import annotations

import argparse
import base64
import os
import tempfile
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PRIVATE = Path(tempfile.gettempdir()) / "push_channel_private.pem"
DEFAULT_PUBLIC_MODULE = ROOT / "src/core/push_channel_keys.py"


def render_public_module(public_pem: str, key_id: str) -> str:
    """Формирует исходник с публичным ключом и идентификатором ключа."""
    return (
        '"""Публичный ключ проверки подписи QR-конвертов RuStore."""\n\n'
        f'PUBLIC_KEY_ID = "{key_id}"\n'
        '"""Идентификатор ключа в конверте (поле kid)."""\n\n'
        f'PUBLIC_KEY_PEM = """{public_pem}"""\n'
        '"""PEM-представление публичного ключа, встраиваемое в APK."""\n'
    )


def main() -> None:
    """Создаёт приватный ключ во временном файле и публичный в исходниках."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-path", type=Path, default=DEFAULT_PRIVATE)
    parser.add_argument("--public-module", type=Path, default=DEFAULT_PUBLIC_MODULE)
    parser.add_argument("--kid", default="mg1")
    args = parser.parse_args()

    private_key = Ed25519PrivateKey.generate()
    private_pem = private_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    public_pem = private_key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("ascii")

    args.private_path.parent.mkdir(parents=True, exist_ok=True)
    args.private_path.write_bytes(private_pem)
    try:
        os.chmod(args.private_path, 0o600)
    except OSError:
        pass
    args.public_module.write_text(
        render_public_module(public_pem, args.kid), encoding="utf-8"
    )

    encoded_private = base64.b64encode(private_pem).decode("ascii")
    print(f"kid: {args.kid}")
    print(f"Публичный ключ: {args.public_module}")
    print(f"Приватный ключ (НЕ в git): {args.private_path}")
    print("PUSH_CHANNEL_SIGNING_KEY=" + encoded_private)


if __name__ == "__main__":
    main()
