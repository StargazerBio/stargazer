"""Tests for remote file fetching, against a local HTTP server."""

import asyncio
import hashlib
from pathlib import Path

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

from stargazer.utils import fetch
from stargazer.utils.fetch import RemoteFile, fetch_remote, geo_supplementary_url

BODY = b"barcode-1\nbarcode-2\n" * 100_000
BODY_SHA256 = hashlib.sha256(BODY).hexdigest()
BODY_MD5 = hashlib.md5(BODY).hexdigest()


@pytest.fixture
async def server():
    """A server of BODY at /data/barcodes.tsv.gz that counts its requests."""
    seen: list[dict] = []

    async def serve(request: web.Request) -> web.Response:
        seen.append(dict(request.headers))
        return web.Response(body=BODY)

    app = web.Application()
    app.router.add_get("/data/barcodes.tsv.gz", serve)
    async with TestServer(app) as srv:
        srv.requests = seen
        yield srv


@pytest.fixture
def downloads(tmp_path: Path) -> Path:
    """A download directory of its own, apart from the test's store."""
    return tmp_path / "downloads"


def _url(server) -> str:
    return str(server.make_url("/data/barcodes.tsv.gz"))


async def test_pinned_size_and_sha256_fetch(server, downloads: Path):
    """A matching pin downloads to the URL's basename and reports provenance."""
    fetched = await fetch_remote(
        RemoteFile(_url(server), size=len(BODY), sha256=BODY_SHA256), downloads
    )

    assert fetched.path == downloads / "barcodes.tsv.gz"
    assert fetched.path.read_bytes() == BODY
    assert (fetched.url, fetched.bytes, fetched.sha256) == (
        _url(server),
        2_000_000,
        BODY_SHA256,
    )
    assert sorted(p.name for p in downloads.iterdir()) == ["barcodes.tsv.gz"]


async def test_sha256_mismatch_raises_and_leaves_nothing(server, downloads: Path):
    """A wrong hash names the URL and the check, and leaves no file or .part."""
    wrong = "0" * 64
    with pytest.raises(ValueError) as exc:
        await fetch_remote(RemoteFile(_url(server), sha256=wrong), downloads)

    message = str(exc.value)
    assert _url(server) in message
    assert "sha256" in message
    assert wrong in message
    assert BODY_SHA256 in message
    assert not downloads.exists() or list(downloads.iterdir()) == []


async def test_size_mismatch_raises_and_leaves_nothing(server, downloads: Path):
    """A wrong size fails before any hash is considered."""
    with pytest.raises(ValueError, match="size") as exc:
        await fetch_remote(RemoteFile(_url(server), size=5), downloads)

    assert "expected 5, got 2000000" in str(exc.value)
    assert not downloads.exists() or list(downloads.iterdir()) == []


async def test_valid_existing_file_makes_no_request(server, downloads: Path):
    """A destination that already verifies is returned without touching the network."""
    pin = RemoteFile(_url(server), size=len(BODY), sha256=BODY_SHA256)
    await fetch_remote(pin, downloads)
    assert len(server.requests) == 1

    again = await fetch_remote(pin, downloads)

    assert len(server.requests) == 1
    assert (again.bytes, again.sha256) == (2_000_000, BODY_SHA256)


async def test_corrupt_existing_file_is_refetched(server, downloads: Path):
    """An existing file that fails its pin is replaced by a fresh download."""
    downloads.mkdir()
    (downloads / "barcodes.tsv.gz").write_bytes(b"truncated")

    fetched = await fetch_remote(
        RemoteFile(_url(server), sha256=BODY_SHA256), downloads
    )

    assert len(server.requests) == 1
    assert fetched.path.read_bytes() == BODY


async def test_md5_pin(server, downloads: Path):
    """An md5 pin is checked, and a wrong one raises."""
    fetched = await fetch_remote(RemoteFile(_url(server), md5=BODY_MD5), downloads)
    assert fetched.path.read_bytes() == BODY

    with pytest.raises(ValueError, match="md5"):
        await fetch_remote(RemoteFile(_url(server), md5="f" * 32), downloads / "other")


async def test_no_pin_returns_computed_sha256(server, downloads: Path):
    """With nothing pinned the sha256 of what arrived is reported."""
    fetched = await fetch_remote(RemoteFile(_url(server)), downloads)

    assert fetched.sha256 == BODY_SHA256
    assert fetched.bytes == 2_000_000


async def test_headers_are_sent(server, downloads: Path):
    """Caller headers go out with the request."""
    await fetch_remote(
        RemoteFile(_url(server)), downloads, headers={"User-Agent": "stargazer-test"}
    )

    assert server.requests[0]["User-Agent"] == "stargazer-test"


@pytest.mark.parametrize("url", ["ftp://example.org/a.gz", "file:///etc/hosts"])
async def test_non_http_scheme_raises(url, downloads: Path):
    """Only http and https are fetched."""
    with pytest.raises(ValueError, match="http"):
        await fetch_remote(RemoteFile(url), downloads)


class TestGeoSupplementaryUrl:
    """GEO's FTP layout for sample and series supplementary files."""

    def test_sample(self):
        """A GSM accession lives under its 'nnn' prefix directory."""
        assert geo_supplementary_url("GSM9903038", "barcodes.tsv.gz") == (
            "https://ftp.ncbi.nlm.nih.gov/geo/samples/GSM9903nnn/GSM9903038"
            "/suppl/barcodes.tsv.gz"
        )

    def test_series(self):
        """A GSE accession lives under geo/series."""
        assert geo_supplementary_url("GSE341264", "x_RAW.tar") == (
            "https://ftp.ncbi.nlm.nih.gov/geo/series/GSE341nnn/GSE341264"
            "/suppl/x_RAW.tar"
        )

    def test_short_accession(self):
        """Three digits or fewer collapse to the bare 'nnn' prefix."""
        assert geo_supplementary_url("GSE123", "f.txt.gz") == (
            "https://ftp.ncbi.nlm.nih.gov/geo/series/GSEnnn/GSE123/suppl/f.txt.gz"
        )

    @pytest.mark.parametrize("accession", ["GPL570", "GSM", "GSM12x", "gse123", "123"])
    def test_rejects_other_accessions(self, accession):
        """Anything that is not GSM or GSE plus digits is refused."""
        with pytest.raises(ValueError, match="accession"):
            geo_supplementary_url(accession, "f.gz")


async def test_stalled_connection_times_out_but_slow_download_does_not(
    downloads: Path, monkeypatch
):
    """Only silence ends a download: a body trickling in past the stall limit completes."""
    monkeypatch.setattr(
        fetch, "TIMEOUT", fetch.aiohttp.ClientTimeout(total=None, sock_read=0.3)
    )
    mode = {"stall": True}

    async def serve(request: web.Request) -> web.StreamResponse:
        response = web.StreamResponse(headers={"Content-Length": "4"})
        await response.prepare(request)
        for byte in (b"a", b"b", b"c", b"d"):
            await response.write(byte)
            await asyncio.sleep(2 if mode["stall"] else 0.15)
        return response

    app = web.Application()
    app.router.add_get("/data/slow.bin", serve)
    async with TestServer(app) as srv:
        url = str(srv.make_url("/data/slow.bin"))
        with pytest.raises(TimeoutError):
            await fetch_remote(RemoteFile(url), downloads)
        mode["stall"] = False
        fetched = await fetch_remote(RemoteFile(url), downloads)

    assert fetched.path.read_bytes() == b"abcd"
