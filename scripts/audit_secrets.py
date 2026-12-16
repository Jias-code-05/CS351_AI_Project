"""Report high-confidence credential markers in tracked files and Git history.

Prints only marker names and paths, never matching content or credential values.
"""

import argparse
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKERS = {
    "GitHub token": rb"\b(?:ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{40,})\b",
    "OpenAI-style key": rb"\bsk-[A-Za-z0-9_-]{32,}\b",
    "AWS access key": rb"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b",
    "Google API key": rb"\bAIza[A-Za-z0-9_-]{35}\b",
    "Slack token": rb"\bxox[baprs]-[A-Za-z0-9-]{20,}\b",
    "private key block": rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
    "SMTP password assignment": rb"OMNI_SMTP_PASSWORD[ \t]*=[ \t]*[^\s#]+",
    "Discord webhook assignment": rb"OMNI_DISCORD_WEBHOOK[ \t]*=[ \t]*https://",
}


def _git(*arguments: str) -> subprocess.CompletedProcess:
    return subprocess.run(("git", *arguments), cwd=ROOT, capture_output=True, check=False)


def run() -> dict:
    tracked = [Path(name.decode("utf-8")) for name in _git("ls-files", "-z").stdout.split(b"\0")
               if name]
    findings = []
    for path in tracked:
        full = ROOT / path
        if not full.is_file() or full.stat().st_size > 4 * 1024 * 1024:
            continue
        data = full.read_bytes()
        if b"\0" in data[:1024]:
            continue
        for name, pattern in MARKERS.items():
            if re.search(pattern, data):
                findings.append({"marker": name, "path": path.as_posix()})
    commits = _git("rev-list", "--all").stdout.decode("ascii").splitlines()
    history_paths = set()
    combined = (r"ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{40,}|"
                r"sk-[A-Za-z0-9_-]{32,}|(AKIA|ASIA)[A-Z0-9]{16}|"
                r"AIza[A-Za-z0-9_-]{35}|xox[baprs]-[A-Za-z0-9-]{20,}|"
                r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----|"
                r"OMNI_SMTP_PASSWORD[[:blank:]]*=[[:blank:]]*[^[:space:]#]+|"
                r"OMNI_DISCORD_WEBHOOK[[:blank:]]*=[[:blank:]]*https://")
    for commit in commits:
        matches = _git("grep", "-I", "-l", "-E", combined, commit, "--")
        if matches.returncode not in (0, 1):
            raise RuntimeError("could not scan Git history")
        for line in matches.stdout.decode("utf-8", errors="replace").splitlines():
            history_paths.add(line.split(":", 1)[-1])
    private_tracked = [str(path) for path in tracked if str(path).lower() == ".env" or
                       str(path).startswith(("data/raw/", "artifacts/registry/"))]
    return {"tracked_files_scanned": len(tracked), "commits_scanned": len(commits),
            "tracked_marker_findings": findings,
            "history_files_with_marker": sorted(history_paths),
            "private_data_paths_tracked": private_tracked,
            "scope": "high-confidence patterns only; not a complete credential proof"}


def main() -> None:
    import json

    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = run()
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
