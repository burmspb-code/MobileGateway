"""Разбор параметров видео из MP4-контейнера на стороне клиента."""

import struct


def _box_chunks(data: bytes, start: int, end: int):
    """Возвращает тип и границы полезной нагрузки MP4-боксов в диапазоне."""
    position = start
    while position + 8 <= end:
        size = struct.unpack_from(">I", data, position)[0]
        kind = data[position + 4 : position + 8].decode("latin-1")
        header = 8
        if size == 1:
            if position + 16 > end:
                return
            size = struct.unpack_from(">Q", data, position + 8)[0]
            header = 16
        elif size == 0:
            size = end - position
        if size < header or position + size > end:
            return
        yield kind, position + header, position + size
        position += size


def _find_box(data: bytes, start: int, end: int, path: tuple[str, ...]):
    """Находит вложенный бокс по пути типов и возвращает его полезную нагрузку."""
    region = (start, end)
    for wanted in path:
        found = None
        for kind, body_start, body_end in _box_chunks(data, *region):
            if kind == wanted:
                found = (body_start, body_end)
                break
        if found is None:
            return None
        region = found
    return region


def _find_sample_entry(data: bytes, start: int, end: int):
    """Находит первый видео-SampleEntry внутри контейнера stsd."""
    position = start + 8  # version/flags и entry_count
    for kind, body_start, body_end in _box_chunks(data, position, end):
        if kind in {"avc1", "avc3", "hvc1", "hev1", "mp4v", "av01"}:
            return kind, body_start - 8, body_end
    return None


def _find_visual_entry(data: bytes, moov_start: int, moov_end: int):
    """Ищет видео-дорожку и её SampleEntry среди дорожек moov."""
    for kind, start, end in _box_chunks(data, moov_start, moov_end):
        if kind != "trak":
            continue
        stsd = _find_box(data, start, end, ("mdia", "minf", "stbl", "stsd"))
        if stsd is None:
            continue
        entry = _find_sample_entry(data, *stsd)
        if entry is not None:
            return entry
    return None


def parse_mp4_info(data: bytes) -> dict:
    """Возвращает длительность, кодек и разрешение видео из MP4-байтов."""
    result = {
        "duration_s": None,
        "codec": None,
        "width": None,
        "height": None,
    }
    if not data:
        return result

    moov = _find_box(data, 0, len(data), ("moov",))
    if moov is None:
        return result

    mvhd = _find_box(data, *moov, ("mvhd",))
    if mvhd is not None:
        start, end = mvhd
        version = data[start] if end > start else 0
        if version == 1 and end - start >= 32:
            timescale = struct.unpack_from(">I", data, start + 20)[0]
            duration = struct.unpack_from(">Q", data, start + 24)[0]
        elif end - start >= 20:
            timescale = struct.unpack_from(">I", data, start + 12)[0]
            duration = struct.unpack_from(">I", data, start + 16)[0]
        else:
            timescale = 0
            duration = 0
        if timescale:
            result["duration_s"] = round(duration / timescale, 2)

    entry = _find_visual_entry(data, *moov)
    if entry is not None:
        kind, box_start, _box_end = entry
        result["codec"] = kind
        if box_start + 36 <= len(data):
            result["width"] = int.from_bytes(data[box_start + 32 : box_start + 34], "big")
            result["height"] = int.from_bytes(data[box_start + 34 : box_start + 36], "big")
    return result
