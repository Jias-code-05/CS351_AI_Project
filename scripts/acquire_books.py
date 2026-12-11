"""Import independent classic books from pinned Standard Ebooks XHTML sources."""

import argparse
import json
import re
import subprocess
import xml.etree.ElementTree as ET
from hashlib import sha256
from pathlib import Path

BOOKS = {
    "jane-austen_pride-and-prejudice": "91ffbebc833e7e4d06730afbb81a6024dc92e7cc",
    "charles-dickens_a-christmas-carol": "c869b75c7c9c89bb5dcc26cfea1f819dd57709f2",
    "mary-shelley_frankenstein": "ada1de28360d7392f761c68af9fea2bc9bb4f3a5",
    "bram-stoker_dracula": "e12bd01d16d938f8e0889e83584226fc7d42002d",
    "herman-melville_moby-dick": "3303b6a7dccbcb9e341819ba4cc840b38b36907f",
    "mark-twain_the-adventures-of-huckleberry-finn": "bc5d473a5c0b7191279372c6ea87ed1a4501389c",
    "charlotte-bronte_jane-eyre": "6a2cb554ef80e6fd0882dcecab4fc06ce2298526",
    "emily-bronte_wuthering-heights": "69a0452a15a67f9c0f3119efe53115adb269d738",
    "oscar-wilde_the-picture-of-dorian-gray": "fddca514b83fea1926433e29546e1f814f7d1068",
    "h-g-wells_the-time-machine": "fbd98543d4195ffdd8dbb90facb4309223bcb147",
    "louisa-may-alcott_little-women": "279cdbb9a6885afd1b1321d8c1b687d6448199cf",
    "robert-louis-stevenson_treasure-island": "5fcd77dc7a3814c11d258ad2364b9303c387b687",
    "arthur-conan-doyle_the-hound-of-the-baskervilles": "fee16ecc2adbcbcfcb877ce61002c9cf7d21b45b",
    "edgar-allan-poe_short-fiction": "e6c92d42e9835729b12ab9ad5a822abb38c91f02",
    "jack-london_white-fang": "6a17d530b78c1813aa37b4931c25eec9ac0cf69c",
    "james-joyce_dubliners": "cc85bb3d5856d30fbac8899e2f22e83c02f41f6b",
}
MAX_BOOK = 8 * 1024 * 1024
EXCLUDE = {"titlepage", "halftitlepage", "colophon", "imprint", "uncopyright", "toc",
           "endnotes", "about", "frontispiece", "afterword"}


def _git(*args: str) -> str:
    return subprocess.run(("git", *args), check=True, capture_output=True, text=True).stdout.strip()


def _chapter_key(path: Path) -> tuple:
    return tuple(int(part) if part.isdigit() else part for part in re.split(r"(\d+)", path.stem))


def _book_text(checkout: Path) -> tuple[bytes, list[str]]:
    chapters = []
    for path in sorted((checkout / "src/epub/text").glob("*.xhtml"), key=_chapter_key):
        if path.stem in EXCLUDE:
            continue
        document = ET.parse(path)
        body = document.find("{http://www.w3.org/1999/xhtml}body")
        if body is None:
            raise ValueError(f"missing XHTML body: {path}")
        lines = [" ".join(part.split()) for part in body.itertext() if part.strip()]
        chapter = "\n".join(line for line in lines if line)
        if chapter:
            chapters.append((path.name, chapter))
    if not chapters:
        raise ValueError(f"empty book: {checkout}")
    body = "\n\n".join(content for _, content in chapters).encode("utf-8")
    if not 8192 <= len(body) <= MAX_BOOK:
        raise ValueError(f"book outside size bounds: {checkout}")
    return body, [name for name, _ in chapters]


def acquire(root: Path, cache: Path) -> dict[str, int]:
    manifest = root / "source_families.json"
    records = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else {}
    if not isinstance(records, dict):
        raise TypeError("invalid source provenance")
    cache.mkdir(parents=True, exist_ok=True)
    counts = {}
    for slug, revision in BOOKS.items():
        checkout = cache / slug
        url = f"https://github.com/standardebooks/{slug}.git"
        if not (checkout / ".git").exists():
            _git("clone", "--depth", "1", "--filter=blob:none", "--sparse", url, str(checkout))
        if _git("-C", str(checkout), "rev-parse", "HEAD") != revision:
            _git("-C", str(checkout), "fetch", "--depth", "1", "origin", revision)
            _git("-C", str(checkout), "checkout", "--detach", revision)
        _git("-C", str(checkout), "sparse-checkout", "set", "src/epub/text")
        license_text = (checkout / "LICENSE.md").read_text(encoding="utf-8")
        if "CC0 1.0 Universal Public Domain Dedication" not in license_text:
            raise ValueError(f"unexpected book contribution license: {slug}")
        data, chapters = _book_text(checkout)
        relative = f"books/{slug}.txt"
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and target.read_bytes() != data:
            raise ValueError(f"existing book changed: {relative}")
        target.write_bytes(data)
        records[relative] = {
            "family_id": f"standardebooks:{slug}", "dataset": "Standard Ebooks source",
            "origin_url": f"https://github.com/standardebooks/{slug}/tree/{revision}/src/epub/text",
            "source_revision": revision, "license": "Original English work: believed public domain; Standard Ebooks contributions CC0 1.0",
            "license_url": f"https://github.com/standardebooks/{slug}/blob/{revision}/LICENSE.md",
            "sha256": sha256(data).hexdigest(), "original_format": "xhtml",
            "conversion_history": ["Extract XHTML body text in natural filename order", "Normalize whitespace to UTF-8 text"],
            "source_chapters": chapters,
        }
        counts[slug] = len(data)
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps(records, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-root", type=Path, default=Path("data/raw"))
    parser.add_argument("--cache", type=Path, default=Path(".datasets-cache/standardebooks"))
    args = parser.parse_args()
    print(acquire(args.output_root, args.cache))
