from urllib.error import HTTPError, URLError

import downloader
from downloader import (
    download_subtitle,
    download_video,
    is_retryable_download_error,
    safe_filename,
    subtitle_filename,
)


def test_removes_persian_video_duration_suffix():
    title = "این دوره چیه و برای چه کسانیه؟ ویدئو 2 دقیقه"
    assert safe_filename(title, 1) == "1- این دوره چیه و برای چه کسانیه؟.mp4"


def test_removes_video_duration_suffix_without_space():
    title = "آموزش ساخت اکانت Nano Banana - دسترسی به نسخه رایگان ویدئو4 دقیقه"
    assert safe_filename(title, 2) == "2- آموزش ساخت اکانت Nano Banana - دسترسی به نسخه رایگان.mp4"


def test_removes_hour_and_minute_suffix():
    title = "بهینه سازی و تنظیم مدل ویدئو 1 ساعت و 5 دقیقه"
    assert safe_filename(title, 3) == "3- بهینه سازی و تنظیم مدل.mp4"


def test_retryable_error_classification():
    assert is_retryable_download_error(HTTPError("https://example.test", 429, "busy", None, None))
    assert not is_retryable_download_error(HTTPError("https://example.test", 403, "expired", None, None))
    assert is_retryable_download_error(URLError("temporary network error"))


def test_download_refreshes_expired_url_once(monkeypatch, tmp_path):
    class FakeResponse:
        status = 200
        headers = {"Content-Length": "5"}

        def __init__(self):
            self._content = [b"video", b""]

        def getcode(self):
            return self.status

        def read(self, _chunk_size):
            return self._content.pop(0)

        def close(self):
            return None

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    calls = []

    def fake_urlopen(request, timeout):
        calls.append(request.full_url)
        if len(calls) == 1:
            raise HTTPError(request.full_url, 403, "expired", None, None)
        return FakeResponse()

    monkeypatch.setattr(downloader, "urlopen", fake_urlopen)
    result = download_video(
        "https://cdn.example.test/expired.mp4",
        "Sample lesson",
        1,
        tmp_path,
        refresh_url=lambda: "https://cdn.example.test/fresh.mp4",
    )

    assert result == tmp_path / "1- Sample lesson.mp4"
    assert result.read_bytes() == b"video"
    assert calls == ["https://cdn.example.test/expired.mp4", "https://cdn.example.test/fresh.mp4"]


def test_subtitle_filename_uses_the_same_base_name_as_video():
    title = "مقدمه خودکارسازی ویدئو 2 دقیقه"
    video_name = safe_filename(title, 7)
    vtt_name = subtitle_filename(title, 7)

    assert video_name == "7- مقدمه خودکارسازی.mp4"
    assert vtt_name == "7- مقدمه خودکارسازی.vtt"


def test_download_subtitle_refreshes_expired_url_once(monkeypatch, tmp_path):
    class FakeResponse:
        def __init__(self, content):
            self._content = content

        def read(self):
            return self._content

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    calls = []

    def fake_urlopen(request, timeout):
        calls.append(request.full_url)
        if len(calls) == 1:
            raise HTTPError(request.full_url, 403, "expired", None, None)
        return FakeResponse(b"\xef\xbb\xbfWEBVTT\n\n00:00:01.000 --> 00:00:02.000\nHello\n")

    monkeypatch.setattr(downloader, "urlopen", fake_urlopen)
    result = download_subtitle(
        "https://cdn.example.test/expired?file=captions.vtt",
        "Sample lesson",
        1,
        tmp_path,
        refresh_url=lambda: "https://cdn.example.test/fresh?file=captions.vtt",
    )

    assert result == tmp_path / "1- Sample lesson.vtt"
    assert result.read_bytes().startswith(b"\xef\xbb\xbfWEBVTT")
    assert calls == [
        "https://cdn.example.test/expired?file=captions.vtt",
        "https://cdn.example.test/fresh?file=captions.vtt",
    ]


def test_download_subtitle_rejects_non_vtt_content(monkeypatch, tmp_path):
    class FakeResponse:
        def read(self):
            return b"<html>not a subtitle</html>"

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    monkeypatch.setattr(downloader, "urlopen", lambda *_args, **_kwargs: FakeResponse())

    result = download_subtitle(
        "https://cdn.example.test/not-a-vtt-file",
        "Sample lesson",
        1,
        tmp_path,
    )

    assert result is None
    assert not (tmp_path / "1- Sample lesson.vtt").exists()
