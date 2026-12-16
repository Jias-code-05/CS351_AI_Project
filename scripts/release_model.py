"""Prepare and verify the small immutable model bundle used for local demos.

The bundle contains the approved optimizer, its source manifest, and retained
decoder artifacts. It contains no raw training files or private configuration.
"""

import argparse
import json
import re
import shutil
from hashlib import sha256
from pathlib import Path

from scripts.validate_artifact import validate


def _digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def prepare(source: Path, destination: Path) -> dict:
    source = source.resolve(strict=True)
    destination = destination.resolve()
    if destination.exists():
        raise ValueError("release destination already exists; existing artifacts are immutable")
    name = validate(source)
    digest = re.fullmatch(r"tabular-([0-9a-f]{64})\.json", name)
    if digest is None:
        raise ValueError("invalid approved model name")
    names = ["current.json", name, name.replace(".json", ".joblib"),
             f"sources-{digest.group(1)}.json"]
    pointer = json.loads((source / "current.json").read_text(encoding="utf-8"))
    if pointer.get("manifest") != name:
        raise ValueError("release requires the currently approved model")
    names.extend(str(path.relative_to(source)).replace("\\", "/")
                 for path in sorted((source / "decoders").iterdir()) if path.is_file())
    destination.mkdir(parents=True)
    for name in names:
        origin = source / name
        if origin.is_symlink() or not origin.is_file():
            raise ValueError("release source contains an unsafe or missing artifact")
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(origin, target)
    validate(destination)
    manifest = {"format": 1, "approved_manifest": pointer["manifest"],
                "files": {name: {"sha256": _digest(destination / name),
                                 "bytes": (destination / name).stat().st_size} for name in sorted(names)}}
    (destination.parent / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def verify(directory: Path) -> dict:
    directory = directory.resolve(strict=True)
    manifest = json.loads((directory.parent / "manifest.json").read_text(encoding="utf-8"))
    entries = manifest.get("files")
    if manifest.get("format") != 1 or not isinstance(entries, dict):
        raise ValueError("invalid release manifest")
    actual = {str(path.relative_to(directory)).replace("\\", "/")
              for path in directory.rglob("*") if path.is_file() or path.is_symlink()}
    if actual != set(entries):
        raise ValueError("release file set differs from manifest")
    for name, expected in entries.items():
        path = directory / name
        if (not isinstance(name, str) or Path(name).is_absolute() or ".." in Path(name).parts or
                path.is_symlink() or not path.is_file() or
                path.stat().st_size != expected.get("bytes") or _digest(path) != expected.get("sha256")):
            raise ValueError("release artifact integrity check failed")
    if validate(directory) != manifest.get("approved_manifest"):
        raise ValueError("release approved model differs from manifest")
    return {"approved_manifest": manifest["approved_manifest"], "artifact_files": len(entries),
            "bundle_bytes": sum(item["bytes"] for item in entries.values())}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("prepare", "verify"))
    parser.add_argument("--source", type=Path, default=Path("artifacts/registry"))
    parser.add_argument("--destination", type=Path, default=Path("release/registry"))
    args = parser.parse_args()
    result = prepare(args.source, args.destination) if args.action == "prepare" else verify(args.destination)
    if args.action == "prepare":
        result = {"approved_manifest": result["approved_manifest"],
                  "artifact_files": len(result["files"]),
                  "bundle_bytes": sum(item["bytes"] for item in result["files"].values())}
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
