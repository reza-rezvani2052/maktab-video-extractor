"""Download signed video and subtitle URLs while they are still valid."""

from __future__ import annotations

import re
import time
from collections.abc import Callable
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from rich.progress import (
    BarColumn,
    DownloadColumn,
    Progress,
    TextColumn,
    TimeRemainingColumn,
    TransferSpeedColumn,
)

from config import MAIN_URL, console


INVALID_FILENAME_CHARS = set('<>:"/\\|?*')
CHUNK_SIZE = 1024 * 1024
MAX_DOWNLOAD_ATTEMPTS = 3
RETRYABLE_HTTP_STATUS_CODES = {429, 500, 502, 503, 504}


def strip_duration_suffix(title: str) -> str:
    """Remove trailing video duration labels such as 'ویدئو 2 دقیقه' or 'ویدئو 1 ساعت و 5 دقیقه'."""
    pattern = re.compile(
        r"(?ix)"
        r"(?:\s|[._-])*(?:ویدئو|video)\s*"
        r"(?:"
        r"(?:\d+|[۰-۹]+)\s*(?:ساعت|hours?|hrs?|h)"
        r"(?:\s*(?:و|and)\s*)?"
        r")?"
        r"(?:"
        r"(?:\d+|[۰-۹]+)\s*(?:دقیقه|min|minutes?)"
        r")?"
        r"\s*$",
        re.UNICODE,
    )
    return pattern.sub("", title).strip(" .")


def safe_filename(title: str, index: int) -> str:
    """Return a Windows-safe, ordered filename for a lesson."""
    cleaned_title = strip_duration_suffix(title)
    cleaned_title = "".join(
        " " if char in INVALID_FILENAME_CHARS or ord(char) < 32 else char for char in cleaned_title
    )
    cleaned_title = re.sub(r"\s+", " ", cleaned_title).strip(" .")
    cleaned_title = cleaned_title[:180] or f"Lesson {index}"
    return f"{index}- {cleaned_title}.mp4"


def subtitle_filename(title: str, index: int) -> str:
    """Return a subtitle filename with exactly the same base name as its video."""
    return str(Path(safe_filename(title, index)).with_suffix(".vtt"))


def is_retryable_download_error(error: Exception) -> bool:
    """Return whether an error is likely temporary and safe to retry."""
    return not isinstance(error, HTTPError) or error.code in RETRYABLE_HTTP_STATUS_CODES


def download_video(
    url: str,
    title: str,
    index: int,
    download_dir: Path,
    *,
    refresh_url: Callable[[], str | None] | None = None,
) -> Path | None:
    """Download one video before its signed URL expires.

    An incomplete download remains as a .part file. A later call using a
    newly extracted URL resumes it when the CDN supports range requests.
    """
    download_dir.mkdir(parents=True, exist_ok=True)
    destination = download_dir / safe_filename(title, index)
    partial_path = destination.with_suffix(destination.suffix + ".part")

    if destination.exists():
        console.print(f"Already downloaded: {destination.name}", style="yellow")
        return destination

    current_url = url
    refreshed_url = False
    for attempt in range(1, MAX_DOWNLOAD_ATTEMPTS + 1):
        # A failed attempt may have written more bytes. Recalculate the range
        # so a retry resumes exactly where the partial file ends.
        offset = partial_path.stat().st_size if partial_path.exists() else 0
        headers = {"User-Agent": "Mozilla/5.0", "Referer": f"{MAIN_URL}/"}
        if offset:
            headers["Range"] = f"bytes={offset}-"
        try:
            response = urlopen(Request(current_url, headers=headers), timeout=60)
            status = getattr(response, "status", None)
            if status is None:
                status = response.getcode()
            if offset and status != 206:
                offset = 0
                partial_path.unlink(missing_ok=True)
                response.close()
                response = urlopen(
                    Request(current_url, headers={"User-Agent": "Mozilla/5.0", "Referer": f"{MAIN_URL}/"}),
                    timeout=60,
                )

            content_length = response.headers.get("Content-Length")
            total = offset + int(content_length) if content_length and content_length.isdigit() else None
            mode = "ab" if offset else "wb"

            with response, Progress(
                TextColumn("{task.description}"),
                BarColumn(),
                DownloadColumn(),
                TransferSpeedColumn(),
                TimeRemainingColumn(),
                console=console,
            ) as progress:
                task_id = progress.add_task(f"Downloading {index}- {title}", total=total, completed=offset)
                with partial_path.open(mode) as output_file:
                    while chunk := response.read(CHUNK_SIZE):
                        output_file.write(chunk)
                        progress.update(task_id, advance=len(chunk))

            partial_path.replace(destination)
            console.print(f"Saved: {destination}", style="green")
            return destination
        except HTTPError as error:
            if error.code == 403 and refresh_url and not refreshed_url:
                console.print("Video link expired; refreshing it once...", style="yellow")
                current_url = refresh_url() or ""
                refreshed_url = True
                if current_url:
                    continue
            if not is_retryable_download_error(error) or attempt == MAX_DOWNLOAD_ATTEMPTS:
                console.print(f"Download failed for '{title}': {error}", style="red")
                return None
        except (URLError, OSError, TimeoutError) as error:
            if attempt == MAX_DOWNLOAD_ATTEMPTS:
                console.print(f"Download failed for '{title}': {error}", style="red")
                return None

        delay_seconds = 2 ** (attempt - 1)
        console.print(
            f"Temporary download error; retrying in {delay_seconds}s ({attempt}/{MAX_DOWNLOAD_ATTEMPTS})...",
            style="yellow",
        )
        time.sleep(delay_seconds)

    return None


def download_subtitle(
    url: str,
    title: str,
    index: int,
    download_dir: Path,
    *,
    refresh_url: Callable[[], str | None] | None = None,
) -> Path | None:
    """Download one WebVTT subtitle using the same base filename as its video."""
    download_dir.mkdir(parents=True, exist_ok=True)
    destination = download_dir / subtitle_filename(title, index)

    if destination.exists():
        console.print(f"Already downloaded subtitle: {destination.name}", style="yellow")
        return destination

    current_url = url
    refreshed_url = False

    for attempt in range(1, MAX_DOWNLOAD_ATTEMPTS + 1):
        headers = {"User-Agent": "Mozilla/5.0", "Referer": f"{MAIN_URL}/"}
        try:
            with urlopen(Request(current_url, headers=headers), timeout=30) as response:
                content = response.read()

            # Avoid saving an HTML error page with a misleading .vtt extension.
            vtt_header = content.lstrip(b"\xef\xbb\xbf \t\r\n")
            if not vtt_header.startswith(b"WEBVTT"):
                console.print(
                    f"Subtitle download failed for '{title}': response is not a WebVTT file.",
                    style="red",
                )
                return None

            temporary_path = destination.with_suffix(destination.suffix + ".part")
            temporary_path.write_bytes(content)
            temporary_path.replace(destination)
            console.print(f"Saved subtitle: {destination}", style="green")
            return destination

        except HTTPError as error:
            if error.code == 403 and refresh_url and not refreshed_url:
                console.print("Subtitle link expired; refreshing it once...", style="yellow")
                refreshed_url = True
                try:
                    current_url = refresh_url() or ""
                except Exception as refresh_error:
                    console.print(f"Could not refresh subtitle URL: {refresh_error}", style="red")
                    return None
                if current_url:
                    continue
                console.print(f"Subtitle download failed for '{title}': could not refresh the URL.", style="red")
                return None

            if not is_retryable_download_error(error) or attempt == MAX_DOWNLOAD_ATTEMPTS:
                console.print(f"Subtitle download failed for '{title}': {error}", style="red")
                return None

        except (URLError, OSError, TimeoutError) as error:
            if attempt == MAX_DOWNLOAD_ATTEMPTS:
                console.print(f"Subtitle download failed for '{title}': {error}", style="red")
                return None

        delay_seconds = 2 ** (attempt - 1)
        console.print(
            f"Temporary subtitle download error; retrying in {delay_seconds}s "
            f"({attempt}/{MAX_DOWNLOAD_ATTEMPTS})...",
            style="yellow",
        )
        time.sleep(delay_seconds)

    return None
