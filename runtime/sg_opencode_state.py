"""OpenCode's private home files and their authenticated notebook checkpoints."""

import json
import os
import sqlite3
import time
from contextlib import closing, contextmanager
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


@contextmanager
def _replacement(path: Path):
    """Publish a private file atomically, only after the writer succeeds."""
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        try:
            yield tmp
            tmp.close()
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


class OpenCodeState:
    """One editor's live SQLite database and mutable provider sign-ins."""

    def __init__(
        self, folder: Path, data: Path, manifest: str, key: str, provider: dict
    ):
        """Bind encrypted checkpoints to the manifest and the kind of file."""
        self.folder = folder
        self.data = data
        self.key = bytes.fromhex(key)
        self.manifest = manifest
        self.provider = provider
        self.last_auth = {}
        self.db_stamp = None

    def _copy(self, source, dest, kind: str, *, restore: bool):
        """Stream an AES-GCM checkpoint. Only publish a verified plaintext."""
        if restore:
            nonce = source.read(12)
            tag = source.read(16)
            cipher = Cipher(algorithms.AES(self.key), modes.GCM(nonce, tag)).decryptor()
        else:
            nonce = os.urandom(12)
            dest.write(nonce + bytes(16))
            cipher = Cipher(algorithms.AES(self.key), modes.GCM(nonce)).encryptor()
        cipher.authenticate_additional_data(json.dumps([self.manifest, kind]).encode())
        while chunk := source.read(1024 * 1024):
            dest.write(cipher.update(chunk))
        dest.write(cipher.finalize())
        if not restore:
            dest.seek(12)
            dest.write(cipher.tag)

    def _checkpoint(self, kind: str) -> Path:
        """The encrypted volume file for one OpenCode home file."""
        return self.folder / (".opencode-" + kind + ".enc")

    def _db_stamp(self) -> list:
        """Changes to either SQLite file can represent newly committed history."""
        result = []
        for name in ("opencode.db", "opencode.db-wal"):
            try:
                stat = (self.data / name).stat()
            except FileNotFoundError:
                continue
            result.append((name, stat.st_ino, stat.st_mtime_ns, stat.st_size))
        return result

    def restore(self) -> None:
        """Materialize this notebook's last committed state before opening the editor."""
        self.data.mkdir(parents=True, exist_ok=True)
        for kind in ("auth.json", "opencode.db"):
            saved = self._checkpoint(kind)
            if saved.exists():
                with saved.open("rb") as source, _replacement(self.data / kind) as dest:
                    self._copy(source, dest, kind, restore=True)
        auth_path = self.data / "auth.json"
        self.last_auth = (
            json.loads(auth_path.read_bytes()) if auth_path.exists() else {}
        )
        if self.provider:
            with _replacement(auth_path) as dest:
                dest.write(json.dumps(self.provider | self.last_auth).encode())
        self.db_stamp = self._db_stamp()

    def save(self) -> None:
        """Checkpoint changed files, including transactions still in the SQLite WAL."""
        auth_path = self.data / "auth.json"
        auth = json.loads(auth_path.read_bytes()) if auth_path.exists() else {}
        local = {k: v for k, v in auth.items() if self.provider.get(k) != v}
        if local != self.last_auth:
            with _replacement(self._checkpoint("auth.json")) as dest:
                self._copy(
                    BytesIO(json.dumps(local).encode()),
                    dest,
                    "auth.json",
                    restore=False,
                )
            self.last_auth = local
        stamp = self._db_stamp()
        db = self.data / "opencode.db"
        if stamp != self.db_stamp and db.exists():
            with NamedTemporaryFile(dir=self.data) as copy:
                with (
                    closing(
                        sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)
                    ) as live,
                    closing(sqlite3.connect(copy.name)) as snapshot,
                ):
                    deadline = time.monotonic() + 10

                    def check_deadline(status, remaining, total):
                        """Give a locked database another chance at the next save."""
                        if time.monotonic() >= deadline:
                            raise TimeoutError(
                                "OpenCode session backup exceeded its save budget"
                            )

                    live.backup(snapshot, pages=256, progress=check_deadline)
                with _replacement(self._checkpoint("opencode.db")) as dest:
                    self._copy(copy, dest, "opencode.db", restore=False)
            self.db_stamp = stamp
