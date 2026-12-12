"""Create provenance-bearing manifests without copying private file contents."""

import json
import re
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
    family_id: str = ""
    dataset: str = "unattributed"
    origin_url: str = ""
    license: str = ""


def inventory(root: Path, *, max_file_bytes: int = 8 * 1024 * 1024) -> list[Source]:
    root = root.resolve()
    if not root.is_dir():
        raise ValueError("dataset root does not exist")
    provenance_path = root / "source_families.json"
    provenance = json.loads(provenance_path.read_text(encoding="utf-8")) if provenance_path.exists() else {}
    if not isinstance(provenance, dict):
        raise TypeError("invalid source provenance")
    sources = []
    for path in sorted(root.rglob("*")):
        if path == provenance_path or path.is_symlink() or not path.is_file():
            continue
        size = path.stat().st_size
        if size > max_file_bytes:
            continue
        relative = path.relative_to(root).as_posix()
        data = path.read_bytes()
        record = provenance.get(relative, {})
        if not isinstance(record, dict):
            raise TypeError(f"invalid source provenance: {relative}")
        family = record.get("family_id", relative)
        if not isinstance(family, str) or not family.strip():
            raise ValueError(f"missing source family: {relative}")
        digest = sha256(data).hexdigest()
        if "sha256" in record and record["sha256"] != digest:
            raise ValueError(f"source checksum differs from provenance: {relative}")
        sources.append(Source(relative, str(path), digest, len(data),
                              family_id=family, dataset=record.get("dataset", "unattributed"),
                              origin_url=record.get("origin_url", ""),
                              license=record.get("license", "")))
    return sources


def _near_text(a: Source, b: Source) -> bool:
    """Approximate normalized word-shingle match; provenance remains primary."""
    suffixes = {".txt", ".md", ".csv", ".json", ".xml"}
    if Path(a.path).suffix.lower() not in suffixes or Path(b.path).suffix.lower() not in suffixes:
        return False
    if max(a.size, b.size) > 0 and min(a.size, b.size) / max(a.size, b.size) < 0.7:
        return False

    def shingles(source: Source) -> set[tuple[str, ...]]:
        words = re.findall(r"\w+", Path(source.path).read_text(encoding="utf-8", errors="ignore").lower())[:20_000]
        width = min(5, len(words))
        return {tuple(words[i:i + width]) for i in range(len(words) - width + 1)} if width else set()

    left, right = shingles(a), shingles(b)
    return bool(left and right and len(left & right) / len(left | right) >= 0.85)


def _groups(sources: list[Source]) -> dict[str, str]:
    parent = {source.source_id: source.source_id for source in sources}

    def find(key: str) -> str:
        while parent[key] != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    def union(a: str, b: str) -> None:
        a, b = find(a), find(b)
        parent[max(a, b)] = min(a, b)

    for index, left in enumerate(sources):
        for right in sources[index + 1:]:
            if (left.family_id and left.family_id == right.family_id
                    or left.sha256 == right.sha256 or _near_text(left, right)):
                union(left.source_id, right.source_id)
    return {source.source_id: find(source.source_id) for source in sources}


def split_sources(sources: list[Source], *, seed: str = "omni-v1", test_fraction: float = 0.2) -> list[Source]:
    """Keep known source families, exact copies and near-text copies together."""
    if not 0 < test_fraction < 1:
        raise ValueError("invalid test fraction")
    group_for = _groups(sources)
    groups = sorted(set(group_for.values()))
    if len(groups) < 2:
        raise ValueError("at least two distinct source groups required")
    count = max(1, min(len(groups) - 1, round(len(groups) * test_fraction)))
    ranked = sorted(groups, key=lambda digest: sha256((seed + digest).encode()).digest())
    test = set(ranked[:count])
    return [Source(source.source_id, source.path, source.sha256, source.size,
                   "test" if group_for[source.source_id] in test else "train",
                   source.family_id, source.dataset, source.origin_url, source.license)
            for source in sources]


def partition_sources(sources: list[Source], *, seed: str = "omni-four-v1") -> list[Source]:
    """Deterministic four-way partition for codec, optimizer, validation and test."""
    group_for = _groups(sources)
    groups = sorted(set(group_for.values()))
    if len(groups) < 4:
        raise ValueError("at least four independent source groups required")
    labels = ("codec_train", "optimizer_train", "validation", "test")
    grouped: dict[str, list[str]] = {}
    for group in groups:
        member = next(source for source in sources if group_for[source.source_id] == group)
        suffix = Path(member.path).suffix.lower()
        if suffix == ".wav":
            category = "audio"
        elif suffix in {".txt", ".md", ".csv", ".json", ".xml"}:
            category = "text"
        elif suffix in {".mp4", ".ogv", ".webm"}:
            category = "video"
        elif suffix in {".png", ".jpg", ".jpeg", ".gif", ".webp"}:
            category = f"image:{member.dataset}"
        else:
            category = "other"
        grouped.setdefault(category, []).append(group)
    assignments = {}
    for category, cohort in grouped.items():
        ranked = sorted(cohort, key=lambda key: sha256((seed + category + key).encode()).digest())
        if category == "audio":
            # Keep the largest speaker cohort in codec training so one speaker
            # cannot dominate validation or final test by recording count.
            sizes = {group: sum(group_for[source.source_id] == group for source in sources)
                     for group in cohort}
            largest = max(ranked, key=lambda group: sizes[group])
            ranked = [largest, *(group for group in ranked if group != largest)]
        for index, group in enumerate(ranked):
            assignments[group] = labels[index % 4]
    return [Source(source.source_id, source.path, source.sha256, source.size,
                   assignments[group_for[source.source_id]], source.family_id,
                   source.dataset, source.origin_url, source.license) for source in sources]


def save_manifest(sources: list[Source], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"schema": 1, "sources": [asdict(source) for source in sources]},
                               indent=2, sort_keys=True) + "\n", encoding="utf-8")
