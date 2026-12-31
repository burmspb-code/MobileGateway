"""Тесты сервиса проверки видеокодеков устройства."""

import asyncio

from src.core.codec_probe import CodecProbe


def test_supported_reads_native_channel(monkeypatch):
    """Сервис возвращает ответ нативного канала без переписывания полей."""
    calls = []

    async def invoke(self, name, arguments=None, timeout=None):
        """Возвращает фиктивный список кодеков."""
        calls.append(name)
        return {"avc": True, "hevc": False}

    monkeypatch.setattr(CodecProbe, "_invoke_method", invoke)
    service = CodecProbe()

    assert asyncio.run(service.supported()) == {"avc": True, "hevc": False}
    assert calls == ["supported"]


def test_supported_falls_back_on_native_error(monkeypatch):
    """При сбое нативного канала оба кодека считаются неподдерживаемыми."""

    async def invoke(self, name, arguments=None, timeout=None):
        """Имитирует отсутствие нативного сервиса на ПК."""
        raise RuntimeError("method channel unavailable")

    monkeypatch.setattr(CodecProbe, "_invoke_method", invoke)
    service = CodecProbe()

    assert asyncio.run(service.supported()) == {"avc": False, "hevc": False}
