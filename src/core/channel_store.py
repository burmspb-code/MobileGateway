"""Локальное хранилище каналов RuStore Push и истории сообщений по ним."""

from __future__ import annotations

import json
import os
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

MAX_HISTORY = 50
"""Сколько последних сообщений хранится для одного канала."""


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
    """Хранит каналы и историю сообщений в локальном JSON-файле."""

    FILE_NAME = "push_channels.json"
    """Имя файла в каталоге данных приложения."""

    def __init__(self, path: Path | str | None = None):
        """Открывает файл хранилища, создавая пустую структуру при отсутствии."""
        if path is None:
            storage_dir = os.getenv("FLET_APP_STORAGE_DATA") or "."
            path = Path(storage_dir) / self.FILE_NAME
        self.path = Path(path)
        self._channels: list[ChannelRecord] = []
        self._messages: dict[str, list[dict]] = {}
        self.load()

    def load(self) -> None:
        """Читает сохранённые каналы и историю, игнорируя повреждённый файл."""
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self._channels = []
            self._messages = {}
            return
        # Каналы старого формата без providerId не мигрируют: v:2 несовместим с v:1.
        self._channels = [
            ChannelRecord.from_dict(item)
            for item in data.get("channels", [])
            if isinstance(item, dict)
            and (item.get("providerId") or item.get("provider_id"))
            and item.get("sender")
            and item.get("topic")
        ]
        known_topics = {channel.topic for channel in self._channels}
        raw_messages = data.get("messages", {})
        self._messages = {
            str(topic): [dict(item) for item in items if isinstance(item, dict)]
            for topic, items in raw_messages.items()
            if isinstance(items, list) and str(topic) in known_topics
        } if isinstance(raw_messages, dict) else {}

    def save(self) -> None:
        """Атомарно записывает каналы и историю в JSON."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self.path.with_name(f"{self.path.name}.tmp")
        payload = {
            "channels": [channel.to_dict() for channel in self._channels],
            "messages": self._messages,
        }
        temp_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        temp_path.replace(self.path)

    def channels(self) -> list[ChannelRecord]:
        """Возвращает копию списка всех сохранённых каналов."""
        return [deepcopy(channel) for channel in self._channels]

    def active_channels(self) -> list[ChannelRecord]:
        """Возвращает каналы, которые нужно переподписать при запуске."""
        return [
            channel for channel in self.channels() if channel.status == "active"
        ]

    def get_by_topic(self, topic: str) -> ChannelRecord | None:
        """Находит канал по топику; именно топик определяет источник push."""
        for channel in self._channels:
            if channel.topic == topic:
                return deepcopy(channel)
        return None

    def get_by_sender(self, sender: str) -> ChannelRecord | None:
        """Находит текущий канал отправителя по имени."""
        for channel in self._channels:
            if channel.sender == sender:
                return deepcopy(channel)
        return None

    def get_by_provider(self, provider_id: str) -> ChannelRecord | None:
        """Находит канал независимого провайдера по его идентификатору."""
        for channel in self._channels:
            if channel.provider_id == provider_id:
                return deepcopy(channel)
        return None

    @staticmethod
    def _same_source(channel: ChannelRecord, record: ChannelRecord) -> bool:
        """Сравнивает каналы по провайдеру, а при его отсутствии — по отправителю."""
        if channel.provider_id and record.provider_id:
            return channel.provider_id == record.provider_id
        return channel.sender == record.sender

    def upsert(self, record: ChannelRecord) -> str | None:
        """Заменяет канал провайдера и возвращает прежний топик для отписки."""
        old_topic = None
        for index, channel in enumerate(self._channels):
            if self._same_source(channel, record):
                if channel.topic != record.topic:
                    old_topic = channel.topic
                    self._messages.pop(old_topic, None)
                self._channels[index] = deepcopy(record)
                break
        else:
            self._channels.append(deepcopy(record))
        self._messages.setdefault(record.topic, [])
        self.save()
        return old_topic

    def remove(self, topic: str) -> ChannelRecord | None:
        """Удаляет канал вместе с историей и возвращает удалённую запись."""
        for index, channel in enumerate(self._channels):
            if channel.topic == topic:
                removed = self._channels.pop(index)
                self._messages.pop(topic, None)
                self.save()
                return removed
        return None

    def add_message(self, topic: str, message: dict) -> bool:
        """Добавляет сообщение, отбрасывая повтор по (topic, task_id, deadline)."""
        items = self._messages.setdefault(topic, [])
        key = (
            topic,
            str(message.get("task_id", "")),
            str(message.get("deadline", "")),
        )
        if any(
            (
                topic,
                str(item.get("task_id", "")),
                str(item.get("deadline", "")),
            )
            == key
            for item in items
        ):
            return False
        items.insert(0, deepcopy(message))
        del items[MAX_HISTORY:]
        self.save()
        return True

    def history(self, topic: str) -> list[dict]:
        """Возвращает историю сообщений канала от новых к старым."""
        return deepcopy(self._messages.get(topic, []))
