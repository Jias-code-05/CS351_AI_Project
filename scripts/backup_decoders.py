"""Hash-checked backup and restoration of the persistent decoder registry."""

import argparse
import json
import shutil
from hashlib import sha256
from pathlib import Path

from omnicompress.decoder_store import discover


def _files(root: Path) -> dict[str, str]:
    registry = root / "registry.json"
    records = json.loads(registry.read_text(encoding="utf-8"))
    if records.get("schema") != 1 or not isinstance(records.get("models"), list):
        raise ValueError("invalid decoder registry")
    names = {"registry.json"}
    for item in records["models"]:
        if (item.get("kind") not in ("text", "audio")
                or not isinstance(item.get("sha256"), str)
                or len(item["sha256"]) != 64):
            raise ValueError("invalid decoder entry")
        name = f"{item['kind']}-{item['sha256']}.json"
        path = root / name
        if path.is_symlink() or sha256(path.read_bytes()).hexdigest() != item["sha256"]:
            raise ValueError(f"decoder hash mismatch: {name}")
        names.add(name)
    discover(root)
    return {name: sha256((root / name).read_bytes()).hexdigest() for name in sorted(names)}


def backup(source: Path, destination: Path) -> dict[str, str]:
    if destination.exists():
        raise ValueError("backup destination already exists")
    manifest = _files(source)
    destination.mkdir(parents=True)
    for name in manifest:
        shutil.copy2(source / name, destination / name)
    (destination / "backup_manifest.json").write_text(
        json.dumps({"schema": 1, "files": manifest}, indent=2, sort_keys=True) + "\n",
        encoding="utf-8")
    return manifest


def restore(backup_dir: Path, destination: Path) -> dict[str, str]:
    if destination.exists() and any(destination.iterdir()):
        raise ValueError("restore destination must be empty")
    record = json.loads((backup_dir / "backup_manifest.json").read_text(encoding="utf-8"))
    if record.get("schema") != 1 or not isinstance(record.get("files"), dict):
        raise ValueError("invalid backup manifest")
    manifest = record["files"]
    if "registry.json" not in manifest:
        raise ValueError("registry file absent from backup")
    for name, digest in manifest.items():
        if (not isinstance(name, str) or Path(name).name != name or not name.endswith(".json")
                or not isinstance(digest, str) or len(digest) != 64):
            raise ValueError("invalid backup entry")
        path = backup_dir / name
        if path.is_symlink() or sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"backup file hash mismatch: {name}")
    destination.mkdir(parents=True, exist_ok=True)
    for name in manifest:
        shutil.copy2(backup_dir / name, destination / name)
    if _files(destination) != manifest:
        raise ValueError("restored registry differs from backup")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("backup", "restore"))
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    result = backup(args.source, args.destination) if args.action == "backup" else restore(
        args.source, args.destination)
    print(f"{len(result)} registry files verified")
