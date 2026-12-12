"""Render E12 and E14 figures from their real JSON result files."""

import json
from pathlib import Path

from scripts.run_experiments import _bar_svg


def run(report_dir: Path) -> None:
    prefect = json.loads((report_dir / "e12-prefect-reliability.json").read_text(encoding="utf-8"))
    latency = json.loads((report_dir / "e14-service-latency.json").read_text(encoding="utf-8"))
    if prefect["model_sha256"] != latency["model_sha256"]:
        raise ValueError("operational results refer to different models")
    _bar_svg("E12 controlled Prefect task attempts", ["without retry: failed",
                                                    "with retry: completed"],
             [prefect["without_retry"]["attempts"], prefect["with_retry"]["attempts"]],
             report_dir / "e12-retry-attempts.svg")
    names = sorted(latency["media"])
    for stage, title, filename in (("http_recommend", "E14 median HTTP recommendation latency",
                                    "e14-recommend-latency.svg"),
                                   ("http_compress", "E14 median HTTP compression latency",
                                    "e14-compress-latency.svg")):
        _bar_svg(title, names, [latency["media"][name]["timings"][stage]["median_ms"]
                                  for name in names], report_dir / filename, " ms")


if __name__ == "__main__":
    registry = Path("artifacts/registry")
    pointer = json.loads((registry / "current.json").read_text(encoding="utf-8"))
    manifest = json.loads((registry / pointer["manifest"]).read_text(encoding="utf-8"))
    run(Path("artifacts/experiments/report") / manifest["sha256"][:16])
