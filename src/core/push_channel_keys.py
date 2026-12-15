"""Ключи и встроенный реестр провайдеров уведомлений."""

ROOT_KEY_ID = "mg-root"
"""Идентификатор root-ключа, которым подписывается реестр провайдеров."""

ROOT_PUBLIC_KEY_PEM = """-----BEGIN PUBLIC KEY-----
MCowBQYDK2VwAyEAZkBI56HNIiCM4Ox8MfWoHdU5Z7lD8fUv70Lq5A99bMk=
-----END PUBLIC KEY-----
"""
"""Публичный root-ключ проверки реестра, встраиваемый в APK."""

FALLBACK_REGISTRY = {
    "providers": {
        "daily_journal": {
            "sender": "Daily Journal",
            "kid": "dj-2026-1",
            "public_key_pem": """-----BEGIN PUBLIC KEY-----
MCowBQYDK2VwAyEAay6fHZH6XftSDpIRMOs0kbhfbUP92yWfTS2JoWabk/M=
-----END PUBLIC KEY-----
""",
            "allowed_endpoints": ["journal.mibdev.crazedns.ru"],
        }
    },
    "sig": (
        "7eCioV7k0hyH70A4l-aIU7sRC9D_jijKkY7cjBjLE5mINCqoE4HC2oo"
        "Xzgwyduj484MeT860kdYz5eJuz9pEBA"
    ),
}
"""Подписанный root-ключом реестр провайдеров, встроенный в APK как fallback."""
