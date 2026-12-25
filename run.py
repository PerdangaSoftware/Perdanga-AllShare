import glob
import os
import platform
import queue
import re
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from collections import deque


DEFAULT_PORT = 8080
CLOUDFLARED_RELEASES_BASE = "https://github.com/cloudflare/cloudflared/releases/latest/download"


def configure_console_encoding():
    """Ensure stdout/stderr can print UTF-8 safely across any Windows locale."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def is_executable_working(exe_path, args=("--version",)):
    """Verify that a binary exists and runs cleanly."""
    if not exe_path or not os.path.isfile(exe_path):
        return False
    try:
        res = subprocess.run(
            [exe_path, *args],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
            check=False,
        )
        return res.returncode == 0
    except Exception:
        return False


def is_port_available(port):
    """Return True if port is free and bindable on Windows/Unix."""
    for family, addr in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        try:
            with socket.socket(family, socket.SOCK_STREAM) as probe:
                probe.settimeout(0.2)
                if probe.connect_ex((addr, port)) == 0:
                    return False
        except OSError:
            pass

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            sock.bind(("0.0.0.0", port))
        return True
    except OSError:
        return False


def select_port(preferred=DEFAULT_PORT):
    """Pick preferred port if available, otherwise find an open port."""
    if is_port_available(preferred):
        return preferred

    for candidate in range(preferred + 1, preferred + 20):
        if is_port_available(candidate):
            return candidate

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("0.0.0.0", 0))
        return sock.getsockname()[1]


def find_cloudflared(base_dir):
    """Locate a working cloudflared binary in project or common system paths."""
    candidates = [
        os.path.join(base_dir, "bin", "cloudflared.exe"),
        os.path.join(base_dir, "cloudflared.exe"),
        shutil.which("cloudflared"),
        os.path.join(os.environ.get("ProgramFiles", ""), "cloudflared", "cloudflared.exe"),
        os.path.join(os.environ.get("ProgramFiles(x86)", ""), "cloudflared", "cloudflared.exe"),
        os.path.join(os.environ.get("LocalAppData", ""), "Programs", "cloudflared", "cloudflared.exe"),
        os.path.join(os.environ.get("LocalAppData", ""), "Microsoft", "WinGet", "Links", "cloudflared.exe"),
        os.path.join(os.environ.get("UserProfile", ""), "scoop", "shims", "cloudflared.exe"),
        os.path.join(os.environ.get("ProgramData", "C:\\ProgramData"), "chocolatey", "bin", "cloudflared.exe"),
    ]

    winget_pkg_root = os.path.join(os.environ.get("LocalAppData", ""), "Microsoft", "WinGet", "Packages")
    if os.path.isdir(winget_pkg_root):
        candidates.extend(
            glob.glob(os.path.join(winget_pkg_root, "Cloudflare.cloudflared*", "**", "cloudflared.exe"), recursive=True)
        )

    seen = set()
    for candidate in candidates:
        if not candidate:
            continue
        norm = os.path.normcase(os.path.abspath(candidate))
        if norm in seen:
            continue
        seen.add(norm)
        if is_executable_working(candidate):
            return candidate

    return None


def download_cloudflared(base_dir):
    """Download official cloudflared Windows binary into local bin/ without admin rights."""
    arch = platform.machine().lower()
    asset_name = "cloudflared-windows-386.exe" if arch in ("x86", "i386", "i686") else "cloudflared-windows-amd64.exe"
    url = f"{CLOUDFLARED_RELEASES_BASE}/{asset_name}"

    bin_dir = os.path.join(base_dir, "bin")
    os.makedirs(bin_dir, exist_ok=True)
    target_path = os.path.join(bin_dir, "cloudflared.exe")
    tmp_path = target_path + ".tmp"

    print(f"[SETUP] Downloading {asset_name} into {bin_dir}...")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "PerdangaAllShare/1.0"})
        with urllib.request.urlopen(req, timeout=60) as resp, open(tmp_path, "wb") as out:
            total = int(resp.headers.get("Content-Length") or 0)
            downloaded = 0
            last_pct = -10
            while True:
                chunk = resp.read(1024 * 256)
                if not chunk:
                    break
                out.write(chunk)
                downloaded += len(chunk)
                if total > 0:
                    pct = int(downloaded * 100 / total)
                    if pct >= last_pct + 20 or pct == 100:
                        last_pct = pct
                        print(f"  Progress: {pct}% ({downloaded // (1024 * 1024)} MB)")
        os.replace(tmp_path, target_path)
        if is_executable_working(target_path):
            print("[SETUP] cloudflared installed successfully.")
            return target_path
    except Exception as exc:
        print(f"[WARN] Direct cloudflared download failed: {exc}")
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
    return None


def install_cloudflared(base_dir):
    """Auto-install cloudflared via direct download, falling back to winget."""
    print("[SETUP] 'cloudflared' not found. Installing automatically...")
    downloaded = download_cloudflared(base_dir)
    if downloaded:
        return downloaded

    winget = shutil.which("winget")
    if winget:
        print("[SETUP] Trying winget installation for Cloudflare.cloudflared...")
        try:
            subprocess.run(
                [
                    winget, "install", "-e", "--id", "Cloudflare.cloudflared",
                    "--accept-package-agreements", "--accept-source-agreements",
                ],
                check=False,
            )
            found = find_cloudflared(base_dir)
            if found:
                return found
        except Exception as exc:
            print(f"[WARN] winget install failed: {exc}")

    return None


def find_ssh():
    """Locate OpenSSH client binary on Windows."""
    ssh_bin = shutil.which("ssh")
    if ssh_bin:
        return ssh_bin
    system_root = os.environ.get("SystemRoot", "C:\\Windows")
    candidate = os.path.join(system_root, "System32", "OpenSSH", "ssh.exe")
    return candidate if os.path.isfile(candidate) else None


def ensure_pinggy_key(base_dir):
    """Ensure a local SSH key exists for passwordless Pinggy tunnels."""
    bin_dir = os.path.join(base_dir, "bin")
    os.makedirs(bin_dir, exist_ok=True)
    key_path = os.path.join(bin_dir, "pinggy_key")
    if os.path.isfile(key_path):
        return key_path

    keygen = shutil.which("ssh-keygen") or os.path.join(
        os.environ.get("SystemRoot", "C:\\Windows"), "System32", "OpenSSH", "ssh-keygen.exe"
    )
    if not os.path.isfile(keygen):
        return None
    try:
        subprocess.run(
            [keygen, "-t", "ed25519", "-N", "", "-f", key_path, "-q"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
        )
        return key_path if os.path.isfile(key_path) else None
    except Exception:
        return None


def copy_to_clipboard(text):
    """Copy text to Windows clipboard cleanly without failing on restricted sessions."""
    try:
        res = subprocess.run("clip", input=text, text=True, encoding="utf-8", check=False)
        if res.returncode == 0:
            return True
    except Exception:
        pass

    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value $args[0]", text],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        return True
    except Exception:
        return False


def drain_stream(stream, sink):
    """Continuously drain a subprocess pipe into a bounded deque to prevent pipe deadlocks."""
    try:
        for line in iter(stream.readline, ""):
            if not line:
                break
            cleaned = line.rstrip()
            if cleaned:
                sink.append(cleaned)
    except Exception:
        pass


def wait_for_backend(port, backend_proc, stderr_lines, timeout=15.0):
    """Poll local Flask server until it responds or exits early."""
    deadline = time.monotonic() + timeout
    url = f"http://127.0.0.1:{port}/"
    direct_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    while time.monotonic() < deadline:
        if backend_proc.poll() is not None:
            return False, list(stderr_lines)
        try:
            with direct_opener.open(url, timeout=1.5) as resp:
                if resp.status < 500:
                    return True, []
        except Exception:
            time.sleep(0.25)
    return False, list(stderr_lines)


def wait_for_link_ready(url, tunnel_proc=None, max_attempts=4):
    """Poll public URL until DNS propagates and tunnel responds."""
    print("Waiting for global DNS propagation...")
    headers = {"User-Agent": "Mozilla/5.0"}
    time.sleep(1.0)
    for attempt in range(max_attempts):
        if tunnel_proc is not None and tunnel_proc.poll() is not None:
            return False

        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=1.5) as resp:
                if resp.status in (200, 302):
                    return True
        except ssl.SSLCertVerificationError:
            try:
                insecure_ctx = ssl._create_unverified_context()
                with urllib.request.urlopen(req, timeout=1.5, context=insecure_ctx) as resp:
                    if resp.status in (200, 302):
                        return True
            except Exception:
                pass
        except urllib.error.HTTPError as err:
            if err.code in (200, 302):
                return True
        except Exception:
            pass

        if attempt in (1, 3):
            subprocess.run(
                ["ipconfig", "/flushdns"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        time.sleep(1.0)
    return False


def announce_live_url(public_url, port, tunnel_proc=None):
    """Wait for DNS readiness, copy public URL to clipboard, and open in browser."""
    dns_ready = wait_for_link_ready(public_url, tunnel_proc=tunnel_proc)
    if tunnel_proc is not None and tunnel_proc.poll() is not None:
        print(f"[WARN] Tunnel exited before becoming reachable: {public_url}")
        return False
    if not dns_ready:
        print("[WARN] Local DNS is still propagating, but the tunnel is active.")

    copied = copy_to_clipboard(public_url)
    clip_note = " (COPIED TO CLIPBOARD)" if copied else ""

    print("\n" + "=" * 65)
    print("                PERDANGA ALLSHARE IS LIVE!")
    print("=" * 65)
    print(f"\n  PUBLIC LINK{clip_note}:\n  {public_url}\n")
    print(f"  LOCAL DASHBOARD:\n  http://localhost:{port}\n")
    print("=" * 65)
    print("  Opening ready link in your browser...")
    print("  Press Ctrl+C to stop all services.")
    print("=" * 65 + "\n")

    try:
        webbrowser.open(public_url)
    except Exception:
        pass
    return True


def stream_to_queue(stream, out_queue):
    """Read lines from tunnel stdout into a queue without blocking the main thread."""
    try:
        for line in iter(stream.readline, ""):
            if not line:
                break
            out_queue.put(line.rstrip())
    finally:
        out_queue.put(None)


def run_tunnel(cmd, url_regex, port, ready_marker=None, url_timeout=30.0):
    """Run a tunnel command, announce the public URL, and stream until exit.

    Returns True if a public URL was established and ran until user stop/exit,
    False if startup failed before establishing a reachable tunnel.
    """
    tunnel = subprocess.Popen(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )

    line_queue = queue.Queue()
    reader = threading.Thread(target=stream_to_queue, args=(tunnel.stdout, line_queue), daemon=True)
    reader.start()

    public_url = None
    announced = False
    edge_ready = ready_marker is None
    startup_logs = []
    deadline = time.monotonic() + url_timeout

    try:
        while True:
            timeout = 0.5 if announced else max(0.1, min(0.5, deadline - time.monotonic()))
            try:
                line = line_queue.get(timeout=timeout)
            except queue.Empty:
                if not announced and time.monotonic() >= deadline:
                    if public_url:
                        if not announce_live_url(public_url, port, tunnel_proc=tunnel):
                            return False
                        announced = True
                        continue
                    print("[WARN] Timed out waiting for tunnel URL.")
                    break
                if tunnel.poll() is not None and line_queue.empty():
                    break
                continue

            if line is None:
                break

            if not announced:
                startup_logs.append(line)
                if not public_url:
                    match = url_regex.search(line)
                    if match:
                        public_url = match.group(0)
                if ready_marker and ready_marker in line:
                    print("[INFO] Tunnel connected successfully to Cloudflare edge.")
                    edge_ready = True
                if public_url and edge_ready:
                    if not announce_live_url(public_url, port, tunnel_proc=tunnel):
                        if startup_logs:
                            print("Tunnel output:")
                            for log_line in startup_logs[-10:]:
                                if log_line.strip():
                                    print(f"  {log_line}")
                        return False
                    announced = True

        if not public_url and startup_logs:
            print("Tunnel output:")
            for log_line in startup_logs[-20:]:
                if log_line.strip():
                    print(f"  {log_line}")

        return public_url is not None
    finally:
        if tunnel.poll() is None:
            tunnel.terminate()
            try:
                tunnel.wait(timeout=3)
            except Exception:
                tunnel.kill()


def main():
    configure_console_encoding()

    print("=" * 65)
    print("                 PERDANGA ALLSHARE LAUNCHER")
    print("=" * 65)

    base_dir = os.path.dirname(os.path.abspath(__file__))
    os.makedirs(os.path.join(base_dir, "uploads"), exist_ok=True)
    os.makedirs(os.path.join(base_dir, "temp"), exist_ok=True)

    port = select_port(DEFAULT_PORT)
    if port != DEFAULT_PORT:
        print(f"\n[INFO] Port {DEFAULT_PORT} is busy. Using port {port} instead.")

    print(f"\n[1/2] Starting Flask backend on port {port}...")
    env = os.environ.copy()
    env["PORT"] = str(port)
    backend = subprocess.Popen(
        [sys.executable, "app.py"],
        cwd=base_dir,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    stderr_lines = deque(maxlen=50)
    stderr_thread = threading.Thread(target=drain_stream, args=(backend.stderr, stderr_lines), daemon=True)
    stderr_thread.start()

    ready, err_lines = wait_for_backend(port, backend, stderr_lines)
    if not ready:
        print("\n[ERROR] Flask backend failed to start!")
        for line in err_lines:
            print(f"  {line}")
        if backend.poll() is None:
            backend.terminate()
        return 1

    try:
        started = False
        cloudflared_bin = find_cloudflared(base_dir) or install_cloudflared(base_dir)
        if cloudflared_bin:
            print("[2/2] Initializing Cloudflare Tunnel (HTTP/2)...")
            print("Fetching secure tunnel link...")
            cf_cmd = [cloudflared_bin, "tunnel", "--protocol", "http2", "--url", f"http://127.0.0.1:{port}"]
            cf_regex = re.compile(r"https://[a-zA-Z0-9-]+\.trycloudflare\.com")
            started = run_tunnel(cf_cmd, cf_regex, port, ready_marker="Registered tunnel connection")
        else:
            print("[WARN] Could not locate or install 'cloudflared'.")

        if not started:
            ssh_bin = find_ssh()
            key_path = ensure_pinggy_key(base_dir) if ssh_bin else None
            if ssh_bin and key_path:
                print("\n[2/2] Falling back to Pinggy (HTTPS over SSH, 60-min free session)...")
                print("Fetching secure tunnel link...")
                pinggy_cmd = [
                    ssh_bin, "-p", "443", "-T",
                    "-i", key_path,
                    "-o", "IdentitiesOnly=yes",
                    "-o", "BatchMode=yes",
                    "-o", "StrictHostKeyChecking=accept-new",
                    "-o", "ConnectTimeout=15",
                    "-o", "ServerAliveInterval=30",
                    "-R", f"0:127.0.0.1:{port}",
                    "a.pinggy.io",
                ]
                pinggy_regex = re.compile(r"https://[a-zA-Z0-9.-]+\.(?:free\.pinggy\.net|a\.pinggy\.link|pinggy\.link)")
                started = run_tunnel(pinggy_cmd, pinggy_regex, port)

        if not started:
            print("\n[ERROR] Could not establish any public tunnel.")
            print("        If Cloudflare returned status 429, wait a few minutes and retry.")
            print(f"        Local server is still accessible at http://localhost:{port} while running.")
            return 1

        return 0
    except KeyboardInterrupt:
        print("\nStopping services...")
        return 0
    finally:
        if backend.poll() is None:
            backend.terminate()
            try:
                backend.wait(timeout=3)
            except Exception:
                backend.kill()
        print("Done. All services closed cleanly.")


if __name__ == "__main__":
    raise SystemExit(main())
