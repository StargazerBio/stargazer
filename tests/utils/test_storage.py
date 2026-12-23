"""Tests for the storage client: object-store bytes, SQLite index, local cache."""

from pathlib import Path

import flyte
import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer
from conftest import FakePublicTier, make_client
from flyte.io import File
from flyte.types import TypeEngine

import stargazer.utils.storage as storage_mod
from stargazer import config
from stargazer.assets import (
    R1,
    AlignerIndex,
    Alignment,
    Reference,
    ReferenceIndex,
    SequenceDict,
    Variants,
    VariantsIndex,
)
from stargazer.utils.cid import compute_cid
from stargazer.utils.storage import get_client


@pytest.fixture
def client(tmp_path, monkeypatch):
    """The default client, on a store and index right under tmp_path."""
    c = make_client(tmp_path)
    monkeypatch.setattr(storage_mod, "get_client", lambda: c)
    return c


def _write(path: Path, data: bytes) -> Path:
    """Write bytes to a fresh file and return its path."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


async def test_upload_stores_by_cid_and_indexes(client, tmp_path):
    """Bytes land at users/local/assets/<cid>/<name>; the asset gets a File and a row."""
    bam = _write(tmp_path / "work" / "s1.bam", b"BAM\x01")
    cid = compute_cid(bam)

    aln = await Alignment.store(bam, sample_id="S1")

    uri = f"{tmp_path}/store/users/local/assets/{cid}/s1.bam"
    assert aln.cid == cid
    assert isinstance(aln.path, File)
    assert (aln.path.path, aln.path.name, aln.path.hash) == (uri, "s1.bam", cid)
    assert Path(uri).read_bytes() == b"BAM\x01"
    [row] = await client.index.query({"asset": "alignment", "sample_id": "S1"})
    assert (row["cid"], row["uri"], row["name"]) == (cid, uri, "s1.bam")


async def test_upload_stamps_owner(client, tmp_path, monkeypatch):
    """STARGAZER_OWNER names the user folder and is stamped as `_owner`."""
    monkeypatch.setenv("STARGAZER_OWNER", "387300641116005877")
    bam = _write(tmp_path / "work" / "s1.bam", b"BAM\x02")

    aln = await Alignment.store(bam, sample_id="S1")

    assert "/users/387300641116005877/assets/" in aln.path.path
    [row] = await client.index.query({"asset": "alignment"})
    assert row["keyvalues"]["_owner"] == "387300641116005877"


async def test_fetch_downloads_into_cid_dir_with_real_name(
    client, tmp_path, monkeypatch
):
    """A fresh cache downloads to <local_dir>/<cid>/<name> and returns that path."""
    bam = _write(tmp_path / "work" / "s1.bam", b"BAM\x03")
    aln = await Alignment.store(bam, sample_id="S1")

    fresh = make_client(tmp_path, cache="fresh_cache")
    monkeypatch.setattr(storage_mod, "get_client", lambda: fresh)
    local = await aln.fetch()

    assert local == tmp_path / "fresh_cache" / aln.cid / "s1.bam"
    assert local.read_bytes() == b"BAM\x03"


async def test_fetch_is_a_cache_hit_after_upload(client, tmp_path):
    """An upload seeds the cache, so fetch doesn't need the store."""
    bam = _write(tmp_path / "work" / "s1.bam", b"BAM\x04")
    aln = await Alignment.store(bam, sample_id="S1")
    Path(aln.path.path).unlink()

    local = await aln.fetch()

    assert local.read_bytes() == b"BAM\x04"


async def test_fetch_returns_an_unstored_local_file_as_is(client, tmp_path):
    """An asset built from a local file that was never uploaded is used in place."""
    fa = _write(tmp_path / "loose" / "ref.fa", b">chr1\nA\n")

    local = await Reference(path=fa, build="T").fetch()

    assert local == fa


async def test_fetch_resolves_a_bare_cid_through_the_index(
    client, tmp_path, monkeypatch
):
    """An asset with only a CID finds its file through the index."""
    aln = await Alignment.store(
        _write(tmp_path / "w" / "s1.bam", b"BAM\x07"), sample_id="S1"
    )

    pod = make_client(tmp_path, cache="c3")
    monkeypatch.setattr(storage_mod, "get_client", lambda: pod)
    local = await Alignment(cid=aln.cid).fetch()

    assert local.name == "s1.bam"
    assert local.read_bytes() == b"BAM\x07"


def _listing(directory: Path) -> dict[str, bytes]:
    """Every file in `directory`, name to bytes."""
    return {p.name: p.read_bytes() for p in directory.iterdir()}


async def test_fetch_takes_own_and_publisher_companions_but_no_one_elses(
    tmp_path, monkeypatch
):
    """The caller's private and public companions, then the publisher's.

    A name the caller already has isn't taken again from the publisher, and
    a companion from anyone else is left out.
    """
    monkeypatch.setenv("STARGAZER_OWNER", "me")
    public = FakePublicTier(tmp_path / "gateway")
    c = make_client(tmp_path, public=public, gateway=str(public.gateway))
    monkeypatch.setattr(storage_mod, "get_client", lambda: c)
    ref = await Reference.store(
        _write(tmp_path / "w" / "ref.fa", b">chr1\nACGT\n"), build="T"
    )
    await AlignerIndex.store(
        _write(tmp_path / "w" / "ref.fa.bwt", b"my bwt"),
        aligner="bwa",
        build="T",
        companion_of=ref.cid,
    )
    public.add("ref.fa", b">chr1\nACGT\n", asset="reference", _owner="maintainer")
    public.add("ref.fa.bwt", b"their bwt", companion_of=ref.cid, _owner="maintainer")
    public.add("ref.fa.sa", b"their sa", companion_of=ref.cid, _owner="maintainer")
    public.add("ref.fa.amb", b"my amb", companion_of=ref.cid, _owner="me")
    public.add("ref.fa.pac", b"other pac", companion_of=ref.cid, _owner="someone")

    pod = make_client(tmp_path, cache="pod", public=public, gateway=str(public.gateway))
    monkeypatch.setattr(storage_mod, "get_client", lambda: pod)
    local = await ref.fetch()

    assert _listing(local.parent) == {
        "ref.fa": b">chr1\nACGT\n",
        "ref.fa.bwt": b"my bwt",
        "ref.fa.sa": b"their sa",
        "ref.fa.amb": b"my amb",
    }


async def test_fetch_fills_in_public_companions_when_the_user_has_none(
    tmp_path, monkeypatch
):
    """A private copy of a public reference, with no companions of its own, gets the public ones."""
    public = FakePublicTier(tmp_path / "gateway")
    c = make_client(tmp_path, public=public, gateway=str(public.gateway))
    monkeypatch.setattr(storage_mod, "get_client", lambda: c)
    ref = await Reference.store(
        _write(tmp_path / "w" / "ref.fa", b">chr1\nACGT\n"), build="T"
    )
    public.add("ref.fa", b">chr1\nACGT\n", asset="reference", _owner="maintainer")
    public.add(
        "ref.fa.fai", b"chr1\t4\t6\t4\t5\n", companion_of=ref.cid, _owner="maintainer"
    )

    pod = make_client(tmp_path, cache="pod", public=public, gateway=str(public.gateway))
    monkeypatch.setattr(storage_mod, "get_client", lambda: pod)
    local = await ref.fetch()

    assert _listing(local.parent) == {
        "ref.fa": b">chr1\nACGT\n",
        "ref.fa.fai": b"chr1\t4\t6\t4\t5\n",
    }
    assert public.queries == [{"companion_of": ref.cid}]


async def test_a_companion_stored_later_replaces_the_cached_public_one(
    tmp_path, monkeypatch
):
    """The user's own `.bwt`, stored after a fetch linked the public one, is linked on the next."""
    public = FakePublicTier(tmp_path / "gateway")
    c = make_client(tmp_path, public=public, gateway=str(public.gateway))
    monkeypatch.setattr(storage_mod, "get_client", lambda: c)
    ref = await Reference.store(
        _write(tmp_path / "w" / "ref.fa", b">chr1\nACGT\n"), build="T"
    )
    public.add("ref.fa", b">chr1\nACGT\n", asset="reference", _owner="maintainer")
    public.add("ref.fa.bwt", b"their bwt", companion_of=ref.cid, _owner="maintainer")
    await ref.fetch()

    await AlignerIndex.store(
        _write(tmp_path / "w" / "ref.fa.bwt", b"my bwt"),
        aligner="bwa",
        build="T",
        companion_of=ref.cid,
    )
    local = await ref.fetch()

    assert _listing(local.parent) == {
        "ref.fa": b">chr1\nACGT\n",
        "ref.fa.bwt": b"my bwt",
    }


async def test_fetch_links_the_newest_of_the_users_companions_of_one_name(
    client, tmp_path
):
    """Two of the user's own `ref.dict`s: the one stored last is linked."""
    ref = await Reference.store(
        _write(tmp_path / "w" / "ref.fa", b">chr1\nACGT\n"), build="T"
    )
    for data in (b"UR:/old", b"UR:/new"):
        await SequenceDict.store(
            _write(tmp_path / data.decode()[4:] / "ref.dict", data),
            build="T",
            companion_of=ref.cid,
        )

    local = await ref.fetch()

    assert _listing(local.parent) == {
        "ref.fa": b">chr1\nACGT\n",
        "ref.dict": b"UR:/new",
    }


async def test_a_companion_named_like_its_asset_leaves_the_asset_alone(
    client, tmp_path
):
    """The asset's own cached file keeps its bytes."""
    ref = await Reference.store(
        _write(tmp_path / "w" / "ref.fa", b">chr1\nACGT\n"), build="T"
    )
    await AlignerIndex.store(
        _write(tmp_path / "x" / "ref.fa", b"NOT A FASTA"),
        aligner="bwa",
        build="T",
        companion_of=ref.cid,
    )

    local = await ref.fetch()

    assert local.read_bytes() == b">chr1\nACGT\n"


async def test_without_a_public_parent_only_the_callers_public_companions_count(
    tmp_path, monkeypatch
):
    """A file nobody published has no publisher to follow; the caller's own still come."""
    monkeypatch.setenv("STARGAZER_OWNER", "me")
    public = FakePublicTier(tmp_path / "gateway")
    c = make_client(tmp_path, public=public, gateway=str(public.gateway))
    monkeypatch.setattr(storage_mod, "get_client", lambda: c)
    ref = await Reference.store(
        _write(tmp_path / "w" / "ref.fa", b">chr1\nACGT\n"), build="T"
    )
    public.add(
        "ref.fa.fai", b"chr1\t4\t6\t4\t5\n", companion_of=ref.cid, _owner="someone"
    )
    public.add("ref.fa.dict", b"@HD", companion_of=ref.cid, _owner="me")

    assert [r["name"] for r in await c.companions(ref.cid)] == ["ref.fa.dict"]


async def test_query_merges_public_tier(tmp_path, monkeypatch):
    """Public records join the user's rows by CID; the user's own row wins."""

    public = FakePublicTier()
    c = make_client(tmp_path, public=public)
    monkeypatch.setattr(storage_mod, "get_client", lambda: c)
    ref = await Reference.store(_write(tmp_path / "w" / "x.fa", b">x\n"), build="T")
    public.records = [
        {"cid": "bafyPublic", "name": "pub.fa", "keyvalues": {"asset": "reference"}},
        {
            "cid": ref.cid,
            "name": "x.fa",
            "keyvalues": {"asset": "reference", "who": "public"},
        },
    ]

    rows = {r["cid"]: r for r in await c.query({"asset": "reference"})}

    assert set(rows) == {ref.cid, "bafyPublic"}
    assert rows[ref.cid]["uri"] == ref.path.path
    assert rows["bafyPublic"]["uri"].endswith("/ipfs/bafyPublic")


async def test_delete_removes_row_and_bytes(client, tmp_path):
    """Delete drops the index row and the stored file."""
    aln = await Alignment.store(
        _write(tmp_path / "w" / "s1.bam", b"BAM\x05"), sample_id="S1"
    )
    stored = Path(aln.path.path)

    await client.delete(aln)

    assert await client.index.get(aln.cid) is None
    assert not stored.exists()


async def test_delete_leaves_the_gateway_alone_for_a_fetched_bundle(client):
    """A row pointing at the IPFS gateway goes; there's no stored file to remove."""
    cid = "bafyBundled"
    await client.index.upsert(
        {
            "cid": cid,
            "uri": client.gateway_uri(cid),
            "name": "ref.fa",
            "keyvalues": {"asset": "reference"},
        }
    )

    await client.delete(Reference(cid=cid))

    assert await client.index.get(cid) is None


async def test_update_metadata_merges_and_stamps_owner(client, tmp_path, monkeypatch):
    """A metadata patch merges onto the row and restamps `_owner`."""
    aln = await Alignment.store(
        _write(tmp_path / "w" / "s1.bam", b"BAM\x06"), sample_id="S1"
    )
    monkeypatch.setenv("STARGAZER_OWNER", "u1")

    row = await client.update_metadata(aln.cid, {"tool": "bwa"})

    assert row["keyvalues"]["tool"] == "bwa"
    assert row["keyvalues"]["sample_id"] == "S1"
    assert row["keyvalues"]["_owner"] == "u1"


async def test_publish_sends_the_stored_file_and_its_keyvalues(tmp_path, monkeypatch):
    """Publishing uploads the stored bytes with the row's keyvalues, same CID."""
    monkeypatch.setenv("STARGAZER_OWNER", "u1")
    public = FakePublicTier()
    c = make_client(tmp_path, public=public)
    monkeypatch.setattr(storage_mod, "get_client", lambda: c)
    aln = await Alignment.store(
        _write(tmp_path / "w" / "s1.bam", b"BAM\x07"), sample_id="S1"
    )
    row = await c.index.get(aln.cid)

    records = await c.publish(aln.cid)

    assert public.uploads == [
        {"bytes": b"BAM\x07", "name": "s1.bam", "keyvalues": row["keyvalues"]}
    ]
    assert row["keyvalues"]["_owner"] == "u1"
    assert records == [
        {"cid": aln.cid, "name": "s1.bam", "keyvalues": row["keyvalues"]}
    ]


class _StandInPublisher:
    """Signs every file to `url`, stamping the owner the service would."""

    def __init__(self, url: str):
        """Sign every request to `url`."""
        self.url = url
        self.signed: list[tuple[str, dict]] = []

    async def sign(self, filename: str, keyvalues: dict) -> dict:
        """Log the request; the signed keyvalues carry the service's `_owner`."""
        self.signed.append((filename, dict(keyvalues)))
        return {"url": self.url, "keyvalues": {**keyvalues, "_owner": "subject-1"}}


async def test_publish_through_a_publisher_uploads_to_its_signed_url(
    tmp_path, monkeypatch
):
    """With a publisher the pod's key never uploads: the bytes go to the signed URL."""
    monkeypatch.setenv("STARGAZER_OWNER", "u1")
    received = []

    async def signed_upload(request):
        """Pinata's answer to an upload through a signed URL."""
        form = await request.post()
        data = form["file"].file.read()
        received.append((dict(request.headers).get("Authorization"), data))
        path = tmp_path / "received"
        path.write_bytes(data)
        return web.json_response({"data": {"cid": compute_cid(path)}})

    app = web.Application()
    app.router.add_post("/v3/files/signed-1", signed_upload)
    async with TestServer(app) as server:
        publisher = _StandInPublisher(str(server.make_url("/v3/files/signed-1")))
        public = FakePublicTier()
        c = make_client(tmp_path, public=public, publisher=publisher)
        monkeypatch.setattr(storage_mod, "get_client", lambda: c)
        aln = await Alignment.store(
            _write(tmp_path / "w" / "s1.bam", b"BAM\x08"), sample_id="S1"
        )
        row = await c.index.get(aln.cid)

        records = await c.publish(aln.cid)

    assert public.uploads == []
    assert publisher.signed == [("s1.bam", row["keyvalues"])]
    assert received == [(None, b"BAM\x08")]
    assert records == [
        {
            "cid": aln.cid,
            "name": "s1.bam",
            "keyvalues": {**row["keyvalues"], "_owner": "subject-1"},
        }
    ]


async def _reference_with_two_companions(tmp_path) -> tuple[Reference, list[dict]]:
    """A stored reference with a `.fai` and a `.bwt`, and their index rows."""
    ref = await Reference.store(
        _write(tmp_path / "w" / "ref.fa", b">chr1\nACGT\n"), build="T"
    )
    fai = await ReferenceIndex.store(
        _write(tmp_path / "w" / "ref.fa.fai", b"chr1\t4\t6\t4\t5\n"),
        companion_of=ref.cid,
    )
    bwt = await AlignerIndex.store(
        _write(tmp_path / "w" / "ref.fa.bwt", b"bwt"),
        aligner="bwa",
        build="T",
        companion_of=ref.cid,
    )
    client = storage_mod.get_client()
    rows = [await client.index.get(a.cid) for a in (ref, fai, bwt)]
    return ref, rows


async def test_publish_sends_the_assets_companions_with_it(tmp_path, monkeypatch):
    """A reference goes public with its companions, each with its own keyvalues."""
    monkeypatch.setenv("STARGAZER_OWNER", "u1")
    public = FakePublicTier()
    c = make_client(tmp_path, public=public)
    monkeypatch.setattr(storage_mod, "get_client", lambda: c)
    ref, rows = await _reference_with_two_companions(tmp_path)

    records = await c.publish(ref.cid)

    assert [(u["name"], u["bytes"]) for u in public.uploads] == [
        ("ref.fa", b">chr1\nACGT\n"),
        ("ref.fa.bwt", b"bwt"),
        ("ref.fa.fai", b"chr1\t4\t6\t4\t5\n"),
    ]
    ref_row, fai_row, bwt_row = rows
    assert records == [
        {"cid": r["cid"], "name": r["name"], "keyvalues": r["keyvalues"]}
        for r in (ref_row, bwt_row, fai_row)
    ]
    assert records[1]["keyvalues"]["companion_of"] == ref.cid
    assert records[1]["keyvalues"]["aligner"] == "bwa"


async def test_publish_refuses_the_set_when_a_companion_is_over_the_limits(
    tmp_path, monkeypatch
):
    """One companion over the keyvalue cap stops the whole set; nothing is sent."""
    monkeypatch.setenv("STARGAZER_OWNER", "u1")
    public = FakePublicTier()
    c = make_client(tmp_path, public=public)
    monkeypatch.setattr(storage_mod, "get_client", lambda: c)
    ref, rows = await _reference_with_two_companions(tmp_path)
    await c.update_metadata(rows[2]["cid"], {f"x{i}": "y" for i in range(9)})

    with pytest.raises(ValueError, match="at most 9 metadata fields"):
        await c.publish(ref.cid)
    assert public.uploads == []


async def test_publish_skips_a_companion_already_public(tmp_path, monkeypatch):
    """A companion the user already published beside this parent isn't sent again."""
    monkeypatch.setenv("STARGAZER_OWNER", "u1")
    public = FakePublicTier(tmp_path / "gateway")
    c = make_client(tmp_path, public=public)
    monkeypatch.setattr(storage_mod, "get_client", lambda: c)
    ref, rows = await _reference_with_two_companions(tmp_path)
    public.add("ref.fa.fai", b"chr1\t4\t6\t4\t5\n", **rows[1]["keyvalues"])

    records = await c.publish(ref.cid)

    assert [u["name"] for u in public.uploads] == ["ref.fa", "ref.fa.bwt"]
    assert [r["name"] for r in records] == ["ref.fa", "ref.fa.bwt"]


async def test_publish_refuses_without_a_public_tier(client, tmp_path):
    """No Pinata key means nothing to publish to."""
    aln = await Alignment.store(
        _write(tmp_path / "w" / "s1.bam", b"BAM\x08"), sample_id="S1"
    )

    with pytest.raises(ValueError, match="public tier"):
        await client.publish(aln.cid)


async def test_publish_refuses_an_unknown_cid(tmp_path, monkeypatch):
    """Only the user's own stored assets can be published; nothing is sent."""
    public = FakePublicTier()
    c = make_client(tmp_path, public=public)

    with pytest.raises(ValueError, match="isn't in your storage"):
        await c.publish("bafyNotStored")
    assert public.uploads == []


async def test_publish_raises_when_the_cid_changes(tmp_path, monkeypatch):
    """A public CID that differs from ours is a bug, not a quiet success."""
    monkeypatch.setenv("STARGAZER_OWNER", "u1")
    c = make_client(tmp_path, public=FakePublicTier(cid="bafyDifferent"))
    monkeypatch.setattr(storage_mod, "get_client", lambda: c)
    aln = await Alignment.store(
        _write(tmp_path / "w" / "s1.bam", b"BAM\x09"), sample_id="S1"
    )

    with pytest.raises(ValueError, match="bafyDifferent"):
        await c.publish(aln.cid)


def test_local_path_becomes_a_file(tmp_path):
    """Assigning a Path to `path` stores a File pointing at it, named after it."""
    ref = Reference(path=tmp_path / "ref.fa")

    assert isinstance(ref.path, File)
    assert (ref.path.path, ref.path.name) == (str(tmp_path / "ref.fa"), "ref.fa")


async def test_asset_with_file_round_trips_through_flyte():
    """A typed asset holding a File survives Flyte's type engine."""
    aln = Alignment(
        cid="bafyA",
        path=File(
            path="s3://bucket/users/u/assets/bafyA/s1.bam", name="s1.bam", hash="bafyA"
        ),
        sample_id="S1",
        duplicates_marked=True,
    )
    lt = TypeEngine.to_literal_type(Alignment)
    back = await TypeEngine.to_python_value(
        await TypeEngine.to_literal(aln, Alignment, lt), Alignment
    )

    assert back.cid == "bafyA"
    assert (back.path.path, back.path.hash) == (
        "s3://bucket/users/u/assets/bafyA/s1.bam",
        "bafyA",
    )
    assert (back.sample_id, back.duplicates_marked) == ("S1", True)


async def test_upload_skips_bytes_a_row_already_points_at(client, tmp_path):
    """Bytes already stored elsewhere under a row aren't stored again at the CID path."""
    data = b"READS\x02"
    elsewhere = _write(
        tmp_path / "store" / "users" / "local" / "uploads" / "u1" / "r1.fq", data
    )
    cid = compute_cid(elsewhere)
    await client.index.upsert(
        {
            "cid": cid,
            "uri": str(elsewhere),
            "name": "r1.fq",
            "keyvalues": {"asset": "r1"},
        }
    )

    await R1.store(_write(tmp_path / "work" / "r1.fq", data), sample_id="S1")

    assert not (tmp_path / "store" / "users" / "local" / "assets" / cid).exists()
    assert (await client.index.get(cid))["uri"] == str(elsewhere)


async def test_bytes_stored_again_under_another_name_take_that_name(client, tmp_path):
    """Two cohorts' VCFs with identical indexes: the second is fetched with its own `.tbi`."""
    for cohort in ("c1", "c2"):
        work = tmp_path / "work" / cohort
        vcf = await Variants.store(
            _write(work / f"{cohort}.vcf.gz", cohort.encode()),
            sample_id=cohort,
            companions={
                VariantsIndex: _write(work / f"{cohort}.vcf.gz.tbi", b"SAME INDEX")
            },
        )

    local = await vcf.fetch()

    assert _listing(local.parent) == {
        "c2.vcf.gz": b"c2",
        "c2.vcf.gz.tbi": b"SAME INDEX",
    }


def test_temp_dir_is_fresh_per_call_under_the_local_dir(client):
    """Each call makes a new directory under the client's `temp/`."""
    first, second = storage_mod.temp_dir(), storage_mod.temp_dir()

    assert first != second
    assert first.is_dir() and second.is_dir()
    assert first.parent == second.parent == client.local_dir / "temp"


class _Ctx:
    """Stands in for Flyte's task context."""

    def __init__(self, in_cluster):
        """A fake context; `in_cluster` is what `is_in_cluster` returns."""
        self.in_cluster = in_cluster

    def is_in_cluster(self):
        """Whether the task runs in a cluster."""
        return self.in_cluster


class TestClusterStorage:
    """A cluster pod must be told where the store and index are."""

    @pytest.fixture(autouse=True)
    def uncached_client(self):
        """`get_client()` keeps its first client: start and leave each test without one."""
        get_client.cache_clear()
        yield
        get_client.cache_clear()

    def test_cluster_task_with_local_defaults_is_refused(self, monkeypatch, tmp_path):
        """Its own disk goes with the pod: naming both variables beats losing the asset."""
        monkeypatch.setattr(flyte, "ctx", lambda: _Ctx(in_cluster=True))
        monkeypatch.setenv("STARGAZER_LOCAL", str(tmp_path / "local"))
        for key, default in config._LOCAL_STORAGE.items():
            monkeypatch.setenv(key, default)
        with pytest.raises(RuntimeError) as err:
            get_client()
        assert "STARGAZER_STORE_ROOT and STARGAZER_INDEX_URL not set" in str(err.value)
        assert "env_vars=STARGAZER_ENV_VARS" in str(err.value)

    def test_cluster_task_with_a_store_and_index_gets_its_client(
        self, monkeypatch, tmp_path
    ):
        """Set explicitly, they're used."""
        monkeypatch.setattr(flyte, "ctx", lambda: _Ctx(in_cluster=True))
        monkeypatch.setenv("STARGAZER_LOCAL", str(tmp_path / "local"))
        monkeypatch.setenv("STARGAZER_STORE_ROOT", str(tmp_path / "store"))
        monkeypatch.setenv("STARGAZER_INDEX_URL", str(tmp_path / "index.db"))
        assert get_client().store_root == str(tmp_path / "store")

    def test_local_run_keeps_the_local_defaults(self, monkeypatch, tmp_path):
        """A local task's disk is the user's own."""
        monkeypatch.setattr(flyte, "ctx", lambda: _Ctx(in_cluster=False))
        monkeypatch.setenv("STARGAZER_LOCAL", str(tmp_path / "local"))
        monkeypatch.setenv(
            "STARGAZER_STORE_ROOT", config._LOCAL_STORAGE["STARGAZER_STORE_ROOT"]
        )
        monkeypatch.setenv("STARGAZER_INDEX_URL", str(tmp_path / "index.db"))
        assert get_client().store_root == config._LOCAL_STORAGE["STARGAZER_STORE_ROOT"]


async def test_uploaded_source_can_change_without_changing_the_cache(client, tmp_path):
    source = _write(tmp_path / "input.bam", b"original")
    asset = await Alignment.store(source, sample_id="S1")
    source.write_bytes(b"modified")
    assert (await asset.fetch()).read_bytes() == b"original"
    assert compute_cid(await asset.fetch()) == asset.cid


@pytest.mark.parametrize(
    ("cid", "name"),
    [("safe", "../../escaped"), ("../escape", "file"), ("safe", "//absolute")],
)
async def test_download_refuses_paths_outside_the_cache(client, tmp_path, cid, name):
    source = _write(tmp_path / "source", b"bytes")
    with pytest.raises(ValueError, match="path component"):
        await client.download(
            Alignment(cid=cid, path=File(path=str(source), name=name))
        )


async def test_concurrent_downloads_of_one_file_both_succeed(client, tmp_path):
    import asyncio

    entered = 0
    ready = asyncio.Event()

    async def serve(request):
        nonlocal entered
        entered += 1
        if entered == 2:
            ready.set()
        await asyncio.wait_for(ready.wait(), 5)
        return web.Response(body=b"shared bytes")

    app = web.Application()
    app.router.add_get("/data", serve)
    source = _write(tmp_path / "expected", b"shared bytes")
    async with TestServer(app) as server:
        asset = Alignment(
            cid=compute_cid(source),
            path=File(path=str(server.make_url("/data")), name="data.bam"),
        )
        results = await asyncio.gather(client.download(asset), client.download(asset))
    assert [p.read_bytes() for p in results] == [b"shared bytes", b"shared bytes"]


@pytest.fixture
def published(tmp_path, monkeypatch):
    """A client with a public tier, and `s1.bam` both stored and published."""
    public = FakePublicTier(tmp_path / "gateway")
    c = make_client(tmp_path, public=public, gateway=str(public.gateway))
    monkeypatch.setattr(storage_mod, "get_client", lambda: c)
    public.add("s1.bam", b"BAM published", asset="alignment")
    return c


@pytest.mark.parametrize("bare", [False, True], ids=["with-path", "cid-only"])
@pytest.mark.parametrize("what", ["file-and-row", "file-only"])
async def test_a_deleted_copy_of_a_published_file_comes_from_the_public_tier(
    published, tmp_path, monkeypatch, what, bare
):
    """The download falls back to the gateway, under the original name."""
    aln = await Alignment.store(
        _write(tmp_path / "w" / "s1.bam", b"BAM published"), sample_id="S1"
    )
    stored = Path(aln.path.path)
    if what == "file-and-row":
        await published.delete(aln)
    else:
        stored.unlink()
    pod = make_client(tmp_path, cache="pod", gateway=published.gateway)
    # A bare CID takes its name from the row, so with no row it has only the CID.
    asset = Alignment(cid=aln.cid) if bare else aln
    name = aln.cid if bare and what == "file-and-row" else "s1.bam"

    local = await pod.download(asset)

    assert local == tmp_path / "pod" / aln.cid / name
    assert local.read_bytes() == b"BAM published"
    assert asset.path.path == f"{tmp_path}/gateway/ipfs/{aln.cid}"


async def test_a_stale_path_uses_the_row(client, tmp_path):
    """A path with nothing at it is replaced by where the index has the file."""
    aln = await Alignment.store(
        _write(tmp_path / "w" / "s1.bam", b"BAM moved"), sample_id="S1"
    )
    stored = aln.path.path
    stale = Alignment(
        cid=aln.cid, path=File(path=str(tmp_path / "gone" / "x"), name="s1.bam")
    )

    local = await make_client(tmp_path, cache="pod").download(stale)

    assert local == tmp_path / "pod" / aln.cid / "s1.bam"
    assert local.read_bytes() == b"BAM moved"
    assert stale.path.path == stored


@pytest.mark.parametrize("bare", [False, True], ids=["with-path", "cid-only"])
async def test_a_file_gone_everywhere_says_how_to_get_it_back(client, tmp_path, bare):
    """Neither stored nor public: one error naming the file, over the gateway's."""

    async def refuse(request):
        return web.Response(status=403)

    app = web.Application()
    app.router.add_get("/ipfs/{cid}", refuse)
    aln = await Alignment.store(
        _write(tmp_path / "w" / "s1.bam", b"BAM lost"), sample_id="S1"
    )
    await client.delete(aln)
    asset = Alignment(cid=aln.cid) if bare else aln
    name = aln.cid if bare else "s1.bam"

    async with TestServer(app) as server:
        pod = make_client(tmp_path, cache="pod", gateway=str(server.make_url("")))
        with pytest.raises(FileNotFoundError) as err:
            await pod.download(asset)

    assert str(err.value) == (
        f"{name} ({aln.cid}) is neither in your storage nor public (the gateway "
        "answered 403). Run the workflow with overwrite_cache=True to make it again."
    )
    assert err.value.__cause__.status == 403


async def test_a_cached_copy_is_returned_without_looking_for_the_file(
    client, tmp_path, monkeypatch
):
    """The local cache answers first, so a cached file costs no store lookup."""
    aln = await Alignment.store(
        _write(tmp_path / "w" / "s1.bam", b"BAM cached"), sample_id="S1"
    )
    Path(aln.path.path).unlink()

    async def lookup(path, **kwargs):
        raise AssertionError(f"looked up {path}")

    monkeypatch.setattr(flyte.storage, "exists", lookup)

    assert (await client.download(aln)).read_bytes() == b"BAM cached"


async def test_a_bare_cid_keeps_the_name_of_a_row_that_points_at_the_gateway(
    published, tmp_path
):
    """A fetched bundle's row: its file is public, and keeps its name."""
    cid = published.public.records[0]["cid"]
    await published.index.upsert(
        {
            "cid": cid,
            "uri": published.gateway_uri(cid),
            "name": "s1.bam",
            "keyvalues": {"asset": "alignment"},
        }
    )

    local = await published.download(Alignment(cid=cid))

    assert local == tmp_path / "local" / cid / "s1.bam"
    assert local.read_bytes() == b"BAM published"
