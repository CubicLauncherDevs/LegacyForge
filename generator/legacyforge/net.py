import hashlib
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import atomic

USER_AGENT = "LegacyForge/1.0 (metadata generator; +https://github.com/CubicLauncherDevs/LegacyForge)"
MAX_DOWNLOAD_BYTES = 64 * 1024 * 1024
MAX_PLAIN_BYTES = 4 * 1024 * 1024
RETRIES = 4


class DownloadError(RuntimeError):
    pass


class DownloadNotFound(DownloadError):
    pass


class DownloadTooLarge(DownloadError):
    pass


class RangeNotSupported(DownloadError):
    pass


def _key(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()


def _sleep(attempt: int) -> None:
    if attempt:
        time.sleep(min(2 ** attempt, 20))


class Cache:
    def __init__(self, root: Path):
        self.root = root

    def path_for(self, url: str, suffix: str = "") -> Path:
        digest = _key(url + suffix)
        return self.root / digest[:2] / digest[2:]

    def contains(self, url: str) -> bool:
        return self.path_for(url).exists()

    def get(self, url: str, *, max_bytes: int = MAX_DOWNLOAD_BYTES, refresh: bool = False) -> bytes:
        path = self.path_for(url)
        if path.exists() and not refresh:
            return path.read_bytes()
        data = fetch(url, max_bytes=max_bytes)
        atomic.write_bytes(path, data)
        return data

    def get_text(self, url: str, *, refresh: bool = False) -> str:
        return self.get(url, max_bytes=MAX_PLAIN_BYTES, refresh=refresh).decode("utf-8").strip()

    def get_json(self, url: str, *, refresh: bool = False):
        return json.loads(self.get(url, max_bytes=MAX_PLAIN_BYTES, refresh=refresh))

    def try_get_text(self, url: str, *, refresh: bool = False, max_bytes: int = MAX_PLAIN_BYTES) -> str | None:
        try:
            return self.get(url, max_bytes=max_bytes, refresh=refresh).decode("utf-8").strip()
        except DownloadNotFound:
            return None

    def get_range(self, url: str, start: int, end: int, *, key: str | None = None) -> tuple[bytes, int]:
        tag = key or ""
        path = self.path_for(url, f"#range:{tag}:{start}-{end}")
        if path.exists():
            data = path.read_bytes()
            total = _read_total(path)
            if total is not None:
                return data, total
        data, total = fetch_range(url, start, end)
        atomic.write_bytes(path, data)
        atomic.write_bytes(path.with_suffix(".total"), str(total).encode("ascii"))
        return data, total

    def get_tail(self, url: str, length: int = 64 * 1024, *, key: str | None = None) -> tuple[bytes, int]:
        tag = key or ""
        path = self.path_for(url, f"#tail:{tag}:{length}")
        if path.exists():
            data = path.read_bytes()
            total = _read_total(path)
            if total is not None:
                return data, total
        data, total = fetch_range(url, None, length)
        atomic.write_bytes(path, data)
        atomic.write_bytes(path.with_suffix(".total"), str(total).encode("ascii"))
        return data, total


def _read_total(path: Path) -> int | None:
    total_path = path.with_suffix(".total")
    if not total_path.exists():
        return None
    try:
        return int(total_path.read_text(encoding="ascii"))
    except ValueError:
        return None


def _open(url: str, *, headers: dict[str, str] | None = None):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    return urllib.request.urlopen(request, timeout=60)


def fetch(url: str, *, max_bytes: int = MAX_DOWNLOAD_BYTES) -> bytes:
    last_error = None
    for attempt in range(RETRIES):
        _sleep(attempt)
        try:
            with _open(url) as response:
                declared = response.headers.get("Content-Length")
                if declared and int(declared) > max_bytes:
                    raise DownloadTooLarge(f"{url} exceeds {max_bytes} bytes")
                data = response.read(max_bytes + 1)
            if len(data) > max_bytes:
                raise DownloadTooLarge(f"{url} exceeds {max_bytes} bytes")
            return data
        except urllib.error.HTTPError as error:
            if error.code == 404:
                raise DownloadNotFound(f"{url}: HTTP 404") from error
            if error.code in (408, 425, 429) or error.code >= 500:
                last_error = error
                continue
            raise DownloadError(f"{url}: HTTP {error.code}") from error
        except (urllib.error.URLError, TimeoutError) as error:
            last_error = error
    raise DownloadError(f"{url}: {last_error}") from last_error


def fetch_range(url: str, start: int | None, end: int | None) -> tuple[bytes, int]:
    if start is None:
        header = f"bytes=-{end}"
    elif end is None:
        header = f"bytes={start}-"
    else:
        header = f"bytes={start}-{end}"
    last_error = None
    for attempt in range(RETRIES):
        _sleep(attempt)
        try:
            with _open(url, headers={"Range": header, "Accept-Encoding": "identity"}) as response:
                data = response.read(MAX_DOWNLOAD_BYTES + 1)
                if len(data) > MAX_DOWNLOAD_BYTES:
                    raise DownloadTooLarge(f"{url} exceeds {MAX_DOWNLOAD_BYTES} bytes")
                content_range = response.headers.get("Content-Range")
                if response.status == 200 or not content_range:
                    raise RangeNotSupported(f"{url} does not support range requests")
                total = int(content_range.rsplit("/", 1)[1])
                return data, total
        except urllib.error.HTTPError as error:
            if error.code == 404:
                raise DownloadNotFound(f"{url}: HTTP 404") from error
            if error.code in (408, 425, 429) or error.code >= 500:
                last_error = error
                continue
            raise DownloadError(f"{url}: HTTP {error.code}") from error
        except (urllib.error.URLError, TimeoutError) as error:
            last_error = error
    raise DownloadError(f"{url}: {last_error}") from last_error


def sha1(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def content_length(url: str) -> int | None:
    last_error = None
    for attempt in range(RETRIES):
        _sleep(attempt)
        try:
            request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=60) as response:
                value = response.headers.get("Content-Length")
                return int(value) if value else None
        except urllib.error.HTTPError as error:
            if error.code == 404:
                raise DownloadNotFound(f"{url}: HTTP 404") from error
            if error.code in (408, 425, 429) or error.code >= 500:
                last_error = error
                continue
            raise DownloadError(f"{url}: HTTP {error.code}") from error
        except (urllib.error.URLError, TimeoutError) as error:
            last_error = error
    raise DownloadError(f"{url}: {last_error}") from last_error
