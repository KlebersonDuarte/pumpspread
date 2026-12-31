import hashlib
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx

from pumpspread.errors import RefusedFile, SourceUnavailable, UnsafeAddress

ALLOWED_HOSTS = frozenset({"www.gov.br", "servicodados.ibge.gov.br"})
HEADERS = {"User-Agent": "open-data-client/1.0", "Accept-Encoding": "identity"}
RETRY_WAITS = (2, 8, 30)
MAX_WAIT = 120
MAX_REDIRECTS = 5
MAX_BYTES = 500 * 1024**2
TIMEOUT = httpx.Timeout(60, connect=20)


@dataclass(frozen=True)
class Download:
    path: Path
    sha256: str
    size: int
    size_confirmed: bool


class _TryAgain(Exception):
    def __init__(self, reason: str, wait: int = 0) -> None:
        super().__init__(reason)
        self.wait = wait


def new_client() -> httpx.Client:
    return httpx.Client(timeout=TIMEOUT)


def fetch(
    client: httpx.Client,
    url: str,
    folder: Path,
    *,
    sleep: Callable[[float], None] = time.sleep,
    max_bytes: int = MAX_BYTES,
) -> Download:
    waits = iter(RETRY_WAITS)
    while True:
        try:
            return _attempt(client, url, folder, max_bytes)
        except (_TryAgain, httpx.HTTPError) as error:
            wait = next(waits, None)
            reason = str(error) or type(error).__name__
            if wait is None:
                raise SourceUnavailable(f"gave up after 4 tries: {reason}") from error
            asked = error.wait if isinstance(error, _TryAgain) else 0
            sleep(min(max(wait, asked), MAX_WAIT))


def _attempt(client: httpx.Client, url: str, folder: Path, max_bytes: int) -> Download:
    address = _checked(url)
    for _ in range(MAX_REDIRECTS + 1):
        with client.stream("GET", address, headers=HEADERS, follow_redirects=False) as response:
            if response.has_redirect_location:
                address = _checked(response.headers["Location"], address)
                continue
            _check_status(response)
            return _save(response, folder, max_bytes)
    raise SourceUnavailable("too many redirects")


def _checked(url: str, base: httpx.URL | None = None) -> httpx.URL:
    try:
        address = base.join(url) if base else httpx.URL(url)
    except httpx.InvalidURL as error:
        raise UnsafeAddress("invalid address") from error
    if (
        address.scheme != "https"
        or address.host not in ALLOWED_HOSTS
        or address.port is not None
        or address.userinfo
    ):
        raise UnsafeAddress("address outside the official source")
    return address


def _check_status(response: httpx.Response) -> None:
    status = response.status_code
    if status in (408, 429) or status >= 500:
        asked = response.headers.get("Retry-After", "")
        seconds = int(asked) if asked.isascii() and asked.isdigit() else 0
        raise _TryAgain(f"the source answered {status}", seconds)
    if status != 200:
        raise SourceUnavailable(f"the source answered {status}")


def _save(response: httpx.Response, folder: Path, max_bytes: int) -> Download:
    digest, size = hashlib.sha256(), 0
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as file:
        path = Path(file.name)
        try:
            for chunk in response.iter_bytes():
                size += len(chunk)
                if size > max_bytes:
                    raise RefusedFile(f"file larger than {max_bytes} bytes")
                digest.update(chunk)
                file.write(chunk)
            announced = _announced_size(response)
            if announced is not None and announced != size:
                raise _TryAgain(f"received {size} of {announced} bytes")
        except BaseException:
            file.close()
            path.unlink()
            raise
    return Download(path, digest.hexdigest(), size, size_confirmed=announced is not None)


def _announced_size(response: httpx.Response) -> int | None:
    length = response.headers.get("Content-Length", "")
    if "Content-Encoding" in response.headers or not length.isdigit():
        return None
    return int(length)
