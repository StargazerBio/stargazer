"""Pytest configuration for Flyte v2 tests.

Every top-level directory under tests/ belongs to exactly one tier, and its
tests carry that tier's marker (`TIERS`). A bare run selects the unit tier
(`addopts` in pyproject.toml); `-m tasks`, `-m devbox`, `-m pinata`,
`-m postgres` or `-m dsql` selects another. The write-tests skill's Test
Tiers has where each one runs.

PINATA_JWT is stripped before any stargazer imports, so storage runs without
the public tier; the pinata tier's conftest sets it back for its own tests.

Every test runs against its own empty store, index and cache under tmp_path
(`isolated_storage`, autouse), so nothing reads or writes ~/.stargazer, and
against its own Flyte local-mode cache (`isolated_flyte_cache`, autouse), so
nothing reads or writes the one in ~/.flyte.
"""

import importlib.util
import inspect
import os
import sys
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

# Strip PINATA_JWT before importing stargazer so no client gets a public tier.
os.environ.pop("PINATA_JWT", None)

import pytest
from flyte._persistence._db import LocalDB

import stargazer.assets as _assets_mod
import stargazer.utils.storage as _storage_mod
from stargazer.assets.asset import Asset
from stargazer.config import init_flyte
from stargazer.utils.cid import compute_cid
from stargazer.utils.index import SqliteIndex
from stargazer.utils.storage import StorageClient

# Lets tier directories import shared test modules (`from utils.test_index import ...`).
sys.path.insert(0, str(Path(__file__).parent))

FIXTURES_DIR = Path(__file__).parent / "fixtures"
GENERAL_FIXTURES_DIR = FIXTURES_DIR / "general"
GATK_FIXTURES_DIR = FIXTURES_DIR / "gatk"
SCRNA_FIXTURES_DIR = FIXTURES_DIR / "scrna"
SECRETS_DIR = Path(__file__).parent / ".secrets"
TESTS_DIR = Path(__file__).parent

# Every asset type the SDK exports, ordered by its key.
SDK_TYPES = sorted(
    (
        obj
        for name in _assets_mod.__all__
        if isinstance(obj := getattr(_assets_mod, name), type)
        and issubclass(obj, Asset)
        and obj._asset_key
    ),
    key=lambda cls: cls._asset_key,
)

# The tier each top-level directory under tests/ belongs to. Its name is the
# marker that selects it.
TIERS = {
    "assets": "unit",
    "notebooks": "unit",
    "unit": "unit",
    "utils": "unit",
    "tasks": "tasks",
    "devbox": "devbox",
    "pinata": "pinata",
    "postgres": "postgres",
    "dsql": "dsql",
}


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(items):
    """Mark every test with its directory's tier, before `-m` selects by it."""
    for item in items:
        top = item.path.relative_to(TESTS_DIR).parts[0]
        if top not in TIERS:
            raise pytest.UsageError(
                f"tests/{top} isn't in a tier: add it to TIERS in tests/conftest.py"
            )
        item.add_marker(TIERS[top])


def make_client(
    root: Path,
    cache: str = "local",
    public=None,
    gateway: str | None = None,
    publisher=None,
    share: StorageClient | None = None,
) -> StorageClient:
    """A storage client whose store, index and cache (`cache`) live under `root`.

    `share` makes it use another client's store and index instead, as a second
    pod of the same project does.
    """
    return StorageClient(
        local_dir=root / cache,
        store_root=share.store_root if share else str(root / "store"),
        index=share.index if share else SqliteIndex(root / "index.db"),
        public=public,
        gateway=gateway,
        publisher=publisher,
    )


class FakePublicTier:
    """Stands in for Pinata's public network, logging every query and upload.

    Records live in memory. `add` also serves a record's bytes from a local
    `gateway` directory at `<gateway>/ipfs/<cid>`, so a client built with
    that gateway downloads them. `upload` assigns `cid`, or the CID Pinata
    would.
    """

    def __init__(self, gateway: Path | None = None, cid: str = ""):
        """An empty tier; `cid` forces the CID every upload gets."""
        self.gateway = gateway
        self.cid = cid
        self.records: list[dict] = []
        self.queries: list[dict] = []
        self.uploads: list[dict] = []

    def add(self, name: str, data: bytes, **keyvalues: str) -> None:
        """Publish `data` as `name`, served at <gateway>/ipfs/<cid>."""
        staged = self.gateway / "staging" / name
        staged.parent.mkdir(parents=True, exist_ok=True)
        staged.write_bytes(data)
        cid = compute_cid(staged)
        (self.gateway / "ipfs").mkdir(exist_ok=True)
        staged.rename(self.gateway / "ipfs" / cid)
        self.records.append({"cid": cid, "name": name, "keyvalues": keyvalues})

    async def query(self, keyvalues: dict) -> list[dict]:
        """The records matching every keyvalue."""
        self.queries.append(dict(keyvalues))
        return [
            r
            for r in self.records
            if all(r["keyvalues"].get(k) == v for k, v in keyvalues.items())
        ]

    async def get(self, cid: str) -> dict | None:
        """The record for `cid`, or None."""
        return next((r for r in self.records if r["cid"] == cid), None)

    async def upload(self, component, path: Path) -> None:
        """Log the upload and set `component.cid`."""
        path = Path(path)
        self.uploads.append(
            {
                "bytes": path.read_bytes(),
                "name": path.name,
                "keyvalues": component.to_keyvalues(),
            }
        )
        component.cid = self.cid or compute_cid(path)


def fake_run(outputs, *, fail: Exception | None = None) -> SimpleNamespace:
    """A Flyte run handle, as `.aio` calls see it.

    Like a real one, it refuses outputs until `wait` has finished, and decodes
    them only into the types the caller asks for (`typed_outputs`). `outputs`
    is called with those types and returns (or awaits to) the decoded dict. A
    run given `fail` raises it from `raise_for_status` and has no outputs to read.
    """
    waited: list[bool] = []

    async def wait():
        """Mark the run finished."""
        waited.append(True)

    async def raise_for_status():
        """Raise the run's failure, if it has one."""
        assert waited, "status read before the run finished"
        if fail is not None:
            raise fail

    async def typed_outputs(types):
        """Decode the outputs into the types asked for."""
        if not waited:
            raise RuntimeError("Action is not in a terminal state")
        assert fail is None, "a failed run has no outputs to read"
        decoded = outputs(types)
        return await decoded if inspect.isawaitable(decoded) else decoded

    return SimpleNamespace(
        waited=waited,
        wait=SimpleNamespace(aio=wait),
        raise_for_status=SimpleNamespace(aio=raise_for_status),
        typed_outputs=SimpleNamespace(aio=typed_outputs),
    )


@pytest.fixture
def write(tmp_path) -> Callable[[str], Path]:
    """Write a small file with unique contents and return its path."""

    def _write(name: str) -> Path:
        path = tmp_path / "files" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"contents of {name}\n")
        return path

    return _write


@pytest.fixture(scope="session", autouse=True)
def init_flyte_context():
    """Initialize Flyte context for all tests."""
    init_flyte()
    yield


@pytest.fixture(autouse=True)
def isolated_storage(tmp_path, monkeypatch):
    """Point the default storage client at an empty per-test store, index and cache."""
    monkeypatch.delenv("STARGAZER_OWNER", raising=False)
    client = make_client(tmp_path / "storage")
    monkeypatch.setattr(_storage_mod, "get_client", lambda: client)
    return client


@pytest.fixture(autouse=True)
def isolated_flyte_cache(tmp_path, monkeypatch):
    """Keep local mode's task cache and run records in an empty database under tmp_path.

    Flyte opens one connection to a database in `~/.flyte` and reuses it for
    the process, so the connection is dropped before and after each test.
    """
    monkeypatch.setattr(
        LocalDB, "_get_cache_dir", staticmethod(lambda: tmp_path / "flyte-cache")
    )
    LocalDB.close_sync()
    yield
    LocalDB.close_sync()


def load_proxy():
    """Load the notebook proxy (`runtime/proxy.py`), which isn't in the package.

    Loaded as `sg_proxy`, the name it has in the image.
    """
    spec = importlib.util.spec_from_file_location(
        "sg_proxy", TESTS_DIR.parent / "runtime" / "proxy.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules["sg_proxy"] = module
    spec.loader.exec_module(module)
    return module
