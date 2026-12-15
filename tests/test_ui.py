import http.client
import json
import threading

import pytest

from statclair.ui import make_server


@pytest.fixture
def server(tmp_path):
    srv = make_server(tmp_path / "out", port=0)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield srv
    srv.shutdown()
    srv.server_close()


def request(srv, method, path, body=None, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=120)
    conn.request(method, path, body=body, headers=headers or {})
    res = conn.getresponse()
    data = res.read()
    conn.close()
    return res, data


def test_page_and_info(server):
    res, body = request(server, "GET", "/")
    assert res.status == 200 and "StatClair".encode() in body
    res, body = request(server, "GET", "/api/info")
    info = json.loads(body)
    assert res.status == 200 and info["out_dir"].endswith("out")


def test_prepare_photo_then_serve_preview(server, photo):
    res, body = request(server, "POST", "/api/prepare?name=" + photo.name,
                        body=photo.read_bytes())
    data = json.loads(body)
    assert res.status == 200, data
    assert data["kind"] == "photo"
    [out] = data["outputs"]
    assert out["name"] == f"{photo.stem}_still.mp4" and out["video_kbps"] < 900
    res, body = request(server, "GET", out["url"], headers={"Range": "bytes=0-99"})
    assert res.status == 206 and len(body) == 100


def test_prepare_video_reports_its_parts(server, clip):
    res, body = request(server, "POST", "/api/prepare?name=clip.mp4", body=clip.read_bytes())
    data = json.loads(body)
    assert res.status == 200, data
    assert data["kind"] == "video" and len(data["outputs"]) == 1
    assert data["outputs"][0]["width"] == 1280  # horizontal clip: short side 720


def test_rejects_unknown_format(server):
    res, body = request(server, "POST", "/api/prepare?name=notes.txt", body=b"hello")
    assert res.status == 415


def test_media_serves_only_videos_of_the_output_folder(server):
    res, _ = request(server, "GET", "/media/..%2F..%2Fpyproject.toml")
    assert res.status == 404
    (server.out_dir / "page.html").write_text("<script></script>")
    res, _ = request(server, "GET", "/media/page.html")
    assert res.status == 404


def test_refuses_other_sites(server):
    res, _ = request(server, "POST", "/api/open",
                     headers={"Origin": "https://example.com"})
    assert res.status == 403
    res, _ = request(server, "GET", "/", headers={"Host": "evil.test"})
    assert res.status == 403


def test_change_folder_is_used_and_remembered(server, tmp_path, monkeypatch):
    import statclair.ui as ui

    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    server.remember = True
    target = tmp_path / "Mes statuts"
    monkeypatch.setattr(ui, "choose_folder", lambda initial: target)
    res, body = request(server, "POST", "/api/folder")
    data = json.loads(body)
    assert res.status == 200 and data["changed"] and data["crumbs"][-1] == "Mes statuts"
    assert server.out_dir == target.resolve() and target.is_dir()
    assert ui.default_out_dir() == target.resolve()


def test_cancelled_folder_choice_keeps_the_folder(server, monkeypatch):
    import statclair.ui as ui

    before = server.out_dir
    monkeypatch.setattr(ui, "choose_folder", lambda initial: None)
    res, body = request(server, "POST", "/api/folder")
    assert res.status == 200 and not json.loads(body)["changed"]
    assert server.out_dir == before


def test_friendly_path_names_the_user_folders():
    from pathlib import Path

    from statclair.ui import friendly_path

    assert friendly_path(Path.home() / "Videos" / "StatClair") == ["Vidéos", "StatClair"]


def test_statclair_alone_opens_the_interface(monkeypatch):
    import statclair.ui as ui
    from statclair.cli import main

    calls = []
    monkeypatch.setattr(ui, "serve", lambda out, port, open_browser: calls.append((out, port)))
    assert main([]) == 0
    assert calls == [(None, 8765)]


def test_same_name_twice_keeps_both_results(server, photo):
    """Two files called the same must not overwrite each other's prepared version."""
    names = []
    for _ in range(2):
        res, body = request(server, "POST", "/api/prepare?name=" + photo.name,
                            body=photo.read_bytes())
        assert res.status == 200
        [out] = json.loads(body)["outputs"]
        names.append(out["name"])
    assert names == [f"{photo.stem}_still.mp4", f"{photo.stem}-2_still.mp4"]
    assert all((server.out_dir / n).is_file() for n in names)


def test_unreadable_content_length_is_refused(server):
    conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=30)
    conn.putrequest("POST", "/api/prepare?name=clip.mp4")
    conn.putheader("Content-Length", "abc")
    conn.endheaders()
    res = conn.getresponse()
    assert res.status == 400
    conn.close()


def test_same_name_sent_at_once_keeps_both_results(server, photo):
    """Two windows can send the same name together: the name is chosen one at a time."""
    import time

    names = []

    def send():
        res, body = request(server, "POST", "/api/prepare?name=" + photo.name,
                            body=photo.read_bytes())
        names.append(json.loads(body)["outputs"][0]["name"])

    threads = [threading.Thread(target=send) for _ in range(2)]
    with server.encode_lock:  # both uploads arrive while another encode is running
        for t in threads:
            t.start()
        time.sleep(0.7)
    for t in threads:
        t.join(timeout=120)
    assert sorted(names) == [f"{photo.stem}-2_still.mp4", f"{photo.stem}_still.mp4"]
