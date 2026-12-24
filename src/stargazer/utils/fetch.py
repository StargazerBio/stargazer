"""
### Public files fetched over HTTP, verified and kept as provenance.

`fetch_remote()` streams a `RemoteFile` into a directory: to a `.part` file
first, checked against whatever the caller pinned (size, sha256, md5), then
renamed into place. The download has no limit on its total time, only on a
connection that delivers nothing for 60 s. A destination that already verifies is returned without a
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


async def fetch_remote(
    file: RemoteFile,
    directory: Path,
    headers: dict[str, str] | None = None,
) -> FetchedFile:
    """Download `file` into `directory`, verified against what is pinned.

    The destination is `directory / <basename of the URL's path>`. One that
    already verifies is returned with no request; one that doesn't is replaced.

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
    sha, md5_hash = hashlib.sha256(), hashlib.md5() if want_md5 else None
    size = 0
    try:
        async with (
            aiohttp.ClientSession(timeout=TIMEOUT, headers=headers) as session,
            session.get(file.url) as response,
        ):
            response.raise_for_status()
            async with aiofiles.open(part, "wb") as out:
                async for chunk in response.content.iter_chunked(CHUNK_BYTES):
                    size += len(chunk)
                    sha.update(chunk)
                    if md5_hash:
                        md5_hash.update(chunk)
                    await out.write(chunk)
        sha256 = sha.hexdigest()
        problem = _problem(
            file, size, sha256, md5_hash.hexdigest() if md5_hash else None
        )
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
