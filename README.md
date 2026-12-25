<div align="center">

<h1 align="center">Perdanga AllShare</h1>

<p align="center">
  <b>Direct chunked file transfer to your local server over HTTPS, powered by Flask and Cloudflare Tunnel.</b>
</p>

<br/>

<img src="https://github.com/PerdangaSoftware/Perdanga-AllShare/blob/main/screenshots/Perdanga%20AllShare.png?raw=true" width="540" alt="Perdanga AllShare Interface Preview"/>

</div>


## Highlights & Features

- **Cloud Tunneling:** Instant public HTTPS access via Cloudflare Tunnel (HTTP/2) with automatic Pinggy SSH fallback if Cloudflare is unavailable.
- **Multi-File Chunked Uploads:** Parallel 4 MB chunk queue with live speed, ETA, cancel/cleanup, and automatic retries.
- **PIN-Protected Access:** Server-side PIN gate (`8159` by default) with 7-day session and brute-force rate limiting.
- **File Management:** In-browser preview (images, video, audio, PDF, text), live search, direct link copy, Unicode/Cyrillic filename support, and `Delete all` confirmation.
- **Zero-Config Launcher:** Automatically provisions Python, `.venv`, dependencies, and `cloudflared` on Windows after `git clone`.

For the technology stack, project structure, and internal workflow, see [arch.md](arch.md).

---

## Getting Started

### Prerequisites

1. **Windows 10 / 11 (64-bit)**
2. **Internet connection** (Python 3.12, `.venv`, dependencies, and `cloudflared` are provisioned automatically on first launch)

---

### Installation & Setup

1. Clone the repository:
   ```cmd
   git clone https://github.com/PerdangaSoftware/Perdanga-AllShare.git
   cd Perdanga-AllShare
   ```

2. Launch the platform:
   ```cmd
   start_allshare.bat
   ```

The launcher will automatically:
- Start the Flask backend in the background.
- Initialize the Cloudflare Tunnel over HTTP/2.
- Poll and verify worldwide DNS propagation.
- Copy the public encrypted URL directly to your clipboard.
- Open the ready interface in your default web browser.

<br>

<div align="center">
  <h2>Perdanga Forever!</h2>
</div>
