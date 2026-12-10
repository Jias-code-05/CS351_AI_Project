"""Create provenance-bearing manifests without copying private file contents."""

import json
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path


@dataclass(frozen=True)
class Source:
    source_id: str
    path: str
    sha256: str
    size: int
    split: str = "unassigned"


def inventory(root: Path, *, max_file_bytes: int = 8 * 1024 * 1024) -> list[Source]:
    root = root.resolve()
    if not root.is_dir():
        raise ValueError("dataset root does not exist")
    sources = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        size = path.stat().st_size
        if size > max_file_bytes:
            continue
        relative = path.relative_to(root).as_posix()
        data = path.read_bytes()
        sources.append(Source(relative, str(path), sha256(data).hexdigest(), len(data)))
    return sources


def split_sources(sources: list[Source], *, seed: str = "omni-v1", test_fraction: float = 0.2) -> list[Source]:
    """Keep exact duplicate content in the same split, regardless of pathname."""
    if not 0 < test_fraction < 1:
        raise ValueError("invalid test fraction")
    groups = sorted({source.sha256 for source in sources})
    if len(groups) < 2:
        raise ValueError("at least two distinct source groups required")
    count = max(1, min(len(groups) - 1, round(len(groups) * test_fraction)))
    ranked = sorted(groups, key=lambda digest: sha256((seed + digest).encode()).digest())
    test = set(ranked[:count])
    return [Source(source.source_id, source.path, source.sha256, source.size,
                   "test" if source.sha256 in test else "train") for source in sources]


def save_manifest(sources: list[Source], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"schema": 1, "sources": [asdict(source) for source in sources]},
                               indent=2, sort_keys=True) + "\n", encoding="utf-8")
