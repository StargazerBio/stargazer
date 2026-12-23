"""
### Storage client.

Where asset bytes and metadata live, and the local cache in front of them.

- **Bytes** go to an object store through `flyte.storage`: a local directory
  when run locally, the user bucket on Union, reached as the user's own
  role. Each file is stored once per user at
  `<STARGAZER_STORE_ROOT>/users/<owner>/assets/<cid>/<name>`, where the
  owner is `STARGAZER_OWNER` (the Union subject) or `local`. A file uploaded
  in pieces, whose CID is known only at the end, stays where it was written,
  `users/<owner>/uploads/<upload id>/<name>`, and its row points there. The
  row's `name` is the file name to use, from the last time those bytes were
  stored; the one in the location is from the first.
- **Metadata** goes to the asset index (`stargazer.utils.index`), one row
  per CID, written after the bytes so a row never points at a missing file.
  A write that doesn't land raises; nothing is retried behind the caller's
  back.
- **Public data** lives on Pinata's public network. When `PINATA_JWT` is
  set, `query()` merges Pinata's public records in (the user's own row wins
  on a shared CID), and public files download from the IPFS gateway.
  `companions()` decides which public companions join the user's own.
- **A download** whose file is no longer where the asset says looks for it
  in the user's storage, then on the gateway, so a deleted file that was
  published is still fetched.
- **The cache** is `<STARGAZER_LOCAL>/<cid>/<name>`. Uploads seed it,
  downloads fill it, and `Asset.fetch()` hardlinks companions next to their
  asset. A file named by its own CID never changes; a companion linked into
  its asset's directory is relinked when a later fetch picks a different
  file of that name.

`get_client()` is the process-wide client, built from the environment on its
first call; `temp_dir()` hands a task a fresh directory for its outputs.

spec: [docs/architecture/configuration.md](../architecture/configuration.md)
"""

import asyncio
import functools
import os
import shutil
import tempfile
from pathlib import Path

import aiofiles
import aiohttp
import flyte.storage
from flyte.io import File

import stargazer.config  # also sets the env defaults
from stargazer.assets.asset import Asset
from stargazer.utils.cid import compute_cid
from stargazer.utils.index import SqlIndex, make_index
from stargazer.utils.pinata import (
    PinataClient,
    _check_new_file,
    _stamp_owner,
    upload_signed,
)
from stargazer.utils.publisher import PublisherClient
from stargazer.utils.query import generate_query_combinations


def _owner() -> str:
    """The folder name for this user's files: `STARGAZER_OWNER`, or `local`."""
    owner = os.environ.get("STARGAZER_OWNER") or "local"
    if "/" in owner or owner in (".", ".."):
        raise ValueError(f"STARGAZER_OWNER can't be a path: {owner!r}")
    return owner


def _materialize(
    src: Path, dest: Path, *, copy: bool = False, replace: bool = False
) -> None:
    """Atomically place `src` at `dest`, keeping an existing destination unless `replace` is set.

    Copy caller-owned sources; only cache-to-cache companion links share
    an inode. Separate temporary files let concurrent writers finish safely.
    """
    if src.resolve() == dest.resolve() or (dest.exists() and not replace):
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as pending:
        part = Path(pending.name)
    try:
        if copy:
            shutil.copy2(src, part)
        else:
            part.unlink()
            try:
                os.link(src, part)
            except OSError:
                shutil.copy2(src, part)
        part.replace(dest)
    finally:
        part.unlink(missing_ok=True)


def _makedirs(uri: str) -> None:
    """Create a directory under a local store root; a no-op on object stores."""
    flyte.storage.get_underlying_filesystem(path=uri).makedirs(uri, exist_ok=True)


def _set_stored(asset: Asset, cid: str, uri: str, name: str) -> None:
    """Point `asset` at its stored file."""
    asset.cid = cid
    asset.path = File(path=uri, name=name, hash=cid)


def _remove(uri: str) -> None:
    """Delete one stored file; an absent file is already deleted."""
    try:
        flyte.storage.get_underlying_filesystem(path=uri).rm(uri)
    except FileNotFoundError:
        pass


async def _fetch_http(url: str, dest: Path) -> None:
    """Stream a URL to `dest`.

    aiohttp rather than `flyte.storage`: flyte's HTTP filesystem can't read
    an `https://` path outside a task ("Timeout context manager should be
    used inside a task").
    """
    # aiohttp's default caps the whole request at 5 minutes, too short for a BAM.
    timeout = aiohttp.ClientTimeout(total=None, sock_connect=30, sock_read=60)
    async with (
        aiohttp.ClientSession(timeout=timeout) as session,
        session.get(url) as response,
    ):
        response.raise_for_status()
        async with aiofiles.open(dest, "wb") as fh:
            async for chunk in response.content.iter_chunked(1024 * 1024):
                await fh.write(chunk)


class StorageClient:
    """Object-store bytes, an asset index, an optional public tier, a local cache.

    Usage:
        client = get_client()
        await client.upload(asset, Path("s1.bam"))  # sets asset.cid and asset.path
        local = await client.download(asset)        # <local_dir>/<cid>/s1.bam
        rows = await client.query({"asset": "alignment", "sample_id": "S1"})
    """

    def __init__(
        self,
        local_dir: Path,
        store_root: str,
        index: SqlIndex,
        public: PinataClient | None = None,
        gateway: str | None = None,
        publisher: PublisherClient | None = None,
    ):
        """Wire the client.

        Args:
            local_dir: Temp space for task outputs and the download cache
            store_root: Object-store root (a local directory or a bucket URI)
            index: The asset index
            public: Pinata client for the public tier, or None for none
            gateway: IPFS gateway for public downloads (defaults to PINATA_GATEWAY)
            publisher: The service that signs public uploads, or None to
                upload with the public tier's own key
        """
        self.local_dir = Path(local_dir)
        self.local_dir.mkdir(parents=True, exist_ok=True)
        self.store_root = store_root.rstrip("/")
        self.index = index
        self.public = public
        self.publisher = publisher
        self.gateway = (gateway or os.environ["PINATA_GATEWAY"]).rstrip("/")

    def cache_path(self, cid: str, name: str) -> Path:
        """Where a file lives in the local cache."""
        for value in (cid, name):
            if not value or value in (".", "..") or "/" in value or "\\" in value:
                raise ValueError(f"Expected one path component, got {value!r}")
        target = self.local_dir / cid / name
        if not target.resolve().is_relative_to(self.local_dir.resolve()):
            raise ValueError(f"Cache path component escapes the cache: {name!r}")
        return target

    def gateway_uri(self, cid: str) -> str:
        """Where the public IPFS gateway serves `cid`."""
        return f"{self.gateway}/ipfs/{cid}"

    def _public_record(self, record: dict) -> dict:
        """A Pinata public record in index-row shape, located at the gateway."""
        cid = record["cid"]
        return {
            "cid": cid,
            "uri": self.gateway_uri(cid),
            "name": record.get("name") or cid,
            "keyvalues": record.get("keyvalues", {}),
        }

    async def upload(self, asset: Asset, path: Path) -> None:
        """Store `path` as `asset`: bytes to the store, then the index row.

        Sets `asset.cid` and `asset.path` (a File at the stored location) and
        seeds the local cache. Bytes the CID's row already points at, or
        already at the target path, aren't transferred again, but the row
        takes this file's name along with its keyvalues: an index shared by
        two VCFs has to be named for the one it was stored with last. Whatever
        the store or the index raises propagates: a row that doesn't land
        fails the upload.
        """
        path = Path(path)
        cid = await asyncio.to_thread(compute_cid, path)
        uri, _ = await self._stored_copy(cid)
        if uri is None:
            uri = f"{self.store_root}/users/{_owner()}/assets/{cid}/{path.name}"
            if not await flyte.storage.exists(uri):
                await asyncio.to_thread(_makedirs, uri.rsplit("/", 1)[0])
                await flyte.storage.put(str(path), uri)
        await self._index_as(asset, cid, uri, path.name)
        await asyncio.to_thread(
            _materialize, path, self.cache_path(cid, path.name), copy=True
        )

    async def _index_as(self, asset: Asset, cid: str, uri: str, name: str) -> None:
        """Write `asset`'s row, stamped with `_owner`, and point it at `uri`."""
        await self.index.upsert(
            {
                "cid": cid,
                "uri": uri,
                "name": name,
                "keyvalues": _stamp_owner(asset.to_keyvalues()),
            }
        )
        _set_stored(asset, cid, uri, name)

    async def _stored_copy(self, cid: str) -> tuple[str | None, str | None]:
        """The `(uri, name)` of the file the CID's row points at, if it exists."""
        row = await self.index.get(cid)
        if row is not None and await flyte.storage.exists(row["uri"]):
            return row["uri"], row["name"]
        return None, None

    async def _locate(self, cid: str) -> tuple[str, str]:
        """The `(uri, name)` to fetch `cid` from: the user's copy, else the gateway.

        A row whose file is gone still names it. So does a row pointing at
        the gateway, which `flyte.storage.exists` can't see outside a task.
        """
        row = await self.index.get(cid)
        if row is None:
            return self.gateway_uri(cid), cid
        if await flyte.storage.exists(row["uri"]):
            return row["uri"], row["name"]
        return self.gateway_uri(cid), row["name"]

    def staging_uri(self, upload_id: str, name: str) -> str:
        """Where a file uploaded in pieces is written, before its CID is known."""
        return f"{self.store_root}/users/{_owner()}/uploads/{upload_id}/{name}"

    async def adopt(self, asset: Asset, uri: str, cid: str) -> None:
        """Index a file already written to the store at `uri` as `asset`.

        For bytes that reached the store some other way than `upload`, such as
        a resumable upload from the browser, whose CID was worked out as they
        passed. When the user already has the CID stored, that copy and its
        row stay as they are and `uri` is deleted. Otherwise the row points at
        `uri`, stamped with `_owner` like any upload. Sets `asset.cid` and
        `asset.path` either way.
        """
        stored, name = await self._stored_copy(cid)
        if stored is not None and stored != uri:
            await asyncio.to_thread(_remove, uri)
            _set_stored(asset, cid, stored, name)
        else:
            await self._index_as(asset, cid, uri, uri.rsplit("/", 1)[-1])

    async def download(self, asset: Asset, directory: Path | None = None) -> Path:
        """Make a local copy of `asset` and return its path.

        The copy lives at `<local_dir>/<cid>/<name>`; with `directory` it is
        also linked into that directory (how companions land beside their
        asset), replacing a different file of the same name there. An asset
        with no CID is a local file that was never stored: it is returned in
        place. An asset with a CID and either no path, or a path with nothing
        at it, is located through the index, or failing that the public IPFS
        gateway, and its `path` is set to what was found. A path keeps its
        file name.

        Raises:
            FileNotFoundError: when the asset has neither a file nor a CID, no
                CID and its local file doesn't exist, or it had to be located
                and the gateway refuses it
        """
        if not asset.cid:
            if asset.path is None:
                raise FileNotFoundError("Asset has neither a file nor a CID")
            local = Path(asset.path.path)
            if not local.exists():
                raise FileNotFoundError(
                    f"{asset.path.path} doesn't exist and has no CID"
                )
            return local

        source = name = own = None
        if asset.path is not None:
            source = asset.path.path
            name = asset.path.name or source.rstrip("/").rsplit("/", 1)[-1]
            own = self.cache_path(asset.cid, name)
        located = source is None or (
            not own.exists()
            and not source.startswith(("http://", "https://"))
            and not await flyte.storage.exists(source)
        )
        if located:
            source, found = await self._locate(asset.cid)
            name = name or found
            own = self.cache_path(asset.cid, name)
        if not own.exists():
            if Path(source).exists():
                await asyncio.to_thread(_materialize, Path(source), own, copy=True)
            else:
                own.parent.mkdir(parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile(
                    dir=own.parent, delete=False
                ) as pending:
                    part = Path(pending.name)
                try:
                    if source.startswith(("http://", "https://")):
                        await _fetch_http(source, part)
                    else:
                        await flyte.storage.get(source, str(part))
                    part.replace(own)
                except aiohttp.ClientResponseError as exc:
                    if not located:
                        raise
                    raise FileNotFoundError(
                        f"{name} ({asset.cid}) is neither in your storage nor "
                        f"public (the gateway answered {exc.status}). Run the "
                        "workflow with overwrite_cache=True to make it again."
                    ) from exc
                finally:
                    part.unlink(missing_ok=True)
        if located:
            asset.path = File(path=source, name=name, hash=asset.cid)
        if directory is None:
            return own
        target = Path(directory) / name
        # A companion's name can now point at a newer CID. Replace its link
        # atomically so concurrent fetches never observe an unlinked target.
        await asyncio.to_thread(_materialize, own, target, replace=True)
        return target

    async def query(self, filters: dict) -> list[dict]:
        """Records matching every filter: the user's rows, then public-only ones.

        Args:
            filters: Keyvalue filters; a list value matches any of its entries

        Returns:
            Rows with `cid`, `uri`, `name` and `keyvalues`
        """
        rows = await self.index.query(filters)
        if self.public is None:
            return rows
        mine = {r["cid"] for r in rows}
        public: dict[str, dict] = {}
        for combo in generate_query_combinations(filters):
            for record in await self.public.query(combo):
                if record["cid"] not in mine:
                    public.setdefault(record["cid"], self._public_record(record))
        return [*rows, *public.values()]

    async def companions(self, cid: str) -> list[dict]:
        """Records whose `companion_of` is `cid`, from the caller and the publisher.

        The user's own rows come first, then public companions the caller
        published (`_owner` is `STARGAZER_OWNER`), so one published earlier
        and no longer in the store is fetched again. Then come public
        companions from whoever published `cid` itself; a file nobody
        published has no publisher to follow. Anyone else's are left out, so
        two publishers' builds of a popular reference never mix. A name
        already taken isn't taken again: of the user's own, the newest stands,
        and the publisher's fills in only what the user lacks.

        Returns:
            Rows with `cid`, `uri`, `name` and `keyvalues`
        """
        own = await self._own_companions(cid)
        rows = list(own.values())
        if self.public is None:
            return rows
        records = await self.public.query({"companion_of": cid})
        if not records:
            return rows
        parent = await self.public.get(cid)
        caller = os.environ.get("STARGAZER_OWNER")
        owners = [caller, parent["keyvalues"]["_owner"] if parent else None]
        taken = set(own)
        for owner in filter(None, owners):
            for record in records:
                public = self._public_record(record)
                if record["keyvalues"].get("_owner") == owner and (
                    public["name"] not in taken
                ):
                    taken.add(public["name"])
                    rows.append(public)
        return rows

    async def _own_companions(self, cid: str) -> dict[str, dict]:
        """The user's own rows whose `companion_of` is `cid`, newest per name."""
        own: dict[str, dict] = {}
        for row in await self.index.query({"companion_of": cid}):
            own.setdefault(row["name"], row)
        return own

    async def delete(self, asset: Asset) -> None:
        """Remove the asset's index row and, if it's in the store, its file.

        A row pointing at the IPFS gateway (a fetched bundle) has no stored
        file to remove. Idempotent.
        """
        row = await self.index.get(asset.cid)
        await self.index.delete(asset.cid)
        if row is not None and not row["uri"].startswith(("http://", "https://")):
            await asyncio.to_thread(_remove, row["uri"])

    async def publish(self, cid: str) -> list[dict]:
        """Put one of the user's stored assets on the public tier, with its companions.

        Uploads the stored file to Pinata's public network with its index
        row's keyvalues, then the user's own companions of it (newest per
        name, the ones `companions()` takes first), each with its own row's
        keyvalues, so a reference goes public with the indices tools need.
        `_owner` is restamped from `STARGAZER_OWNER`, as on any upload, and
        files over 100 MB go up in resumable chunks. With a publisher, each
        file goes to a URL it signs, which restamps `_owner` as the caller,
        and the public tier's key only reads. A companion already
        public beside `cid` under the same owner and CID isn't sent again.
        The user's rows stay, so the assets are in both tiers, and `query`
        keeps a row over its public duplicate.

        Args:
            cid: The stored asset to publish

        Returns:
            A public record (`cid`, `name`, `keyvalues`) for each file sent:
            the asset's first, then its companions' by name

        Raises:
            ValueError: with no public tier, for a CID that isn't in the
                user's index, for any file's keyvalues over Pinata's limits
                (checked for the whole set before anything is sent), or when
                Pinata assigns a different CID
        """
        if self.public is None:
            raise ValueError("No PINATA_JWT: there's no public tier to publish to")
        row = await self.index.get(cid)
        if row is None:
            raise ValueError(f"{cid} isn't in your storage")
        own = await self._own_companions(cid)
        public = (
            {
                (r["cid"], r["keyvalues"].get("_owner"))
                for r in await self.public.query({"companion_of": cid})
            }
            if own
            else set()
        )
        sends = [(row, _stamp_owner(dict(row["keyvalues"])))]
        for name in sorted(own):
            kv = _stamp_owner(dict(own[name]["keyvalues"]))
            if (own[name]["cid"], kv.get("_owner")) not in public:
                sends.append((own[name], kv))
        for _, kv in sends:
            _check_new_file(kv)
        return [await self._publish_row(r, kv) for r, kv in sends]

    async def _publish_row(self, row: dict, keyvalues: dict[str, str]) -> dict:
        """Upload the file an index row points at to the public tier, same CID."""
        cid = row["cid"]
        stored = Asset(cid=cid, path=File(path=row["uri"], name=row["name"], hash=cid))
        local = await self.download(stored)
        if self.publisher is not None:
            signed = await self.publisher.sign(row["name"], keyvalues)
            public_cid = await upload_signed(signed["url"], local)
            keyvalues = signed["keyvalues"]
        else:
            published = Asset(keyvalues=keyvalues)
            await self.public.upload(published, local)
            public_cid, keyvalues = published.cid, published.to_keyvalues()
        # Our CIDs are computed to match Pinata's, so a mismatch is a bug.
        if public_cid != cid:
            raise ValueError(
                f"Pinata stored {cid} as {public_cid}; the CIDs should match"
            )
        return {"cid": cid, "name": row["name"], "keyvalues": keyvalues}

    async def update_metadata(self, cid: str, keyvalues: dict[str, str]) -> dict:
        """Merge a metadata patch onto the user's index row, restamping `_owner`.

        Args:
            cid: The record to update
            keyvalues: Keys to add or overwrite; others are kept

        Raises:
            ValueError: when the user has no row for `cid`
        """
        return await self.index.merge(cid, _stamp_owner(dict(keyvalues)))


@functools.cache
def get_client() -> StorageClient:
    """The process's storage client, built from the environment on first call.

    Built on first call and not at import because Flyte injects `PINATA_JWT`
    just before a task runs, and a client built earlier would miss it and
    silently drop the public tier.

    `STARGAZER_STORE_ROOT`, `STARGAZER_INDEX_URL` and `STARGAZER_LOCAL` pick
    the store, the index and the cache; `PINATA_JWT` turns on the public
    tier, and
    `STARGAZER_PUBLISHER_URL` names the service that signs its uploads
    (`stargazer.utils.publisher`).

    Raises:
        RuntimeError: in a cluster task with no store or index set
            (`stargazer.config.require_cluster_storage`)
    """
    stargazer.config.require_cluster_storage()
    return StorageClient(
        local_dir=Path(os.environ["STARGAZER_LOCAL"]),
        store_root=os.environ["STARGAZER_STORE_ROOT"],
        index=make_index(os.environ["STARGAZER_INDEX_URL"]),
        public=PinataClient() if os.environ.get("PINATA_JWT") else None,
        publisher=PublisherClient.from_env(),
    )


def temp_dir() -> Path:
    """A fresh directory for one task's outputs, under `<local_dir>/temp/`.

    Each call makes a new one, so two tasks in one process never write the
    same file. Nothing removes them: a pod's disk goes with the pod, and a
    local `STARGAZER_LOCAL` is the user's to clear.
    """
    root = get_client().local_dir / "temp"
    root.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(dir=root))
