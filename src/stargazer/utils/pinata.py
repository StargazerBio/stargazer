"""
### Pinata API v3 client for IPFS file storage.

Async, authenticated access to Pinata's public network:
- Uploading files with keyvalue metadata
- Querying files by keyvalue pairs
- Uploading through signed URLs, which need no key

Stargazer uses Pinata's public network only: shared data lives there,
readable by everyone and attributed by `_owner`. Every public write needs an
`_owner`, and reads skip a file without one. Private data lives in each
user's own store (`stargazer.utils.storage`), never on Pinata's private
network. `_owner` records who made a record and decides which public
companions a fetch takes. Writes need the full key, which only the
publisher service holds on a hosted tenant: it signs each upload, bound to
the owner it stamps, and pods read with a read key and upload through the
signed URL (`upload_signed`).

spec: [docs/architecture/configuration.md](../architecture/configuration.md)
"""

import base64
import json
import os
from pathlib import Path

import aiofiles
import aiohttp

from stargazer.assets.asset import Asset

# Pinata's plain multipart POST is capped at 100MB; larger files must use the
# resumable TUS endpoint. upload() switches paths at this threshold. Chunks
# must stay under Pinata's 50MB TUS limit; per-file ceiling is 10 GiB.
TUS_THRESHOLD_BYTES = 100 * 1024**2
TUS_CHUNK_BYTES = 48 * 1024**2

# Pinata refuses a new file with more keyvalues than this, `_owner` included
# (measured 2026-10-13: 9 stored, 10 rejected, on plain and signed uploads).
# A metadata update has no such limit, so only uploads are checked.
MAX_KEYVALUES = 9

# Pinata refuses a key or value longer than this on a new file (measured
# 2026-10-15: 250 stored, 251 refused). An update allows 255 and answers 256
# with a bare "malformed" 400; both are held to 250, so whatever can be
# edited onto a record could also be uploaded with it.
MAX_KEYVALUE_CHARS = 250

# The only Pinata network Stargazer uses. Private data lives in each user's own
# store; with the org's shared key, Pinata's private network would hide nothing.
NETWORK = "public"


def _tus_metadata(filename: str, keyvalues: dict[str, str]) -> str:
    """Encode TUS ``Upload-Metadata``: comma-joined ``key b64(value)`` pairs.

    Pinata reads ``filename``, ``network``, and ``keyvalues`` (stringified
    JSON) from this header on the creation POST.
    """
    return _encode_tus(
        {"filename": filename, "network": NETWORK, "keyvalues": json.dumps(keyvalues)}
    )


def _encode_tus(fields: dict[str, str]) -> str:
    """TUS ``Upload-Metadata`` for ``fields``: comma-joined ``key b64(value)`` pairs."""
    return ",".join(
        f"{k} {base64.b64encode(v.encode()).decode()}" for k, v in fields.items()
    )


def _record(f: dict) -> dict:
    """A Pinata file listing entry as a public record."""
    return {
        "cid": f["cid"],
        "name": f.get("name", ""),
        "keyvalues": f.get("keyvalues", {}),
        "network": NETWORK,
    }


def _stamp_owner(kv: dict[str, str]) -> dict[str, str]:
    """Inject ``_owner`` from STARGAZER_OWNER into upload keyvalues.

    Env wins: a rehydrated record must not carry a stale owner onto the
    re-upload of a derived artifact. With the env unset the dict passes
    through untouched, so manual attribution in scripts stays possible.
    """
    owner = os.environ.get("STARGAZER_OWNER")
    if owner:
        kv["_owner"] = owner
    return kv


def _check_owner(kv: dict[str, str]) -> None:
    """Raise unless `kv` carries an `_owner`.

    Every public record names who published it: companions follow their
    parent's `_owner`, and only the owner may edit a record from the page.
    Reads skip a record without one, since anyone with the key can upload
    straight to Pinata.
    """
    if not kv.get("_owner"):
        raise ValueError(
            "A public record needs an owner, and these keyvalues have no "
            "`_owner`: set STARGAZER_OWNER"
        )


def _owned(f: dict) -> bool:
    """Whether a Pinata file listing entry names its owner."""
    return bool(f.get("keyvalues", {}).get("_owner"))


def _check_keyvalue_count(kv: dict[str, str]) -> None:
    """Raise unless `kv` fits on a new Pinata file (``MAX_KEYVALUES`` keys).

    Checked before anything is sent: a plain upload past the cap would ship
    the whole file to get a 400.
    """
    if len(kv) > MAX_KEYVALUES:
        raise ValueError(
            f"An upload can carry at most {MAX_KEYVALUES} metadata fields, "
            f"counting the asset type and owner; this one has {len(kv)}."
        )


def _check_keyvalue_lengths(kv: dict[str, str]) -> None:
    """Raise unless every key and value is at most ``MAX_KEYVALUE_CHARS`` long.

    Checked before anything is sent, on uploads and updates alike. A list
    stored as one value (``source_samples``) is what runs long.
    """
    for key, value in kv.items():
        longest = max(len(key), len(value))
        if longest > MAX_KEYVALUE_CHARS:
            raise ValueError(
                "A metadata field's name and value can each be at most "
                f"{MAX_KEYVALUE_CHARS} characters; {key[:40]!r} has {longest}."
            )


def _check_new_file(kv: dict[str, str]) -> None:
    """Raise unless `kv` can go on a new public file: owned and within limits."""
    _check_keyvalue_count(kv)
    _check_keyvalue_lengths(kv)
    _check_owner(kv)


async def _post_file(url: str, headers: dict, path: Path, fields: dict) -> str:
    """Upload ``path`` as a multipart POST with ``fields``; return its CID."""
    async with aiohttp.ClientSession() as session:
        data = aiohttp.FormData()
        data.add_field("file", open(path, "rb"), filename=path.name)
        for name, value in fields.items():
            data.add_field(name, value)
        async with session.post(url, headers=headers, data=data) as response:
            response.raise_for_status()
            result = await response.json()
            return result.get("data", result)["cid"]


async def _tus_create(url: str, headers: dict, metadata: str, length: int) -> str:
    """Start a TUS upload of ``length`` bytes at ``url``; return the upload's URL."""
    async with (
        aiohttp.ClientSession() as session,
        session.post(
            url,
            headers={
                **headers,
                "Tus-Resumable": "1.0.0",
                "Content-Type": "application/offset+octet-stream",
                "Upload-Length": str(length),
                "Upload-Metadata": metadata,
            },
        ) as response,
    ):
        response.raise_for_status()
        return response.headers["Location"]


async def _tus_patch(
    location: str, headers: dict, offset: int, chunk: bytes
) -> str | None:
    """Send one TUS chunk; return the file's CID once the last one lands."""
    async with (
        aiohttp.ClientSession() as session,
        session.patch(
            location,
            headers={
                **headers,
                "Tus-Resumable": "1.0.0",
                "Upload-Offset": str(offset),
                "Content-Type": "application/offset+octet-stream",
            },
            data=chunk,
        ) as response,
    ):
        response.raise_for_status()
        return response.headers.get("Upload-Cid")


async def _upload_resumable(url: str, headers: dict, path: Path, metadata: str) -> str:
    """Upload ``path`` over TUS in ``TUS_CHUNK_BYTES`` chunks; return its CID."""
    location = await _tus_create(url, headers, metadata, path.stat().st_size)
    offset = 0
    cid = None
    async with aiofiles.open(path, "rb") as f:
        while chunk := await f.read(TUS_CHUNK_BYTES):
            cid = await _tus_patch(location, headers, offset, chunk)
            offset += len(chunk)
    if not cid:
        raise ValueError("TUS upload completed but returned no Upload-Cid")
    return cid


async def upload_signed(url: str, path: Path) -> str:
    """Upload ``path`` to a signed upload URL, with no key; return its CID.

    The URL binds the file's name, keyvalues and network, so only the bytes
    are sent. Files over ``TUS_THRESHOLD_BYTES`` go up resumably, against
    the same URL.

    Args:
        url: A signed upload URL (signed by the publisher service)
        path: The local file to upload
    """
    path = Path(path)
    if path.stat().st_size > TUS_THRESHOLD_BYTES:
        return await _upload_resumable(
            url, {}, path, _encode_tus({"filename": path.name})
        )
    return await _post_file(url, {}, path, {})


async def tus_create_signed(url: str, filename: str, length: int) -> str:
    """Start a TUS upload of ``length`` bytes against a signed URL, with no key.

    For relaying a file that arrives in pieces (the dashboard's browser
    uploads); the URL binds the file's keyvalues and network, so only its
    name is sent.

    Returns:
        The upload's URL, which each piece is sent to (``tus_patch_signed``)
    """
    return await _tus_create(url, {}, _encode_tus({"filename": filename}), length)


async def tus_patch_signed(location: str, offset: int, chunk: bytes) -> str | None:
    """Send one piece of a signed TUS upload, at most ``TUS_CHUNK_BYTES``.

    Returns:
        The file's CID once the piece completing it lands, else None
    """
    return await _tus_patch(location, {}, offset, chunk)


class PinataClient:
    """Async client for Pinata API v3, on Pinata's public network (`NETWORK`).

    Uploads and keyvalue queries. A pure remote transport: caching and
    gateway downloads are the storage client's job (`stargazer.utils.storage`).

    Usage:
        client = PinataClient()
        comp = Asset(keyvalues={"asset": "alignment", "sample_id": "NA12878"})
        await client.upload(comp, Path("data.bam"))  # sets comp.cid
        files = await client.query({"asset": "alignment", "sample_id": "NA12878"})
    """

    API_BASE = "https://api.pinata.cloud/v3"
    UPLOAD_BASE = "https://uploads.pinata.cloud/v3"

    def __init__(self, jwt: str | None = None):
        """Initialize Pinata client.

        Args:
            jwt: Pinata JWT token (defaults to PINATA_JWT env var)
        """
        self._jwt = jwt or os.environ.get("PINATA_JWT")

    @property
    def jwt(self) -> str:
        """Get JWT token, raising error if not set."""
        if not self._jwt:
            raise ValueError(
                "No Pinata key. Provide jwt=, set PINATA_JWT, or, on a "
                "cluster, set the PINATA_JWT Flyte secret."
            )
        return self._jwt

    def _headers(self) -> dict:
        """Get authorization headers."""
        return {"Authorization": f"Bearer {self.jwt}"}

    async def _files(self, session: aiohttp.ClientSession, cid: str) -> list[dict]:
        """The public network's file listings for `cid`, owned or not."""
        async with session.get(
            f"{self.API_BASE}/files/{NETWORK}",
            headers=self._headers(),
            params={"cid": cid},
        ) as response:
            response.raise_for_status()
            return (await response.json()).get("data", {}).get("files", [])

    async def upload(self, component: Asset, path: Path) -> None:
        """Upload a local file to IPFS via Pinata as `component`. Sets component.cid.

        Files up to ``TUS_THRESHOLD_BYTES`` go via the plain multipart POST;
        larger files use the resumable TUS endpoint.

        Args:
            component: Asset whose keyvalues describe the file
            path: The local file to upload

        Raises:
            ValueError: when the stamped keyvalues have no ``_owner``, more
                than ``MAX_KEYVALUES`` keys or one longer than
                ``MAX_KEYVALUE_CHARS``, before any bytes are sent
        """
        path = Path(path)
        kv = _stamp_owner(component.to_keyvalues())
        _check_new_file(kv)
        if path.stat().st_size > TUS_THRESHOLD_BYTES:
            component.cid = await _upload_resumable(
                f"{self.UPLOAD_BASE}/files",
                self._headers(),
                path,
                _tus_metadata(path.name, kv),
            )
        else:
            component.cid = await _post_file(
                f"{self.UPLOAD_BASE}/files",
                self._headers(),
                path,
                {"name": path.name, "network": NETWORK, "keyvalues": json.dumps(kv)},
            )

    async def query(self, keyvalues: dict[str, str]) -> list[dict]:
        """Query the public network's files by keyvalue metadata.

        Files with no `_owner` are left out.

        Args:
            keyvalues: Metadata key-value pairs to filter by

        Returns:
            List of matching file records with cid, name, keyvalues, and
            network
        """
        seen: dict[str, dict] = {}
        url = f"{self.API_BASE}/files/{NETWORK}"
        params: dict = {"pageLimit": 1000, "order": "DESC"}
        for key, value in keyvalues.items():
            params[f"keyvalues[{key}]"] = value

        async with aiohttp.ClientSession() as session:
            while True:
                async with session.get(
                    url, headers=self._headers(), params=params
                ) as response:
                    response.raise_for_status()
                    data = json.loads(await response.text())

                for f in data.get("data", {}).get("files", []):
                    if _owned(f):
                        seen.setdefault(f["cid"], _record(f))

                next_token = data.get("data", {}).get("next_page_token")
                if not next_token:
                    break
                params["pageToken"] = next_token

        return list(seen.values())

    async def get(self, cid: str) -> dict | None:
        """The public network's owned record for `cid`, or None if it has none.

        Returns:
            The record (cid, name, keyvalues, network), or None
        """
        async with aiohttp.ClientSession() as session:
            owned = [f for f in await self._files(session, cid) if _owned(f)]
        return _record(owned[0]) if owned else None
