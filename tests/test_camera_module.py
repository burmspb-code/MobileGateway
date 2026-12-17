"""Тесты для модуля camera."""

import asyncio

import httpx

from src.core.api_client import (
    ApiClient,
    LiveStreamUnavailableError,
    LiveTokenExpiredError,
)
from src.core.config import ConnectionSettings


def _settings(token: str = "") -> ConnectionSettings:
    """Создаёт тестовые настройки подключения."""
    return ConnectionSettings(
        api_url="https://example.test",
        api_token=token,
        timeout=2.0,
    )


def test_get_camera_status_success():
    """Успешное получение статуса камеры."""
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "profile": "armed",
                "camera_online": True,
                "camera_fps": 5.1,
                "detection_enabled": True,
                "connection_quality": "excellent",
                "reconnects_last_hour": 0,
                "review_queue_bytes": 0,
                "server_time": "2026-12-04T12:00:00+03:00"
            }
        )

    client = ApiClient(transport=httpx.MockTransport(handler))
    result = asyncio.run(client.get_camera_status(_settings("token")))

    assert result["profile"] == "armed"
    assert result["camera_online"] is True
    assert result["camera_fps"] == 5.1


def test_get_camera_events_success():
    """Успешное получение событий камеры."""
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=[
                {
                    "id": "1234567890.123456-abc123",
                    "time": 1234567890.123456,
                    "label": "person",
                    "score": 0.85,
                    "has_clip": True,
                    "has_snapshot": True,
                    "snapshot_url": "/api/mib/camera/events/1234567890.123456-abc123/snapshot.jpg",
                    "clip_url": "/api/mib/camera/events/1234567890.123456-abc123/clip.mp4"
                }
            ]
        )

    client = ApiClient(transport=httpx.MockTransport(handler))
    result = asyncio.run(client.get_camera_events(_settings("token"), limit=10))

    assert len(result) == 1
    assert result[0]["label"] == "person"
    assert result[0]["score"] == 0.85
    assert "snapshot_url" in result[0]
    assert "clip_url" in result[0]


def test_get_camera_snapshot_success():
    """Успешное получение снимка с камеры."""
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=b"fake-image-data",
            headers={"Content-Type": "image/jpeg"}
        )

    client = ApiClient(transport=httpx.MockTransport(handler))
    result = asyncio.run(client.get_camera_snapshot(
        _settings("token"),
        "1234567890.123456-abc123"
    ))

    assert result == b"fake-image-data"


def test_get_camera_clip_success():
    """Успешное получение клипа с камеры."""
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=b"fake-video-data",
            headers={"Content-Type": "video/mp4"}
        )

    client = ApiClient(transport=httpx.MockTransport(handler))
    result = asyncio.run(client.get_camera_clip(
        _settings("token"),
        "1234567890.123456-abc123"
    ))

    assert result == b"fake-video-data"


def test_get_camera_clip_with_range():
    """Получение клипа с Range-заголовком."""
    def handler(request: httpx.Request) -> httpx.Response:
        range_header = request.headers.get("Range")
        assert range_header == "bytes=0-99999"
        
        return httpx.Response(
            206,
            content=b"partial-video-data",
            headers={
                "Content-Type": "video/mp4",
                "Content-Range": "bytes 0-99999/500000",
                "Accept-Ranges": "bytes"
            }
        )

    client = ApiClient(transport=httpx.MockTransport(handler))
    result = asyncio.run(client.get_camera_clip(
        _settings("token"),
        "1234567890.123456-abc123",
        range_header="bytes=0-99999"
    ))

    assert result == b"partial-video-data"


def test_control_camera_success():
    """Успешное управление камерой."""
    def handler(request: httpx.Request) -> httpx.Response:
        import json
        payload = json.loads(request.content)
        assert payload["profile"] == "disarmed"
        
        return httpx.Response(
            200,
            json={
                "profile": "disarmed",
                "ok": True,
                "changed_at": 1234567890.123456
            }
        )

    client = ApiClient(transport=httpx.MockTransport(handler))
    result = asyncio.run(client.control_camera(
        _settings("token"),
        "disarmed"
    ))

    assert result["profile"] == "disarmed"
    assert result["ok"] is True
    assert "changed_at" in result


def test_error_handling_not_found():
    """404 ошибка при отсутствии события."""
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"detail": "Event not found"})

    client = ApiClient(transport=httpx.MockTransport(handler))
    
    try:
        asyncio.run(client.get_camera_snapshot(
            _settings("token"),
            "nonexistent-event-id"
        ))
        assert False, "Expected ValueError"
    except ValueError as e:
        assert "Сервер ответил ошибкой (404)" in str(e)


def test_error_handling_unauthorized():
    """401 ошибка при неверном токене."""
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"detail": "Unauthorized"})

    client = ApiClient(transport=httpx.MockTransport(handler))
    
    try:
        asyncio.run(client.get_camera_status(_settings("invalid")))
        assert False, "Expected ValueError"
    except ValueError as e:
        assert "Токен недействителен" in str(e)


def test_error_handling_invalid_profile():
    """Ошибка при передаче некорректного профиля."""
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(422, json={"detail": "Invalid profile value"})

    client = ApiClient(transport=httpx.MockTransport(handler))
    
    try:
        asyncio.run(client.control_camera(
            _settings("token"),
            "invalid_profile"
        ))
        assert False, "Expected ValueError"
    except ValueError as e:
        assert "Сервер ответил ошибкой (422)" in str(e)


def test_get_camera_live_playlist_success():
    """Мастер-плейлист запрашивается с HLS-токеном в query."""
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        """Фиксирует адрес и возвращает плейлист."""
        captured["url"] = str(request.url)
        return httpx.Response(
            200,
            text='#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=192000,CODECS="hvc1.1.6.L153.B0"\n'
            "/api/mib/camera/live/hls/playlist.m3u8?id=abc&token=t\n",
        )

    client = ApiClient(transport=httpx.MockTransport(handler))
    playlist = asyncio.run(
        client.get_camera_live_playlist(_settings("access"), "main", "hls-token")
    )

    assert "BANDWIDTH=192000" in playlist
    assert captured["url"] == (
        "https://example.test/api/mib/camera/live/main.m3u8?token=hls-token"
    )


def test_get_camera_live_info_success():
    """Инфо запрашивается с hls-токеном и отдаёт готовый URL плейлиста."""
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        """Фиксирует адрес и возвращает параметры потока."""
        captured["url"] = str(request.url)
        return httpx.Response(
            200,
            json={
                "quality": "sub",
                "source": "camera1_sub",
                "codec": "hvc1.1.6.L153.B0",
                "bitrate_bps": 192000,
                "width": 1280,
                "height": 720,
                "playlist_url": (
                    "/api/mib/camera/live/hls/playlist.m3u8?id=07&token=hls-token"
                ),
                "expires_in": 300,
            },
        )

    client = ApiClient(transport=httpx.MockTransport(handler))
    info = asyncio.run(
        client.get_camera_live_info(_settings("access"), "hls-token", quality="sub")
    )

    assert captured["url"] == (
        "https://example.test/api/mib/camera/live/info"
        "?token=hls-token&quality=sub"
    )
    assert info["playlist_url"].endswith("id=07&token=hls-token")
    assert info["bitrate_bps"] == 192000


def test_get_camera_live_info_unavailable_and_expired():
    """503 и 401 на live превращаются в отдельные исключения."""
    def unavailable(request: httpx.Request) -> httpx.Response:
        """Сообщает, что потока нет."""
        return httpx.Response(503, json={"detail": "Live stream unavailable"})

    def expired(request: httpx.Request) -> httpx.Response:
        """Сообщает, что hls-токен истёк."""
        return httpx.Response(401, json={"detail": "Unauthorized"})

    client = ApiClient(transport=httpx.MockTransport(unavailable))
    try:
        asyncio.run(client.get_camera_live_info(_settings("access"), "hls-token"))
        assert False, "Expected LiveStreamUnavailableError"
    except LiveStreamUnavailableError:
        pass

    client = ApiClient(transport=httpx.MockTransport(expired))
    try:
        asyncio.run(client.get_camera_live_info(_settings("access"), "hls-token"))
        assert False, "Expected LiveTokenExpiredError"
    except LiveTokenExpiredError:
        pass


def test_get_camera_media_uses_query_token_without_bearer():
    """Медиа по готовому URL использует media-токен из query."""
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        """Фиксирует заголовки и возвращает байты."""
        captured["authorization"] = request.headers.get("Authorization")
        return httpx.Response(200, content=b"media")

    client = ApiClient(transport=httpx.MockTransport(handler))
    result = asyncio.run(client.get_camera_media(
        _settings("access"),
        "https://example.test/api/mib/camera/events/1/snapshot.jpg?token=media",
    ))

    assert result == b"media"
    assert captured["authorization"] is None