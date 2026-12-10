"""Тесты разбора параметров MP4 на стороне клиента."""

import struct

from src.core.media_info import parse_mp4_info


def _box(kind: str, payload: bytes) -> bytes:
    """Собирает MP4-бокс с заданным типом и содержимым."""
    return struct.pack(">I", len(payload) + 8) + kind.encode("ascii") + payload


def _clip_bytes(
    codec: str = "hvc1",
    timescale: int = 1000,
    duration: int = 12500,
    width: int = 1280,
    height: int = 720,
) -> bytes:
    """Собирает минимальный MP4 с дорожкой и заголовком длительности."""
    mvhd_payload = (
        b"\x00\x00\x00\x00"
        + b"\x00" * 8
        + struct.pack(">I", timescale)
        + struct.pack(">I", duration)
        + b"\x00" * 80
    )
    visual_payload = (
        b"\x00" * 24
        + struct.pack(">HH", width, height)
        + b"\x00" * 70
    )
    stsd_payload = (
        b"\x00\x00\x00\x00"
        + struct.pack(">I", 1)
        + _box(codec, visual_payload)
    )
    trak = _box(
        "trak",
        _box("mdia", _box("minf", _box("stbl", _box("stsd", stsd_payload)))),
    )
    moov = _box("moov", _box("mvhd", mvhd_payload) + trak)
    return _box("ftyp", b"isom" + b"\x00" * 4) + moov + _box("mdat", b"\x00" * 16)


def test_parse_mp4_info_reads_duration_codec_and_resolution():
    """Длительность, кодек и разрешение берутся из MP4-контейнера."""
    info = parse_mp4_info(_clip_bytes())

    assert info["duration_s"] == 12.5
    assert info["codec"] == "hvc1"
    assert info["width"] == 1280
    assert info["height"] == 720


def test_parse_mp4_info_handles_avc_and_empty_data():
    """H.264 и пустой/мусорный ответ не ломают разбор."""
    info = parse_mp4_info(_clip_bytes(codec="avc1", duration=5000))

    assert info["duration_s"] == 5.0
    assert info["codec"] == "avc1"

    assert parse_mp4_info(b"")["duration_s"] is None
    assert parse_mp4_info(b"not an mp4")["codec"] is None
