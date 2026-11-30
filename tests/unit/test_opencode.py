"""Notebook OpenCode sign-in and session recovery after the pod stops."""

import asyncio
import json
import sqlite3
from contextlib import closing

from conftest import load_proxy

proxy = load_proxy()


def test_restore_opencode_in_a_fresh_pod(tmp_path):
    """Recover committed WAL rows and refreshed OAuth without publishing the tokens."""
    folder = tmp_path / "volume"
    folder.mkdir()
    data = tmp_path / "pod1"
    seed = {"other": {"type": "api", "key": "dashboard-key"}}
    state = proxy.OpenCodeState(folder, data, "manifest", "11" * 32, seed)
    state.restore()
    auth = data / "auth.json"
    assert json.loads(auth.read_text()) == seed
    oauth = {
        "type": "oauth",
        "refresh": "rotated-token",
        "access": "access",
        "expires": 234,
    }
    auth.write_text(json.dumps({**seed, "openai": oauth}))
    with closing(sqlite3.connect(data / "opencode.db")) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("CREATE TABLE session(title)")
        db.execute("INSERT INTO session VALUES ('resume my notebook')")
        db.commit()
        state.save()
    for path in folder.iterdir():
        assert b"rotated-token" not in path.read_bytes()
        assert b"dashboard-key" not in path.read_bytes()
    pod2 = tmp_path / "pod2"
    proxy.OpenCodeState(folder, pod2, "manifest", "11" * 32, {}).restore()
    assert json.loads((pod2 / "auth.json").read_text()) == {"openai": oauth}
    with closing(sqlite3.connect(pod2 / "opencode.db")) as db:
        assert db.execute("SELECT title FROM session").fetchone() == (
            "resume my notebook",
        )


def test_foreign_checkpoint_preserved_without_blocking_editor(tmp_path, monkeypatch):
    """A checkpoint bound to another manifest cannot restore or overwrite credentials."""
    folder = tmp_path / "volume"
    folder.mkdir()
    data = tmp_path / "old"
    key = "22" * 32
    state = proxy.OpenCodeState(folder, data, "first", key, {})
    state.restore()
    (data / "auth.json").write_text('{"openai": {"refresh": "private"}}')
    state.save()
    next_data = tmp_path / "new"
    marker = tmp_path / "ready"
    monkeypatch.setenv("SG_OPENCODE_READY", str(marker))
    monkeypatch.setenv("OPENCODE_DB", str(next_data / "opencode.db"))
    monkeypatch.setenv("SG_OPENCODE_STATE_KEY", key)
    monkeypatch.setenv("SG_NOTEBOOK_MANIFEST", "different")
    notebook = proxy._NotebookVolume(None, "different", folder, True)
    saved = (folder / ".opencode-auth.json.enc").read_bytes()
    asyncio.run(proxy._restore_opencode(notebook))
    assert marker.is_file()
    assert notebook.opencode is None
    assert not (next_data / "auth.json").exists()
    assert (folder / ".opencode-auth.json.enc").read_bytes() == saved
