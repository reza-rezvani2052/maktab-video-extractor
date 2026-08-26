from types import SimpleNamespace

from downloader import safe_filename
from main import (
    APP_DIRECTORY,
    configure_playwright,
    is_course_page_accessible,
    normalize_course_url,
    parse_args,
    resolve_application_path,
)
import sys


def test_normalize_course_url_adds_https_scheme():
    assert normalize_course_url("maktabkhooneh.org/course/demo/") == "https://maktabkhooneh.org/course/demo/"


def test_normalize_course_url_accepts_lms_course_urls():
    assert normalize_course_url("https://www.maktabkhooneh.org/lms/course/demo/") == "https://www.maktabkhooneh.org/lms/course/demo/"


def test_normalize_course_url_rejects_non_maktab_host():
    assert normalize_course_url("https://example.com/course/demo/") is None


def test_normalize_course_url_rejects_non_course_path():
    assert normalize_course_url("https://maktabkhooneh.org/profile") is None


def test_safe_filename_replaces_invalid_path_characters():
    assert safe_filename('درس/عنوان: "test"?', 7) == "7- درس عنوان test.mp4"


def test_parse_args_supports_no_download(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["main.py", "https://maktabkhooneh.org/course/demo/", "--no-download"])
    args = parse_args()
    assert args.no_download is True
    assert args.url == "https://maktabkhooneh.org/course/demo/"


def test_resolve_application_path_uses_application_directory_for_relative_paths():
    assert resolve_application_path("results/links.txt") == APP_DIRECTORY / "results" / "links.txt"


def test_configure_playwright_supports_packaged_application(monkeypatch, tmp_path):
    executable = tmp_path / "MVE.exe"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(executable))

    assert configure_playwright() == tmp_path / "ms-playwright"


def test_course_accessibility_detects_site_error_message():
    class Body:
        def __init__(self):
            self.timeout = None

        def inner_text(self, *, timeout):
            self.timeout = timeout
            return "مشکلی در سرور وجود دارد"

    body = Body()
    page = SimpleNamespace(
        url="https://maktabkhooneh.org/course/demo/",
        locator=lambda selector: body,
    )

    accessible, message = is_course_page_accessible(
        page,
        SimpleNamespace(status=200),
        "https://maktabkhooneh.org/course/demo/",
    )

    assert accessible is False
    assert "server error" in message
    assert body.timeout == 5_000
