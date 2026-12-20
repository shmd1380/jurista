"""Source registry loader — §4.3 mandatory-metadata contract (issue #1).

``sources/registry.yaml`` is the single source of truth for what the system
may read from and cite (binding rule 5; ARCHITECTURE.md §4.3, §13). Every
entry must carry the full §4.3 mandatory metadata; this module enforces the
contract at load time, so an incomplete entry can never reach the eval
harness, the ingestion pipeline or the citation gate.

Integrity (§15 risk 6): the recorded sha256 checksum is verified against the
canonical text bytes on disk at every load — a drifted text refuses to load
instead of silently evaluating or being cited. v0.1 pins ONE canonical text
per entry; a multi-file pinning scheme lands with the full-risalah
digitization ticket and is deliberately rejected here until then.

Licensing (§15 risk 2, open item O-2): the license string is recorded
verbatim and carried as-is; this module records status, it never approves
it. O-2 (license review of each digitization source) gates any ingestion
batch — registration alone does not lift that gate.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

__all__ = ["RegisteredSource", "Registry", "load_registry"]

_SHA256_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
_SOURCE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
_STATUSES = frozenset({"registered", "ingested", "indexed"})

# ARCHITECTURE.md §4.3, mirrored verbatim by the registry header contract.
# If ARCHITECTURE.md and this list drift, ARCHITECTURE.md wins and both the
# registry header and this tuple are corrected in the same commit.
_MANDATORY_KEYS = (
    "source_id",
    "layer",
    "title",
    "author_death_h",
    "edition",
    "provenance",
    "checksum",
    "files",
    "status",
)


@dataclass(frozen=True)
class RegisteredSource:
    """One §4.3-complete registry entry, checksum-verified at load time."""

    source_id: str
    layer: str
    title: dict[str, str]
    author_death_h: str
    edition: dict[str, str]
    provenance: dict
    checksum: str
    files: tuple[dict[str, str], ...]
    status: str


@dataclass(frozen=True)
class Registry:
    """The loaded registry: its entries plus the registry file's own digest."""

    sources: tuple[RegisteredSource, ...]
    sha256: str  # sha256 of the registry file bytes (eval-report provenance)

    @property
    def source_ids(self) -> frozenset[str]:
        return frozenset(source.source_id for source in self.sources)

    def checksum_of(self, source_id: str) -> str | None:
        """Recorded canonical-text checksum for ``source_id``, or None."""
        for source in self.sources:
            if source.source_id == source_id:
                return source.checksum
        return None


def _fail(label: str, problem: str) -> None:
    raise ValueError(f"registry entry {label}: {problem}")


def _require_nonempty_str(mapping: dict, key: str, label: str) -> str:
    value = mapping.get(key)
    if not isinstance(value, str) or not value.strip():
        _fail(label, f"mandatory field {key!r} must be a non-empty string")
    return value


def _validated_entry(
    raw: dict, index: int, layer_ids: frozenset[str], repo_root: Path
) -> RegisteredSource:
    label = f"#{index} ({raw.get('source_id', 'unidentified')})"

    for key in _MANDATORY_KEYS:
        if key not in raw:
            _fail(label, f"missing §4.3 mandatory field {key!r}")

    source_id = raw["source_id"]
    if not isinstance(source_id, str) or not _SOURCE_ID_RE.fullmatch(source_id):
        _fail(label, f"source_id {source_id!r} must be a stable slug (lowercase/digits/._-)")

    layer = raw["layer"]
    if layer not in layer_ids:
        _fail(label, f"unknown layer {layer!r} — must be one of the registry layers (D-09)")

    title = raw["title"]
    if not isinstance(title, dict) or not any(
        isinstance(value, str) and value.strip() for value in title.values()
    ):
        _fail(label, "title must carry at least one non-empty display string (rule 3)")

    author_death_h = raw["author_death_h"]
    if not isinstance(author_death_h, str) or not author_death_h.strip():
        _fail(label, "author_death_h must be a non-empty string (living authors: 'living …')")

    edition = raw["edition"]
    if not isinstance(edition, dict):
        _fail(label, "edition must be a mapping (printed edition pin, §4.3)")
    for key in ("publisher", "year", "hadith_numbering"):
        _require_nonempty_str(edition, key, label)

    provenance = raw["provenance"]
    if not isinstance(provenance, dict):
        _fail(label, "provenance must be a mapping")
    _require_nonempty_str(provenance, "digitized_from", label)
    _require_nonempty_str(provenance, "license", label)

    checksum = raw["checksum"]
    if not isinstance(checksum, str) or not _SHA256_RE.fullmatch(checksum):
        _fail(label, "checksum must be 'sha256:<64 hex digits>'")

    files_raw = raw["files"]
    if not isinstance(files_raw, list) or not files_raw:
        _fail(label, "files must be a non-empty list of {path, format} mappings")
    files: list[dict[str, str]] = []
    for item in files_raw:
        if not isinstance(item, dict):
            _fail(label, "each files entry must be a {path, format} mapping")
        files.append(
            {
                "path": _require_nonempty_str(item, "path", label),
                "format": _require_nonempty_str(item, "format", label),
            }
        )

    status = raw["status"]
    if status not in _STATUSES:
        _fail(label, f"status must be one of {sorted(_STATUSES)}")

    # §15 risk 6: the checksum pin is verified against the bytes on disk at
    # every load. v0.1 pins exactly one canonical text per entry.
    if len(files) != 1:
        _fail(label, f"v0.1 contract pins one canonical text per entry, got {len(files)}")
    text_path = repo_root / files[0]["path"]
    if not text_path.is_file():
        _fail(label, f"canonical text {files[0]['path']!r} not found at {text_path}")
    digest = hashlib.sha256(text_path.read_bytes()).hexdigest()
    if digest != checksum.removeprefix("sha256:"):
        _fail(label, "checksum mismatch: canonical text drifted from the recorded pin (§15 risk 6)")

    return RegisteredSource(
        source_id=source_id,
        layer=layer,
        title={key: value for key, value in title.items() if isinstance(value, str)},
        author_death_h=author_death_h,
        edition=dict(edition),
        provenance=dict(provenance),
        checksum=checksum,
        files=tuple(files),
        status=status,
    )


def load_registry(path: str | Path) -> Registry:
    """Load and fully validate the source registry (§4.3 contract).

    Raises ValueError with a precise reason for any contract violation,
    TypeError for structurally mistyped files (a YAML mapping/list that is
    not the required shape), and FileNotFoundError for a missing file. The
    returned Registry carries the sha256 of the registry file bytes itself,
    so eval reports can pin the exact registry state they were produced
    against.

    ``files[].path`` values are REPO-ROOT-relative (the §4.3 example shape
    "sources/<slug>/text.txt" reads that way); the registry's pinned location
    <root>/sources/registry.yaml makes ``parent.parent`` the repo root.
    """
    registry_path = Path(path)
    raw_bytes = registry_path.read_bytes()
    raw = yaml.safe_load(raw_bytes.decode("utf-8"))
    if not isinstance(raw, dict):
        raise TypeError("registry file must be a YAML mapping")

    layers = raw.get("layers")
    if not isinstance(layers, list) or not layers:
        raise ValueError("registry must define the layer list (D-09)")
    layer_ids = frozenset(
        layer["id"] for layer in layers if isinstance(layer, dict) and "id" in layer
    )
    if not layer_ids:
        raise ValueError("registry layers carry no usable ids")

    entries = raw.get("entries")
    if entries is None:
        entries = []
    if not isinstance(entries, list):
        raise TypeError("registry entries must be a list")

    sources = tuple(
        _validated_entry(entry, index, layer_ids, registry_path.parent.parent)
        for index, entry in enumerate(entries, start=1)
    )
    ids = [source.source_id for source in sources]
    if len(ids) != len(set(ids)):
        duplicates = sorted({sid for sid in ids if ids.count(sid) > 1})
        raise ValueError(f"duplicate source_id in registry: {duplicates}")
    return Registry(sources=sources, sha256=hashlib.sha256(raw_bytes).hexdigest())
