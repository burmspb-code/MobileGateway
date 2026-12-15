"""Генерирует пару Ed25519-ключей для подписи конвертов провайдера уведомлений."""

from __future__ import annotations

import argparse
import base64
import os
import tempfile
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

DEFAULT_PRIVATE = Path(tempfile.gettempdir()) / "push_channel_private.pem"


def main() -> None:
    """Создаёт приватный ключ во временном файле и печатает публичный."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-path", type=Path, default=DEFAULT_PRIVATE)
    parser.add_argument("--kid", default="dj-2026-1")
    parser.add_argument("--provider-id", default="daily_journal")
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

    encoded_private = base64.b64encode(private_pem).decode("ascii")
    print(f"provider: {args.provider_id}")
    print(f"kid: {args.kid}")
    print("Публичный ключ для записи реестра:")
    print(public_pem)
    print(f"Приватный ключ (НЕ в git): {args.private_path}")
    print("PUSH_CHANNEL_SIGNING_KEY=" + encoded_private)
    print("Реестр нужно подписать root-ключом и встроить в src/core/push_channel_keys.py")


if __name__ == "__main__":
    main()
