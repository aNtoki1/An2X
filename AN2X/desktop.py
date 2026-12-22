"""Launch AN2X in a native Windows WebView2 window."""

from __future__ import annotations

import ctypes
import socket
import sys
import threading
import time
import traceback
import webbrowser
from urllib.request import urlopen
from urllib.parse import urlsplit


def _available_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def _wait_for_server(url: str, timeout_seconds: float = 25.0) -> bool:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        try:
            with urlopen(url, timeout=0.8) as response:
                return response.status == 200
        except Exception:
            time.sleep(0.15)
    return False


def _show_error(message: str) -> None:
    if sys.platform == "win32":
        ctypes.windll.user32.MessageBoxW(None, message, "AN2X", 0x10)


class DesktopAPI:
    """Expose only a user-clicked HTTPS link action to the web interface."""

    def open_external(self, url: str) -> bool:
        if not isinstance(url, str) or len(url) > 4096:
            return False
        try:
            parsed = urlsplit(url)
            _ = parsed.port
        except ValueError:
            return False
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            return False
        return bool(webbrowser.open_new_tab(url))


def main() -> None:
    from app.core.paths import APP_DATA_ROOT, IS_FROZEN

    if not IS_FROZEN:
        _show_error("Run AN2X.exe to open the desktop app, or start the source version with Uvicorn.")
        return

    import os
    import uvicorn
    import webview
    from app.main import app

    port = _available_port()
    os.environ["AN2X_APP_HOST"] = "127.0.0.1"
    os.environ["AN2X_APP_PORT"] = str(port)
    server = uvicorn.Server(uvicorn.Config(
        app,
        host="127.0.0.1",
        port=port,
        log_config=None,
        access_log=False,
        lifespan="on",
        server_header=False,
    ))
    server_thread = threading.Thread(target=server.run, name="AN2X backend", daemon=True)
    server_thread.start()
    app_url = f"http://127.0.0.1:{port}/"
    if not _wait_for_server(f"http://127.0.0.1:{port}/api/status"):
        server.should_exit = True
        server_thread.join(timeout=3)
        raise RuntimeError("The AN2X local service did not become ready.")

    webview.create_window(
        "AN2X",
        app_url,
        width=1360,
        height=900,
        min_size=(900, 620),
        background_color="#080809",
        text_select=True,
        confirm_close=True,
        js_api=DesktopAPI(),
    )
    try:
        webview.start(gui="edgechromium", debug=False)
    finally:
        server.should_exit = True
        server_thread.join(timeout=10)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        try:
            from app.core.paths import APP_DATA_ROOT
            log_path = APP_DATA_ROOT / "desktop.log"
            log_path.write_text(traceback.format_exc(), encoding="utf-8")
            details = f"\nDetails saved in: {log_path}"
        except Exception:
            details = ""
        _show_error(f"AN2X could not start: {exc}{details}")
