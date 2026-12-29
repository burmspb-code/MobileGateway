"""Сервис проверки видеокодеков, доступных на устройстве."""

import flet as ft

from src.core.app_log import LOGGER


@ft.control("CodecProbe")
class CodecProbe(ft.Service):
    """Запрашивает у Android список поддерживаемых видеокодеков."""

    async def supported(self) -> dict[str, bool]:
        """Возвращает поддержку декодеров H.264 (avc) и HEVC (hevc)."""
        try:
            value = await self._invoke_method("supported")
        except Exception as error:
            LOGGER.debug(
                "codec_probe_failed",
                error=f"{type(error).__name__}: {error}",
            )
            return {"avc": False, "hevc": False}
        if not isinstance(value, dict):
            LOGGER.debug("codec_probe_invalid_response", value=str(value)[:120])
            return {"avc": False, "hevc": False}
        result = {"avc": bool(value.get("avc")), "hevc": bool(value.get("hevc"))}
        LOGGER.debug("codec_probe_result", **result)
        return result
