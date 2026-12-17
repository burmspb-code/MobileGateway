# Session Summary: api_contract_sync

**Active theme:** `api_contract_sync` (see `docs/handoff.md`)

## Goal
Bring MobileGateway to the actual API-server 2.0 contract:
- `/live/info`, `/core/capabilities`, `client_description`
- Live error handling.

## Key Decisions (from `docs/topics/api_contract_sync.md`)
- Working live sequence: `GET /camera/live/token` → `GET /camera/live/info` → player via `playlist_url`; direct `/live/main.m3u8` and `/live/sub.m3u8` kept only for debugging.
- Module panels on the home screen are built only from `/api/mib/core/modules` (fields `endpoints`, `panels`, `client_description`); `/core/capabilities` is parsed by the client but is NOT queried by the UI — individual endpoint buttons were removed at the user's request.
- User module description taken from `client_description`; `instructions` — text from README, stays in collapsing documentation block.
- On `503` live player does not open; reason shown and retry planned after 2 s; on `401` token and playlist refreshed.
- Media for saving requested from ready URL in `/events` with media‑token in query; `get_camera_clip()` supports a `Range` header, but the client does not parse `Content-Range` metadata.
- Video parameters (duration, codec, resolution) read from MP4 container client‑side (`src/core/media_info.py`) only when “Video parameters” checkbox is enabled.

## Done (since session start)
- Added `get_capabilities()` and parsing of real `/core/modules` fields (`endpoints`, `panels`, `client_description`); panels and counters now built on the actual contract.
- Live opens via `/camera/live/info`: player receives ready `playlist_url`; stream parameters from server response; direct master‑playlist call kept for debugging only.
- Separate errors `LiveStreamUnavailableError` (503) and `LiveTokenExpiredError` (401); on 503 player not opened, stream retried after 2 s; on 401 new token and playlist requested.
- User module description from `client_description`; `instructions` moved to collapsing “Documentation” block.
- Snapshot and clip saved via ready URL from `/events` with media‑token through `get_camera_media()`.
- Updated `docs/INDEX.md`, API‑client tests, panels and window frames. `ruff check .` — clean.
- Fixed main‑screen regression: cards and individual endpoint buttons no longer created; only module panels and brief summary remain; `get_capabilities()` kept in client but no longer queried by framework.
- Fixed guard lock on camera window entry: `refresh_indicator()` now restores button state from `profile`, not only camera indicator.
- Video parameters hidden until “Video parameters” checkbox is checked; during clip playback duration, codec and resolution read from MP4.
- 2026‑12‑08 Clip button disabled after press; gear settings hidden in camera and health windows.
- 2026‑12‑08 Health panel renamed to “Server Health”, button “Diagnostics”; removed “Check Service” button that duplicated main‑screen connection indicator.
- 2026‑12‑08 Fixed frozen “Loading modules…” state at startup without connection: indication hidden, duplicate `_refresh_capabilities()` removed.

## Blocker
- None currently.

## Next Step
Check on live server and device:
- `/live/info` for main/sub streams
- Player opening via `playlist_url`
- `503` behaviour with stream disabled
- Clips with `Range`, snapshots, `/control`

## Commits (feature/camera / api_contract_sync)
```
78ce568  [api_contract_sync] Убрать зависшую загрузку модулей без подключения
669183a  [api_contract_sync] Переименовать панель здоровья и убрать дубль проверки сервиса
43446e0  [api_contract_sync] Блокировать кнопку клипа и скрыть настройки в окнах модулей
3c37baf  [api_contract_sync] Показывать параметры видео по галочке и читать MP4 клипа
bd95d43  [api_contract_sync] Восстанавливать замок охраны при входе в окно камеры
f13f868  [api_contract_sync] Убрать кнопки эндпоинтов с главного экрана
9d831f6  [api_contract_sync] Синхронизация клиента с контрактом API-server 2.0
```
(plus older `camera_workspace` commits).

## APK Build
- Built successfully: `build\apk\mobilegateway.apk` ~66.9 MB.
- Requirements for build: UTF‑8 console and `PIP_NO_CACHE_DIR=1`.
- `build/` folder is not tracked by git and was not committed.

## Tests
- `poetry run pytest tests/ -q` — 101 tests pass.
- `ruff check .` — clean.