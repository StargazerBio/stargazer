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
    made = len(server.requests)

    again = await fetch_remote(pin, downloads)

    assert len(server.requests) == made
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


@pytest.fixture
def ranged_server():
    """Build a server of BODY that honours Range and can drop chosen requests."""

    async def start(drop_first: int = 0):
        state = {"ranges": [], "drops": drop_first}

        async def serve(request: web.Request) -> web.StreamResponse:
            spec = request.headers["Range"].removeprefix("bytes=")
            lo, hi = (int(n) for n in spec.split("-"))
            state["ranges"].append((lo, hi))
            data = BODY[lo : hi + 1]
            response = web.StreamResponse(
                status=206,
                headers={
                    "Content-Range": f"bytes {lo}-{hi}/{len(BODY)}",
                    "Content-Length": str(len(data)),
                },
            )
            await response.prepare(request)
            if hi > 0 and state["drops"] > 0:
                state["drops"] -= 1
                await response.write(data[: len(data) // 2])
                await asyncio.sleep(0.1)  # let the client read what was sent
                request.transport.close()
                return response
            await response.write(data)
            return response

        app = web.Application()
        app.router.add_get("/data/barcodes.tsv.gz", serve)
        srv = TestServer(app)
        await srv.start_server()
        srv.state = state
        return srv

    return start


async def test_ranged_fetch_resumes_after_dropped_connection(
    ranged_server, downloads: Path, monkeypatch
):
    """A connection cut mid-part is retried for the missing bytes only."""
    monkeypatch.setattr(fetch, "PART_BYTES", 500_000)
    monkeypatch.setattr(fetch, "RETRY_DELAY", 0)
    srv = await ranged_server(drop_first=2)
    try:
        fetched = await fetch_remote(
            RemoteFile(_url(srv), size=len(BODY), md5=BODY_MD5), downloads
        )
    finally:
        await srv.close()

    assert fetched.path.read_bytes() == BODY
    assert fetched.sha256 == BODY_SHA256
    ranges = srv.state["ranges"]
    assert (0, 0) in ranges
    parts = [r for r in ranges if r != (0, 0)]
    # four 500 kB parts, two of them asked for again, from past what arrived
    assert len(parts) == 6
    assert sum(1 for lo, _ in parts if lo % 500_000 != 0) == 2
    assert sorted(p.name for p in downloads.iterdir()) == ["barcodes.tsv.gz"]


async def test_ranged_fetch_that_never_completes_raises_and_cleans_up(
    ranged_server, downloads: Path, monkeypatch
):
    """When every attempt is cut, the error surfaces and no .part is left."""
    monkeypatch.setattr(fetch, "PART_BYTES", 1_000_000)
    monkeypatch.setattr(fetch, "RETRY_DELAY", 0)
    monkeypatch.setattr(fetch, "PART_ATTEMPTS", 3)
    srv = await ranged_server(drop_first=1000)
    try:
        with pytest.raises(Exception):  # noqa: B017
            await fetch_remote(RemoteFile(_url(srv), size=len(BODY)), downloads)
    finally:
        await srv.close()

    assert list(downloads.iterdir()) == []


async def test_server_without_range_falls_back_to_one_stream(
    server, downloads: Path, monkeypatch
):
    """The plain server ignores Range: the file is fetched whole, verified."""
    monkeypatch.setattr(fetch, "PART_BYTES", 500_000)
    fetched = await fetch_remote(
        RemoteFile(_url(server), size=len(BODY), md5=BODY_MD5), downloads
    )

    assert fetched.path.read_bytes() == BODY
    assert [r.get("Range") for r in server.requests] == ["bytes=0-0", None]
