"""
### Public files fetched over HTTP, verified and kept as provenance.

`fetch_remote()` downloads a `RemoteFile` into a directory: to a `.part` file
first, checked against whatever the caller pinned (size, sha256, md5), then
renamed into place. When the file's size is pinned and the server honours HTTP
Range requests, it is fetched in parts side by side, each retried on its own
from the byte it reached; otherwise it is one stream. Neither has a time limit
on the whole download, only on a connection that stops delivering. A destination that already verifies is returned without a
request. With no hash pinned the sha256 of what arrived is computed and
reported, so the caller can pin it next time. The `FetchedFile` it returns
carries the path and the `{url, bytes, sha256}` a manifest records.
`geo_supplementary_url()` builds the NCBI GEO address of a sample's or
series' supplementary file.

spec: [docs/architecture/types.md](../architecture/types.md)
"""

import asyncio
import hashlib
import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlparse

import aiofiles
import aiohttp

CHUNK_BYTES = 1024 * 1024
TIMEOUT = aiohttp.ClientTimeout(total=None, sock_connect=30, sock_read=60)
PART_BYTES = 64 * 1024 * 1024
PARALLEL_PARTS = 4
PART_ATTEMPTS = 10
RETRY_DELAY = 30.0
GEO_BASE = "https://ftp.ncbi.nlm.nih.gov/geo"
_GEO_ACCESSION = re.compile(r"(GSM|GSE)(\d+)")


@dataclass
class RemoteFile:
    """A public file and whatever is known about its contents."""

    url: str
    size: int | None = None
    sha256: str | None = None
    md5: str | None = None


@dataclass
class FetchedFile:
    """A fetched file's local path and its provenance."""

    path: Path
    url: str
    bytes: int
    sha256: str


def _problem(file: RemoteFile, size: int, sha256: str, md5: str | None) -> str | None:
    """The first pinned value that `size`, `sha256` and `md5` contradict."""
    if file.size is not None and size != file.size:
        return f"size: expected {file.size}, got {size}"
    if file.sha256 is not None and sha256 != file.sha256.lower():
        return f"sha256: expected {file.sha256}, got {sha256}"
    if file.md5 is not None and md5 != file.md5.lower():
        return f"md5: expected {file.md5}, got {md5}"
    return None


def _digest(path: Path, want_md5: bool) -> tuple[int, str, str | None]:
    """Size, sha256 and (when asked) md5 of a file on disk."""
    sha, md5 = hashlib.sha256(), hashlib.md5() if want_md5 else None
    size = 0
    with path.open("rb") as fh:
        while chunk := fh.read(CHUNK_BYTES):
            size += len(chunk)
            sha.update(chunk)
            if md5:
                md5.update(chunk)
    return size, sha.hexdigest(), md5.hexdigest() if md5 else None


async def _supports_ranges(session: aiohttp.ClientSession, file: RemoteFile) -> bool:
    """Whether the server answers a one-byte Range request with the pinned size."""
    try:
        async with session.get(file.url, headers={"Range": "bytes=0-0"}) as response:
            return response.status == 206 and response.headers.get(
                "Content-Range", ""
            ).endswith(f"/{file.size}")
    except aiohttp.ClientError, TimeoutError:
        return False


async def _fetch_part(
    session: aiohttp.ClientSession,
    url: str,
    part: Path,
    start: int,
    end: int,
    slots: asyncio.Semaphore,
) -> None:
    """Write bytes `start` to `end` (inclusive) of `url` into `part` in place.

    A dropped or stalled connection is retried after a growing pause, asking
    only for the bytes still missing.
    """
    async with slots:
        for attempt in range(1, PART_ATTEMPTS + 1):
            try:
                async with (
                    session.get(
                        url, headers={"Range": f"bytes={start}-{end}"}
                    ) as response,
                    aiofiles.open(part, "r+b") as out,
                ):
                    response.raise_for_status()
                    if response.status != 206:
                        raise aiohttp.ClientError(f"{url}: Range ignored")
                    await out.seek(start)
                    async for chunk in response.content.iter_chunked(CHUNK_BYTES):
                        await out.write(chunk)
                        start += len(chunk)
                if start > end:
                    return
                raise aiohttp.ClientError(f"{url}: connection closed early")
            except aiohttp.ClientError, TimeoutError:
                if attempt == PART_ATTEMPTS:
                    raise
                await asyncio.sleep(RETRY_DELAY * attempt)


async def _download_parts(
    session: aiohttp.ClientSession, file: RemoteFile, part: Path
) -> None:
    """Fill `part` with `file` as ranged requests, `PARALLEL_PARTS` at a time."""
    assert file.size is not None
    with part.open("wb") as fh:
        fh.truncate(file.size)
    slots = asyncio.Semaphore(PARALLEL_PARTS)
    await asyncio.gather(
        *(
            _fetch_part(
                session,
                file.url,
                part,
                start,
                min(start + PART_BYTES, file.size) - 1,
                slots,
            )
            for start in range(0, file.size, PART_BYTES)
        )
    )


async def _download_stream(
    session: aiohttp.ClientSession, file: RemoteFile, part: Path
) -> None:
    """Write `file` into `part` as one stream."""
    async with session.get(file.url) as response:
        response.raise_for_status()
        async with aiofiles.open(part, "wb") as out:
            async for chunk in response.content.iter_chunked(CHUNK_BYTES):
                await out.write(chunk)


async def fetch_remote(
    file: RemoteFile,
    directory: Path,
    headers: dict[str, str] | None = None,
) -> FetchedFile:
    """Download `file` into `directory`, verified against what is pinned.

    The destination is `directory / <basename of the URL's path>`. One that
    already verifies is returned with no request; one that doesn't is replaced.
    With `file.size` pinned and a server that answers Range requests, the file
    arrives in `PART_BYTES` parts, `PARALLEL_PARTS` at a time, each retried up
    to `PART_ATTEMPTS` times; anything else is one stream. A connection that
    delivers nothing for 60 s counts as dropped.

    Raises:
        ValueError: the URL is not http(s) or has no file name, or the
            download fails a pinned size or hash. The message names the URL,
            the failed check, and expected against got. Nothing is left behind.
    """
    parsed = urlparse(file.url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"{file.url}: only http and https are fetched")
    name = Path(unquote(parsed.path)).name
    if not name:
        raise ValueError(f"{file.url}: no file name in the URL path")

    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    dest = directory / name
    want_md5 = file.md5 is not None

    if dest.is_file():
        size, sha256, md5 = await asyncio.to_thread(_digest, dest, want_md5)
        if _problem(file, size, sha256, md5) is None:
            return FetchedFile(dest, file.url, size, sha256)

    part = dest.with_name(name + ".part")
    try:
        async with aiohttp.ClientSession(timeout=TIMEOUT, headers=headers) as session:
            if file.size and await _supports_ranges(session, file):
                await _download_parts(session, file, part)
            else:
                await _download_stream(session, file, part)
        size, sha256, md5 = await asyncio.to_thread(_digest, part, want_md5)
        problem = _problem(file, size, sha256, md5)
        if problem:
            raise ValueError(f"{file.url}: {problem}")
        os.replace(part, dest)
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    return FetchedFile(dest, file.url, size, sha256)


def geo_supplementary_url(accession: str, filename: str) -> str:
    """The GEO FTP URL of a supplementary file of a GSM sample or GSE series.

    GEO groups accessions into directories named by replacing the last three
    digits with `nnn` (`GSM9903038` sits under `GSM9903nnn`); three digits or
    fewer give `GSEnnn` or `GSMnnn`.

    Raises:
        ValueError: `accession` is not GSM or GSE followed by digits.
    """
    match = _GEO_ACCESSION.fullmatch(accession)
    if not match:
        raise ValueError(f"{accession!r} is not a GEO accession (GSM or GSE + digits)")
    kind, digits = match.groups()
    group = "samples" if kind == "GSM" else "series"
    prefix = f"{kind}{digits[:-3]}nnn"
    return f"{GEO_BASE}/{group}/{prefix}/{accession}/suppl/{filename}"
