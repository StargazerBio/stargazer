# Types and Asset System

Every file in Stargazer carries structured keyvalue metadata describing its role, and links by CID to the files it relates to. Those assets and links are the **asset graph** ([Home](../index.md#the-asset-graph) introduces it). The metadata gives tools one contract, lets new asset types be added without breaking old code, and lets files be found by metadata instead of path conventions.

```mermaid
flowchart TD
    SC("Asset Subclasses\nschema — real typed dataclass fields")
    KV("dict[str, str]\ntransport — flat storage keyvalues")
    ST[("StorageClient\npersistence — object store + index")]

    SC <-->|"to_keyvalues() / from_keyvalues()"| KV
    KV <-->|"upload() / query()"| ST
```

`Asset` is both the typed schema and the storage identity. Typed fields are ordinary dataclass attributes; the flat `dict[str, str]` exists only at the storage boundary.

## Asset: The Base Class

`Asset` (`assets/asset.py`) is the dataclass every file is an instance of.

| Field | Type | Purpose |
|-------|------|---------|
| `cid` | `str` | IPFS CID of the file, computed locally from its bytes |
| `path` | `flyte.io.File \| None` | Where the stored file lives (set by `store()`); assigning a local `Path` wraps it in a File |
| `keyvalues` | `dict[str, str]` | On a typed subclass, the **extra keys** its class doesn't declare; on a bare `Asset`, all of its metadata |

Subclasses declare `_asset_key`, a unique string naming the kind, plus typed dataclass fields with defaults (`Alignment` declares `sample_id`, `duplicates_marked`, `bqsr_applied`). See [Writing a Task](../guides/writing-a-task.md) for a worked declaration. Subclasses auto-register by `_asset_key`; registration happens when the module imports, so a class defined in user code is returned by `assemble()` in any process that imports it. Assigning a field a typed subclass doesn't declare raises `AttributeError`, catching metadata typos at write time.

**Extra keys.** A typed asset can carry keyvalues its class doesn't declare, as strings in `keyvalues`: an `Alignment` tagged `lane=3` stays an `Alignment`, and `assemble(lane="3")` finds it. Extras ride along between tasks, into the index and back through `assemble()`. A key is either a declared field or an extra, never both.

A task writes an extra through `store`'s `keyvalues` argument, on a typed class or on a bare `Asset` (which also names its kind with an `asset` key). Passing an undeclared name as a keyword raises, so a typo never becomes a key. See [Writing a Task](../guides/writing-a-task.md) for an example. Neither needs the storage client.

**Serialization.** Values must match their declared types without coercion, including elements of typed lists. `str` fields pass through unchanged; everything else round-trips through JSON (`True` → `"true"`, `12` → `"12"`, a list → a JSON array).

**The catchall.** A bare `Asset` (no `_asset_key`) carries a free-form `keyvalues` dict, for kinds of file no class describes yet. When a matching subclass is later defined, those records type-promote on the next query.

**Validation.** `build_asset(keyvalues)` is the one place that decides typed versus generic for incoming metadata, shared by the MCP server and the dashboard's asset page. It requires an `asset` key and rejects reserved `_`-prefixed keys.

**Ownership.** `_owner` is a reserved keyvalue stamped automatically from `STARGAZER_OWNER` for attribution; users never type it. It records who made a record and decides which public companions `fetch()` takes. It grants or denies nothing else.

### Core Methods

- `fetch()` — downloads self, then every companion into the same directory; returns the local path
- `store(path, companions=None, **kwargs)` — a classmethod that builds the asset, sets the given attributes, stores the file and explicitly named companions, sets `cid` and `path`, and returns it
- `to_dict()` — the asset as a storage record (`cid`, `uri`, `name`, `keyvalues`), the shape `specialize()` reads
- `declared_fields()` — the names of the fields a type declares

See the [Catalog](../reference/catalog.md#asset-types) for every registered asset type.

## Companions

Assets link in two ways, and they're the edges of the asset graph: `companion_of` (belongs beside) and `<asset>_cid` fields (made from).

A companion is a file a tool expects beside another, such as an index or a sequence dictionary. It records its primary file's CID in `companion_of`, and `fetch()` downloads it into the same directory so tools find an index next to its file. `Reference(cid="bafk…").fetch()` also brings every `ReferenceIndex`, `SequenceDict` and `AlignerIndex` with `companion_of="bafk…"`; any asset with `companion_of` set is one. Where companions are looked for is in [Configuration](configuration.md#writing-and-reading).

**Storing companions is part of `store()`.** Its optional `companions` mapping names each companion’s asset type and local path. Companions inherit the parent’s declared fields that their own types also declare, and link to the stored parent through `companion_of`; extra keyvalues are not copied. Every named file must exist before storage starts. Uploads run sequentially, and a later failure does not roll back files already stored.

`companion_of` is the only link `fetch()` follows. Fields like `reference_cid` and `source_cid` are provenance: `assemble(reference_cid=…)` finds every alignment made against a reference, and `fetch()` leaves them behind.

Every task output records what it was made from. An `Alignment` records its `source_cid` (the reads, or the alignment before it) and its `reference_cid`. A `Variants` records its `source_cids` (the alignment, or the GVCFs or VCF it was made from). From a cohort's VCF, the links lead back through each BAM to the reads and the reference.

## Assembly

`assemble(**filters)` queries the asset graph by keyvalue, deduplicates by CID, and returns a flat `list[Asset]` of specialized subclass instances. Every filter must match exactly; a list value matches any of its entries.

Records come back through `specialize(record)`, which is graceful at query time: an unregistered key, or a record whose values don't parse against its class, falls back to a bare `Asset` instead of raising, so one malformed record can't crash an `assemble()`.

For one type, `Type.find_all(**filters)` is `assemble()` narrowed to that type's key and class, newest first, and `Type.find(**filters)` is its newest match: with several, the newest wins, and with none it raises a `ValueError` naming the type and the filters, or returns `None` when `required=False`. Workflows look up their inputs this way ([Writing a Workflow](../guides/writing-a-workflow.md)).

## Storage Layer

`utils/storage.py` defines `StorageClient`, the one storage interface. Bytes go to the object store, metadata to the index (one row per CID), public data joins queries from Pinata when `PINATA_JWT` is set, and a local cache sits in front of downloads. The CID comes from `utils/cid.py`, which builds the same UnixFS DAG Pinata does, so identity never depends on where a file is stored. Locations and settings are in [Configuration](configuration.md).

Two helpers sit beside it for public inputs. `utils/fetch.py` downloads a file over HTTP(S) into a directory: it downloads to a temporary file (in parallel Range requests, each retried from where it stopped, when the size is pinned and the server supports them; otherwise as one stream, with no limit on the whole download, only on a stalled connection), checks whatever the caller pinned (size, sha256, md5), and renames it into place, and a copy already there that verifies is reused without a request. With nothing pinned it reports the sha256 it computed, so the first fetch can be pinned afterwards; the result carries the path and the url, byte count and sha256 a manifest records. It also builds NCBI GEO supplementary-file URLs from GSM and GSE accessions. `utils/sampling.py` picks at most a given number of names by seeded hash rank, so the same set of names yields the same sample in any order.

Tasks and notebooks reach storage through `Asset.fetch()`, `Asset.store()` and `assemble()`, and keys a type doesn't declare go in `store`'s `keyvalues` argument. `get_client()` is an escape hatch for what those can't do, a last resort and not a way to write metadata.
