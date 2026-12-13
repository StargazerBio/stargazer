"""
### How Flyte carries and caches assets.

Flyte hashes a task's inputs to find an earlier result, and by default hashes
a dataclass as all its bytes, so an edited note, a different `path` or the
owner stamp on an otherwise identical file would each miss. This transformer
is registered for `Asset`, so every asset type reaches it through the type
engine's lookup along the class hierarchy, and it sets the literal's `hash` to
what an asset is:

- With a `cid`: the asset key, the CID and the declared fields, as
  `to_keyvalues()` writes them. A task copies `sample_id` and the like onto its
  outputs, so a corrected one has to run it again; `path`, the extra keys in
  `keyvalues` and `_owner` say where the bytes are or who owns them, not what
  they are, and stay out. A bare `Asset` has no declared fields; its
  `keyvalues` count, bar the underscore-prefixed ones.
- With no `cid`: a local file that was never stored, which can change under
  the same path. The literal gets no hash, and the file's content CID is
  written into the `File`'s own `hash`, so the file's bytes are in the key.

Encoding and decoding are the dataclass transformer's.

spec: [docs/architecture/tasks.md](../architecture/tasks.md)
"""

import asyncio
import dataclasses
import hashlib
import json
from pathlib import Path
from typing import Any

from flyte.io import File
from flyte.types import TypeEngine
from flyte.types._type_engine import DataclassTransformer
from flyteidl2.core.literals_pb2 import Literal
from flyteidl2.core.types_pb2 import LiteralType

from stargazer.assets.asset import Asset
from stargazer.utils.cid import compute_cid


def content_hash(asset: Asset) -> str:
    """What identifies a stored asset's content, for the cache key."""
    keyvalues = asset.to_keyvalues()
    if asset._asset_key:
        keep = {"asset", *asset.declared_fields()}
        identity = {k: v for k, v in keyvalues.items() if k in keep}
    else:
        identity = {k: v for k, v in keyvalues.items() if not k.startswith("_")}
    payload = json.dumps([asset.cid, identity], sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()


class AssetTransformer(DataclassTransformer):
    """The dataclass transformer, with a literal hash on content (see the module docstring)."""

    def __init__(self) -> None:
        """Take over the dataclass transformer's name, so literal types still carry its tag."""
        super().__init__()
        self._t = Asset

    def guess_python_type(self, literal_type: LiteralType) -> type:
        """Never claims a literal type: the dataclass transformer rebuilds it."""
        raise ValueError("Asset literals are rebuilt by the dataclass transformer")

    async def to_literal(
        self, python_val: Any, python_type: type, expected: LiteralType
    ) -> Literal:
        """Encode the asset, hashing its content (a stored one) or its file (a local one)."""
        if not isinstance(python_val, Asset):
            return await super().to_literal(python_val, python_type, expected)
        if python_val.cid:
            literal = await super().to_literal(python_val, python_type, expected)
            literal.hash = content_hash(python_val)
            return literal
        path = python_val.path
        if path is not None and path.hash is None and Path(path.path).is_file():
            cid = await asyncio.to_thread(compute_cid, Path(path.path))
            hashed = File(path=path.path, name=path.name, hash=cid)
            python_val = dataclasses.replace(python_val, path=hashed)
        return await super().to_literal(python_val, python_type, expected)


TypeEngine.register(AssetTransformer())
