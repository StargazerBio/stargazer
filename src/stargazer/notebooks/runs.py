"""
### Durable identities for notebook workflow submissions.

The identity is computed before contacting the run service. Named-run uniqueness
makes a retry safe even if the notebook dies after acceptance but before it
receives the response. The journal lives in the owner's asset store, outside
notebook volume checkpoints, so run-mode and edit-mode clients both recover it.

spec: [docs/architecture/notebook.md](../architecture/notebook.md)
"""

import asyncio
import dataclasses
import hashlib
import inspect
import json
import os
from importlib.metadata import version
from pathlib import Path

import flyte
import flyte.storage
from connectrpc.code import Code
from connectrpc.errors import ConnectError
from flyte._initialize import get_init_config
from flyte.errors import RuntimeUserError
from flyte.io import File
from flyte.remote import Run
from flyte.types import TypeEngine


async def submit(
    task,
    inputs: dict,
    root: Path | None,
    execution_key: str,
    *,
    resume_latest: bool = False,
):
    """Find or submit one named execution; never replace a failed run implicitly.

    Changing the execution key starts another run with the same code and inputs.
    Authentication, storage, and transport failures propagate: only NOT_FOUND
    authorizes submission, and only an explicit duplicate response is recovered.
    """
    cfg = get_init_config()
    notebook = os.environ.get("SG_NOTEBOOK_MANIFEST") or os.environ.get(
        "SG_NOTEBOOK_PATH", str(Path.cwd())
    )
    scope = {
        "notebook": notebook,
        "org": cfg.org,
        "project": cfg.project,
        "domain": cfg.domain,
        "task": task.name,
    }
    owner = os.environ.get("STARGAZER_OWNER", "local")
    journal_root = "/".join(
        [
            os.environ["STARGAZER_STORE_ROOT"].rstrip("/"),
            "users",
            owner,
            "notebook-runs",
        ]
    )
    scope_hash = hashlib.sha256(json.dumps(scope, sort_keys=True).encode()).hexdigest()
    latest = journal_root + "/latest/" + scope_hash + ".json"
    previous_name = None
    output_schema = {
        name: TypeEngine.to_literal_type(hint)
        .SerializeToString(deterministic=True)
        .hex()
        for name, hint in task.native_interface.outputs.items()
    }
    if resume_latest and await flyte.storage.exists(latest):
        record = json.loads(
            b"".join([part async for part in flyte.storage.get_stream(latest)])
        )
        if record["outputs"] != output_schema:
            raise ValueError(
                "The latest workflow has different output types. Choose On the cluster to run the current workflow."
            )
        previous_name = record["run_name"]
        try:
            return await Run.get.aio(previous_name)
        except ConnectError as error:
            if error.code != Code.NOT_FOUND:
                raise
    bound = inspect.signature(task.func).bind(**inputs)
    bound.apply_defaults()
    identity = {
        **scope,
        "execution_key": execution_key,
        "sdk": version("stargazer-bio"),
        "image": os.environ.get("STARGAZER_NOTEBOOK_IMAGE", ""),
    }
    run_name = await asyncio.to_thread(
        _run_name, identity, dict(bound.arguments), root or cfg.root_dir
    )
    if previous_name is not None and previous_name != run_name:
        raise ValueError(
            "The previous submission was not accepted and the current settings differ. Choose On the cluster to start the current workflow."
        )
    record = json.dumps(
        {**identity, "run_name": run_name, "outputs": output_schema}, sort_keys=True
    ).encode()
    # Both records precede submission. A lost response can be recovered by
    # name even when widgets or source revert to their last checkpoint.
    await _write_record(journal_root + "/" + run_name + ".json", record)
    await _write_record(latest, record)
    try:
        return await Run.get.aio(run_name)
    except ConnectError as error:
        if error.code != Code.NOT_FOUND:
            raise
    try:
        return await flyte.with_runcontext(mode="remote", name=run_name).run.aio(
            task, **inputs
        )
    except RuntimeUserError as error:
        if error.code != "RunAlreadyExistsError":
            raise
        return await Run.get.aio(run_name)


def _input_identity(value):
    """Canonicalize inputs without uploading local files to fresh, random URIs.

    A content-addressed asset keeps its declared metadata and immutable CID;
    its transport path may move when another notebook fetches the same bytes.
    Unstored files are identified by their bytes before the SDK uploads them.
    """
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        fields = {
            field.name: getattr(value, field.name)
            for field in dataclasses.fields(value)
        }
        if fields.get("cid"):
            fields["path"] = (
                {
                    "cid": fields["cid"],
                    "name": value.path.name,
                    "format": value.path.format,
                }
                if value.path is not None
                else None
            )
        return {"type": type(value).__qualname__, "fields": _input_identity(fields)}
    if isinstance(value, File):
        path = value.path
        if "://" in path:
            return {
                "file": value.hash or path,
                "format": value.format,
                "name": value.name,
            }
        return {
            "file": _file_hash(Path(path)),
            "format": value.format,
            "name": value.name,
        }
    if isinstance(value, Path):
        return {
            "path": str(value),
            "sha256": _file_hash(value) if value.is_file() else None,
        }
    if isinstance(value, dict):
        if any(not isinstance(key, str) for key in value):
            raise TypeError("Notebook execution inputs require string dictionary keys.")
        return {key: _input_identity(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_input_identity(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise TypeError(
        f"Cannot identify notebook input {type(value).__qualname__}; use scalars, files or typed assets."
    )


def _file_hash(path: Path) -> str:
    """Hash input bytes while closing the file before submission."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _run_name(identity: dict, inputs: dict, root: Path | None) -> str:
    """Hash effective inputs and bundle sources off the notebook event loop."""
    digest = hashlib.sha256(json.dumps(identity, sort_keys=True).encode())
    digest.update(
        json.dumps(_input_identity(inputs), sort_keys=True, allow_nan=False).encode()
    )
    if root is not None:
        for source in sorted(root.rglob("*.py")):
            relative = source.relative_to(root)
            if any(
                part.startswith(".") or part == "__pycache__" for part in relative.parts
            ):
                continue
            digest.update(str(relative).encode())
            digest.update(source.read_bytes())
    return "nb-" + digest.hexdigest()[:27]


async def _write_record(path: str, record: bytes) -> None:
    """Write durable submission metadata before a named run may be accepted."""
    if "://" in path:
        await flyte.storage.put_stream(record, to_path=path)
    else:
        await asyncio.to_thread(_write_local, Path(path), record)


def _write_local(path: Path, record: bytes) -> None:
    """Replace a local journal atomically, including concurrent writers."""
    import tempfile

    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(record)
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
