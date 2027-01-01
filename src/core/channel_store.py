"""Локальное хранилище каналов RuStore Push и истории сообщений в SQLite."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from src.core import storage_paths

DB_NAME = "push_history.sqlite"
"""Имя файла базы истории уведомлений внутри скрытой папки .push_db."""

MAX_HISTORY = 50
"""Оставлено для совместимости: лимит теперь управляется вручную, а не обрезкой."""


@dataclass
class ChannelRecord:
    """Сохранённый канал уведомлений одного независимого провайдера."""

    sender: str
    """Имя отправителя, отображаемое на кнопке."""

    topic: str
    """Секретный топик RuStore, полученный ответом confirm."""

    provider_id: str = ""
    """Идентификатор провайдера из универсального конверта."""

    account_id: str = ""
    """Идентификатор учётной записи, если его передал сервер."""

    status: str = "active"
    """Статус канала: active или отключённый."""

    created_at: str = field(
        default_factory=lambda: datetime.now(UTC).isoformat()
    )
    """Время создания канала в формате ISO 8601."""

    @classmethod
    def from_dict(cls, data: dict) -> ChannelRecord:
        """Восстанавливает запись канала из сохранённого JSON."""
        return cls(
            sender=str(data.get("sender", "")),
            provider_id=str(data.get("providerId", data.get("provider_id", ""))),
            topic=str(data.get("topic", "")),
            account_id=str(data.get("accountId", data.get("account_id", ""))),
            status=str(data.get("status", "active")),
            created_at=str(data.get("createdAt", data.get("created_at", "")))
            or datetime.now(UTC).isoformat(),
        )

    def to_dict(self) -> dict:
        """Возвращает запись в формате, описанном в контракте."""
        return {
            "providerId": self.provider_id,
            "sender": self.sender,
            "topic": self.topic,
            "accountId": self.account_id,
            "status": self.status,
            "createdAt": self.created_at,
        }


class ChannelStore:
    """Хранит каналы и историю сообщений в локальной базе SQLite."""

    FILE_NAME = "push_channels.json"
    """Имя устаревшего JSON-файла для одноразовой миграции."""

    _SCHEMA = """
        CREATE TABLE IF NOT EXISTS meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS channels (
            topic TEXT PRIMARY KEY,
            sender TEXT NOT NULL,
            provider_id TEXT NOT NULL,
            account_id TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'active',
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS messages (
            id TEXT PRIMARY KEY,
            topic TEXT NOT NULL,
            provider_id TEXT NOT NULL DEFAULT '',
            sender TEXT NOT NULL DEFAULT '',
            task_id TEXT NOT NULL DEFAULT '',
            deadline TEXT NOT NULL DEFAULT '',
            type TEXT NOT NULL DEFAULT '',
            title TEXT NOT NULL DEFAULT '',
            body TEXT NOT NULL DEFAULT '',
            received_at TEXT NOT NULL,
            extra_json TEXT NOT NULL DEFAULT '{}'
        );
        CREATE INDEX IF NOT EXISTS idx_messages_topic_time
            ON messages(topic, received_at DESC);
        CREATE INDEX IF NOT EXISTS idx_messages_provider
            ON messages(provider_id, received_at DESC);
        CREATE INDEX IF NOT EXISTS idx_messages_time
            ON messages(received_at DESC);
    """

    def __init__(self, path: Path | str | None = None):
        """Открывает базу, создаёт схему и при необходимости мигрирует JSON."""
        if path is None:
            self.path = storage_paths.push_db_dir() / DB_NAME
            legacy = storage_paths.private_root() / self.FILE_NAME
        else:
            target = Path(path)
            if target.suffix == ".sqlite":
                self.path = target
                legacy = target.parent / self.FILE_NAME
            else:
                self.path = target.parent / DB_NAME
                legacy = target
        self._legacy_path = legacy
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as conn:
            conn.executescript(self._SCHEMA)
        self._migrate_legacy()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        """Открывает соединение с WAL отключённым и закрывает после операции."""
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @staticmethod
    def message_id(topic: str, message: dict) -> str:
        """Возвращает стабильный ID сообщения по ключу дедупликации."""
        raw = "|".join(
            (
                topic,
                str(message.get("task_id", "")),
                str(message.get("deadline", "")),
            )
        )
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()

    @staticmethod
    def _row_to_message(row: sqlite3.Row) -> dict:
        """Преобразует строку SQLite в словарь сообщения для UI."""
        try:
            extra = json.loads(row["extra_json"] or "{}")
        except ValueError:
            extra = {}
        if not isinstance(extra, dict):
            extra = {}
        return {
            "id": row["id"],
            "topic": row["topic"],
            "provider_id": row["provider_id"],
            "sender": row["sender"],
            "task_id": row["task_id"],
            "deadline": row["deadline"],
            "type": row["type"],
            "title": row["title"],
            "body": row["body"],
            "received_at": row["received_at"],
            **extra,
        }

    def _migrate_legacy(self) -> None:
        """Переносит каналы и историю из push_channels.json один раз."""
        with self._connection() as conn:
            migrated = conn.execute(
                "SELECT value FROM meta WHERE key = 'migrated'"
            ).fetchone()
            if migrated is not None:
                return
            if self._legacy_path.is_file():
                try:
                    data = json.loads(self._legacy_path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    data = {}
                channels = [
                    ChannelRecord.from_dict(item)
                    for item in data.get("channels", [])
                    if isinstance(item, dict)
                    and (item.get("providerId") or item.get("provider_id"))
                    and item.get("sender")
                    and item.get("topic")
                ] if isinstance(data.get("channels"), list) else []
                raw_messages = data.get("messages", {})
                for channel in channels:
                    conn.execute(
                        "INSERT OR REPLACE INTO channels "
                        "(topic, sender, provider_id, account_id, status, created_at) "
                        "VALUES (?, ?, ?, ?, ?, ?)",
                        (
                            channel.topic,
                            channel.sender,
                            channel.provider_id,
                            channel.account_id,
                            channel.status,
                            channel.created_at,
                        ),
                    )
                    if not isinstance(raw_messages, dict):
                        continue
                    for item in raw_messages.get(channel.topic, []):
                        if not isinstance(item, dict):
                            continue
                        self._insert_message(conn, channel.topic, item, channel)
                renamed = self._legacy_path.with_name(
                    self._legacy_path.name + ".migrated"
                )
                try:
                    self._legacy_path.replace(renamed)
                except OSError:
                    pass
            conn.execute("INSERT INTO meta (key, value) VALUES ('migrated', '1')")

    def _insert_message(
        self,
        conn: sqlite3.Connection,
        topic: str,
        message: dict,
        channel: ChannelRecord | None = None,
    ) -> bool:
        """Вставляет сообщение, отбрасывая повтор по стабильному ID."""
        message_id = self.message_id(topic, message)
        known = {
            "topic", "sender", "task_id", "deadline", "type", "title", "body",
            "id", "provider_id", "received_at",
        }
        extra = {k: v for k, v in message.items() if k not in known}
        received_at = str(
            message.get("received_at") or datetime.now(UTC).isoformat()
        )
        cursor = conn.execute(
            "INSERT OR IGNORE INTO messages "
            "(id, topic, provider_id, sender, task_id, deadline, type, title, "
            " body, received_at, extra_json) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                message_id,
                topic,
                (channel.provider_id if channel else "") or str(message.get("provider_id", "")),
                (channel.sender if channel else "") or str(message.get("sender", "")),
                str(message.get("task_id", "")),
                str(message.get("deadline", "")),
                str(message.get("type", "")),
                str(message.get("title", "")),
                str(message.get("body", "")),
                received_at,
                json.dumps(extra, ensure_ascii=False),
            ),
        )
        return cursor.rowcount > 0

    def channels(self) -> list[ChannelRecord]:
        """Возвращает копию списка всех сохранённых каналов."""
        with self._connection() as conn:
            rows = conn.execute("SELECT * FROM channels").fetchall()
        return [
            ChannelRecord(
                sender=row["sender"],
                topic=row["topic"],
                provider_id=row["provider_id"],
                account_id=row["account_id"],
                status=row["status"],
                created_at=row["created_at"],
            )
            for row in rows
        ]

    def active_channels(self) -> list[ChannelRecord]:
        """Возвращает каналы, которые нужно переподписать при запуске."""
        return [channel for channel in self.channels() if channel.status == "active"]

    def get_by_topic(self, topic: str) -> ChannelRecord | None:
        """Находит канал по топику; именно топик определяет источник push."""
        with self._connection() as conn:
            row = conn.execute(
                "SELECT * FROM channels WHERE topic = ?", (topic,)
            ).fetchone()
        return self._from_row(row) if row is not None else None

    def get_by_sender(self, sender: str) -> ChannelRecord | None:
        """Находит текущий канал отправителя по имени."""
        with self._connection() as conn:
            row = conn.execute(
                "SELECT * FROM channels WHERE sender = ?", (sender,)
            ).fetchone()
        return self._from_row(row) if row is not None else None

    def get_by_provider(self, provider_id: str) -> ChannelRecord | None:
        """Находит канал независимого провайдера по его идентификатору."""
        with self._connection() as conn:
            row = conn.execute(
                "SELECT * FROM channels WHERE provider_id = ?", (provider_id,)
            ).fetchone()
        return self._from_row(row) if row is not None else None

    @staticmethod
    def _from_row(row: sqlite3.Row) -> ChannelRecord:
        """Собирает ChannelRecord из строки таблицы channels."""
        return ChannelRecord(
            sender=row["sender"],
            topic=row["topic"],
            provider_id=row["provider_id"],
            account_id=row["account_id"],
            status=row["status"],
            created_at=row["created_at"],
        )

    @staticmethod
    def _same_source(channel: ChannelRecord, record: ChannelRecord) -> bool:
        """Сравнивает каналы по провайдеру, а при его отсутствии — по отправителю."""
        if channel.provider_id and record.provider_id:
            return channel.provider_id == record.provider_id
        return channel.sender == record.sender

    def upsert(self, record: ChannelRecord) -> str | None:
        """Заменяет канал провайдера, перенося историю на новый топик."""
        with self._connection() as conn:
            rows = conn.execute("SELECT * FROM channels").fetchall()
            existing = next(
                (
                    row
                    for row in rows
                    if self._same_source(self._from_row(row), record)
                ),
                None,
            )
            old_topic = None
            if existing is not None:
                old_topic = existing["topic"]
                account_changed = bool(
                    existing["account_id"]
                    and record.account_id
                    and existing["account_id"] != record.account_id
                )
                if account_changed and record.provider_id:
                    conn.execute(
                        "DELETE FROM messages WHERE provider_id = ? "
                        "OR (provider_id = '' AND json_extract(extra_json, '$.provider') = ?)",
                        (record.provider_id, record.provider_id),
                    )
                conn.execute("DELETE FROM channels WHERE topic = ?", (old_topic,))
            conn.execute(
                "INSERT INTO channels "
                "(topic, sender, provider_id, account_id, status, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    record.topic,
                    record.sender,
                    record.provider_id,
                    record.account_id,
                    record.status,
                    record.created_at,
                ),
            )
            if record.provider_id:
                rows = conn.execute(
                    "SELECT * FROM messages WHERE (provider_id = ? OR "
                    "      (provider_id = '' AND json_extract(extra_json, '$.provider') = ?)) "
                    "AND topic != ?",
                    (record.provider_id, record.provider_id, record.topic),
                ).fetchall()
                for row in rows:
                    new_id = self.message_id(
                        record.topic,
                        {"task_id": row["task_id"], "deadline": row["deadline"]},
                    )
                    if new_id == row["id"]:
                        continue
                    try:
                        conn.execute(
                            "UPDATE messages SET id = ?, topic = ?, provider_id = ?, "
                            "sender = ? WHERE id = ?",
                            (
                                new_id,
                                record.topic,
                                record.provider_id,
                                record.sender,
                                row["id"],
                            ),
                        )
                    except sqlite3.IntegrityError:
                        conn.execute("DELETE FROM messages WHERE id = ?", (row["id"],))
        return old_topic

    def remove(self, topic: str) -> ChannelRecord | None:
        """Удаляет канал вместе с историей и возвращает удалённую запись."""
        with self._connection() as conn:
            row = conn.execute(
                "SELECT * FROM channels WHERE topic = ?", (topic,)
            ).fetchone()
            if row is None:
                return None
            removed = self._from_row(row)
            conn.execute("DELETE FROM channels WHERE topic = ?", (topic,))
            conn.execute("DELETE FROM messages WHERE topic = ?", (topic,))
        return removed

    def add_message(self, topic: str, message: dict) -> bool:
        """Добавляет сообщение, отбрасывая повтор по (topic, task_id, deadline)."""
        with self._connection() as conn:
            row = conn.execute(
                "SELECT * FROM channels WHERE topic = ?", (topic,)
            ).fetchone()
            channel = self._from_row(row) if row is not None else None
            return self._insert_message(conn, topic, message, channel)

    def history(self, topic: str) -> list[dict]:
        """Возвращает историю сообщений канала от новых к старым."""
        with self._connection() as conn:
            rows = conn.execute(
                "SELECT * FROM messages WHERE topic = ? ORDER BY received_at DESC",
                (topic,),
            ).fetchall()
        return [self._row_to_message(row) for row in rows]

    def get_message(self, message_id: str) -> dict | None:
        """Возвращает одно сообщение по стабильному ID."""
        with self._connection() as conn:
            row = conn.execute(
                "SELECT * FROM messages WHERE id = ?", (message_id,)
            ).fetchone()
        return self._row_to_message(row) if row is not None else None

    def delete_message(self, message_id: str) -> bool:
        """Удаляет одно сообщение по ID."""
        with self._connection() as conn:
            cursor = conn.execute("DELETE FROM messages WHERE id = ?", (message_id,))
        return cursor.rowcount > 0

    def delete_messages(self, message_ids: list[str]) -> int:
        """Удаляет несколько сообщений по списку ID."""
        if not message_ids:
            return 0
        placeholders = ",".join("?" for _ in message_ids)
        with self._connection() as conn:
            cursor = conn.execute(
                f"DELETE FROM messages WHERE id IN ({placeholders})",
                tuple(message_ids),
            )
        return cursor.rowcount

    def clear_topic(self, topic: str) -> int:
        """Удаляет всю историю сообщений канала, не трогая сам канал."""
        with self._connection() as conn:
            cursor = conn.execute("DELETE FROM messages WHERE topic = ?", (topic,))
        return cursor.rowcount
