<div align="center">

<h1>Perdanga AllShare</h1>

<p>
  <b>Direct chunked file transfer to your local server over HTTPS, powered by Flask and Cloudflare Tunnel.</b>
</p>

<br/>

<img src="https://github.com/PerdangaSoftware/Perdanga-AllShare/blob/main/screenshots/Perdanga%20AllShare.png?raw=true" width="540" alt="Perdanga AllShare Interface Preview"/>

</div>

## Features

- **Cloud Tunneling:** Instant public HTTPS access via Cloudflare Tunnel (HTTP/2) with automatic Pinggy SSH fallback if Cloudflare is unavailable.
- **Multi-File Chunked Uploads:** Parallel 4 MB chunk queue with live speed, ETA, cancel/cleanup, and automatic retries.
- **PIN-Protected Access:** Server-side PIN gate (`8159` by default) with 7-day session and brute-force rate limiting.
- **File Management:** In-browser preview (images, video, audio, PDF, text), live search, direct link copy, Unicode/Cyrillic filename support, and `Delete all` confirmation.
- **Zero-Config Launcher:** Automatically provisions Python, `.venv`, dependencies, and `cloudflared` on Windows after `git clone`.

## Quick Start

Requires **Windows 10 / 11 (64-bit)** and an internet connection.

```cmd
git clone https://github.com/PerdangaSoftware/Perdanga-AllShare.git
cd Perdanga-AllShare
start_allshare.bat
```

On launch, `start_allshare.bat` automatically:
1. Provisions Python 3.12, `.venv`, and dependencies (if missing).
2. Starts the Flask backend and opens an HTTPS tunnel (`cloudflared`, or Pinggy on fallback).
3. Copies the public URL to your clipboard and opens it in your browser.

## Configuration

| Variable | Default | Description |
| --- | --- | --- |
| `ADMIN_PIN` | `8159` | Access PIN for the web interface |
| `PORT` | `8080` | Local Flask server port |
| `SECRET_KEY` | built-in | Flask session signing key |

For the technology stack, project structure, and internal workflow, see [arch.md](arch.md).

<br/>

<div align="center">
  <h2>Perdanga Forever!</h2>
</div>
