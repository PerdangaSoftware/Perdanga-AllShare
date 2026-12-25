# Perdanga AllShare — Architecture

## Technology Stack

- **Core Backend:** Python 3.9+, Flask (`>=3.0.0`), Werkzeug WSGI.
- **Networking & Transport:** Cloudflare Tunnel (`cloudflared`, HTTP/2) with automatic fallback to Pinggy (`a.pinggy.io`, HTTPS over SSH).
- **Frontend Architecture:** Vanilla JavaScript (ES6+), Fetch API, `XMLHttpRequest` (chunked upload with timeout/retries), native `<dialog>` and `<progress>`, `requestAnimationFrame` progress smoothing.
- **Security & Integrity:** Server-side PIN gate with per-IP rate limiting (5 attempts / 60s), 7-day Flask session, `sanitize_filename()` + canonical `is_safe_path()` checks, HTTP security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`).
- **Automation & Process Control:** Windows Batch (`start_allshare.bat`), Python process orchestration (`subprocess`, `urllib`, `threading`, `queue`).

---

## Project Structure

```text
Perdanga-AllShare/
├── templates/
│   └── index.html           # Single-page UI: login gate, upload queue, file list, dialogs
│
├── uploads/                 # Stored files (created automatically)
├── temp/                    # Temporary upload chunks (*_part_*) (created automatically)
├── bin/                     # Auto-downloaded cloudflared.exe & generated pinggy_key (gitignored)
│
├── app.py                   # Flask server, chunk assembler, auth & file endpoints
├── run.py                   # Launcher: backend healthcheck, tunnel orchestration, clipboard/browser
├── start_allshare.bat       # Windows bootstrapper (Python, .venv, pip, dependencies)
├── requirements.txt         # Python package dependencies
├── arch.md                  # Architecture, stack, and workflow documentation
└── README.md                # Quick start and overview
```

---

## How It Works

### 1. Zero-Config Bootstrap (`start_allshare.bat`)
1. Checks if `.venv\Scripts\python.exe` exists and passes integrity checks (`sys.version_info >= (3, 9)`, `ssl`, `urllib.request`, `logging.Logger`).
2. If missing or broken, searches for a working system Python (`py -3`, `PATH`, standard install dirs, `uv`, `pyenv`).
3. If no Python is found, provisions `.venv` via `uv`, `winget`, or downloads the official Python 3.12.8 installer.
4. Ensures `pip` is available (`ensurepip` or `get-pip.py`) and installs `requirements.txt` if its SHA-256 hash (`.venv/.req_hash`) changed.
5. Launches `run.py` inside `.venv`.

### 2. Backend & Public Tunnel (`run.py`)
1. Picks an available port starting from `8080` (`select_port`).
2. Starts `app.py` as a subprocess and polls `http://127.0.0.1:<port>/` until ready (`wait_for_backend`).
3. Finds or auto-downloads `cloudflared` into `bin/cloudflared.exe` and starts an HTTP/2 Quick Tunnel (`trycloudflare.com`).
4. Waits for the tunnel URL and `Registered tunnel connection` marker, performs a short DNS readiness check (`wait_for_link_ready`), copies the public HTTPS URL to the clipboard, and opens it in the default browser.
5. If Cloudflare fails (e.g. HTTP `429` rate limit), generates an `ed25519` key in `bin/pinggy_key` (if absent) and falls back to Pinggy over SSH (`a.pinggy.io:443`).
6. On `Ctrl+C` or exit, cleanly terminates both the tunnel and Flask processes.

### 3. Authentication & File Operations (`app.py` + `templates/index.html`)
- **Login Gate (`POST /login`, `POST /logout`):** Validates `ADMIN_PIN` (default `8159`, configurable via `ADMIN_PIN` env var) with a per-IP limit of 5 failed attempts per 60 seconds (`429` on exceed).
- **Conflict Check (`POST /check-file`):** Sanitizes filenames with `sanitize_filename()` (preserving Unicode/Cyrillic while stripping unsafe characters) and checks if the file already exists in `uploads/`.
- **Chunked Upload (`POST /upload-chunk`, `POST /abort-upload`):**
  - Client splits each queued file into `4 MB` chunks and uploads up to `4` chunks concurrently (`CONCURRENCY = 4`, `30s` timeout, up to `3` retries per chunk).
  - Server writes chunks to `temp/{filename}_part_{index}` and tracks completed indices in `completed_chunks_map` under `assembly_lock`.
  - Once all chunks arrive, the server streams them sequentially into `uploads/{filename}` (`shutil.copyfileobj`, 16 MB buffer) and deletes temporary parts.
  - Clicking **Cancel** aborts active XHR requests and calls `POST /abort-upload` to remove partial chunks immediately; stale parts older than 24h are cleaned up at startup.
- **Listing, Preview & Deletion (`GET /api/files`, `GET /download/<filename>`, `POST /delete-file`, `POST /delete-all`):**
  - UI refreshes the file list every 10 seconds when idle and supports live search filtering.
  - Images, video, audio, PDF, and text files open inline inside a modal `<dialog>` (`?inline=1`); single and bulk deletions require confirmation via `<dialog>`.
