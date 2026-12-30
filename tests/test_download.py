from collections.abc import Iterator
from hashlib import sha256
from pathlib import Path

import httpx
import pytest

from pumpspread.download import fetch
from pumpspread.errors import RefusedFile, SourceUnavailable, UnsafeAddress

from .factories import client, serving

URL = "https://www.gov.br/file.csv"


class Waits(list[float]):
    def __call__(self, seconds: float) -> None:
        self.append(seconds)


class BrokenStream(httpx.SyncByteStream):
    def __iter__(self) -> Iterator[bytes]:
        yield b"part"
        raise httpx.RemoteProtocolError("closed")


def test_download_keeps_hash_and_size(tmp_path: Path) -> None:
    result = fetch(serving(b"content"), URL, tmp_path)
    assert result.path.read_bytes() == b"content"
    assert (result.sha256, result.size) == (sha256(b"content").hexdigest(), 7)
    assert result.size_confirmed


def test_size_is_not_confirmed_without_content_length(tmp_path: Path) -> None:
    chunks = client(lambda _: httpx.Response(200, content=iter([b"con", b"tent"])))
    assert not fetch(chunks, URL, tmp_path).size_confirmed


@pytest.mark.parametrize("status", [429, 500, 503])
def test_retries_and_recovers(tmp_path: Path, status: int) -> None:
    answers = iter([httpx.Response(status), httpx.Response(200, content=b"ok")])
    waits = Waits()
    assert fetch(client(lambda _: next(answers)), URL, tmp_path, sleep=waits).size == 2
    assert waits == [2]


def test_gives_up_after_four_tries(tmp_path: Path) -> None:
    def offline(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline", request=request)

    waits = Waits()
    with pytest.raises(SourceUnavailable):
        fetch(client(offline), URL, tmp_path, sleep=waits)
    assert waits == [2, 8, 30]
    assert list(tmp_path.iterdir()) == []


def test_respects_retry_after_up_to_a_limit(tmp_path: Path) -> None:
    headers = iter(["20", "9999", "soon"])
    waits = Waits()

    def busy(_: httpx.Request) -> httpx.Response:
        return httpx.Response(429, headers={"Retry-After": next(headers, "0")})

    with pytest.raises(SourceUnavailable):
        fetch(client(busy), URL, tmp_path, sleep=waits)
    assert waits == [20, 120, 30]


@pytest.mark.parametrize("status", [403, 404, 410])
def test_does_not_insist_when_refused(tmp_path: Path, status: int) -> None:
    waits = Waits()
    with pytest.raises(SourceUnavailable, match=str(status)):
        fetch(client(lambda _: httpx.Response(status)), URL, tmp_path, sleep=waits)
    assert waits == []


def test_cut_connection_is_retried(tmp_path: Path) -> None:
    answers = iter([httpx.Response(200, stream=BrokenStream()), httpx.Response(200, content=b"ok")])
    assert fetch(client(lambda _: next(answers)), URL, tmp_path, sleep=Waits()).size == 2


def test_shorter_than_announced_is_retried(tmp_path: Path) -> None:
    short = httpx.Response(200, headers={"Content-Length": "10"}, stream=httpx.ByteStream(b"abc"))
    answers = iter([short, httpx.Response(200, content=b"complete")])
    assert fetch(client(lambda _: next(answers)), URL, tmp_path, sleep=Waits()).size == 8


def test_size_limit(tmp_path: Path) -> None:
    with pytest.raises(RefusedFile):
        fetch(serving(b"x" * 11), URL, tmp_path, max_bytes=10)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "url",
    [
        "http://www.gov.br/file.csv",
        "https://example.com/file.csv",
        "https://www.gov.br.example.com/file.csv",
        "https://gov.br@example.com/file.csv",
        "file:///etc/passwd",
        "https://www.gov.br:8443/file.csv",
    ],
)
def test_refuses_other_addresses(tmp_path: Path, url: str) -> None:
    with pytest.raises(UnsafeAddress):
        fetch(serving(b"x"), url, tmp_path)


def test_follows_redirect_only_inside_the_allowed_hosts(tmp_path: Path) -> None:
    def moved(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/file.csv":
            return httpx.Response(302, headers={"Location": "/new.csv"})
        return httpx.Response(200, content=b"moved")

    assert fetch(client(moved), URL, tmp_path).size == 5
    away = client(lambda _: httpx.Response(302, headers={"Location": "https://example.com/"}))
    with pytest.raises(UnsafeAddress):
        fetch(away, URL, tmp_path)
    loop = client(lambda _: httpx.Response(302, headers={"Location": URL}))
    with pytest.raises(SourceUnavailable):
        fetch(loop, URL, tmp_path)


def test_request_carries_no_project_or_personal_data(tmp_path: Path) -> None:
    seen: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, content=b"x")

    fetch(client(record), URL, tmp_path)
    assert seen[0].headers["User-Agent"] == "open-data-client/1.0"
