"""Flet-контрол сканера QR-кодов для подключения push-каналов."""

from dataclasses import dataclass

import flet as ft


@dataclass(kw_only=True)
class QrDetectedEvent(ft.Event):
    """Событие распознанного QR-кода с его исходным текстом."""

    raw: str = ""


@ft.control("QrScanner")
class QrScanner(ft.Control):
    """Виджет камеры, отдающий распознанный текст в on_detected."""

    on_detected: ft.EventHandler[QrDetectedEvent] | None = None
    """Вызывается при распознавании QR-кода или штрихкода."""
