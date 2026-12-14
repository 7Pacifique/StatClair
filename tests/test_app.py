import sys

import statclair.app as app


def _page(url, hold_s, seen):
    """Stands for the app window: keeps /api/alive open for a while, then closes."""
    import http.client
    import threading
    import time
    from urllib.parse import urlparse

    def run():
        u = urlparse(url)
        conn = http.client.HTTPConnection(u.hostname, u.port, timeout=10)
        conn.request("GET", "/api/alive")
        res = conn.getresponse()
        seen.append(res.fp.readline())  # first ping: the server counts the page
        time.sleep(hold_s)
        conn.close()  # window closed

    threading.Thread(target=run, daemon=True).start()


def test_app_stops_once_the_window_is_closed(tmp_path, monkeypatch):
    import time

    seen, urls = [], []
    monkeypatch.setattr(app, "NO_PAGE_GRACE_S", 0.3)
    monkeypatch.setattr(app, "find_app_browser", lambda: "browser")
    monkeypatch.setattr(app, "open_window",
                        lambda b, url: (urls.append(url), _page(url, 1.0, seen)))
    started = time.monotonic()
    assert app.run_app(tmp_path / "out", port=0) == 0
    assert seen == [b": ping\n"]
    assert time.monotonic() - started >= 1.0  # served while the page was open
    port = int(urls[0].rstrip("/").rsplit(":", 1)[1])
    assert app.running_url(port) is None  # stopped


def test_app_gives_up_when_no_window_shows(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "FIRST_PAGE_TIMEOUT_S", 0.3)
    monkeypatch.setattr(app, "find_app_browser", lambda: "browser")
    monkeypatch.setattr(app, "open_window", lambda b, url: None)
    assert app.run_app(tmp_path / "out", port=0) == 0


def test_second_launch_shows_the_running_app(tmp_path, monkeypatch):
    from statclair.ui import make_server
    import threading

    srv = make_server(tmp_path / "out", port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        opened = []
        monkeypatch.setattr(app, "find_app_browser", lambda: "browser")
        monkeypatch.setattr(app, "open_window", lambda b, url: opened.append(url))
        monkeypatch.setattr(app, "make_server", lambda *a, **k: (_ for _ in ()).throw(
            AssertionError("no second server")))
        assert app.run_app(tmp_path / "out", port=srv.server_port) == 0
        assert opened == [f"http://127.0.0.1:{srv.server_port}/"]
    finally:
        srv.shutdown()
        srv.server_close()


def test_icon_files(tmp_path):
    from PIL import Image

    ico, png = app.make_icon(tmp_path)
    with Image.open(png) as im:
        assert im.size == (256, 256)
        assert im.getpixel((173, 83))[1] > 150  # green ring, upper right
        assert im.getpixel((128, 128))[1] < 50  # dark centre
    with Image.open(ico) as im:
        assert (16, 16) in im.info["sizes"] and (256, 256) in im.info["sizes"]


def test_ffmpeg_gets_no_console_window_without_a_terminal(monkeypatch):
    import subprocess

    from statclair import probe

    calls = []
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: calls.append(kw))
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(subprocess, "CREATE_NO_WINDOW", 0x08000000, raising=False)
    probe.run_tool(["ffmpeg"])
    assert calls[-1]["creationflags"] == 0x08000000
