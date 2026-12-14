"""Explicit operator promotion and retirement for trained decoder artifacts."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from omnicompress.decoder_store import discover, set_state


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("list", "approve", "retire"))
    parser.add_argument("--decoder-dir", type=Path, default=Path("artifacts/registry/decoders"))
    parser.add_argument("--sha256", help="full artifact SHA-256 for approve/retire")
    parser.add_argument("--kind", choices=("text", "audio", "neural_fixed", "neural_adaptive"),
                        help="required if one neural model has fixed and adaptive codec entries")
    args = parser.parse_args()
    if args.action == "list":
        active, retained = discover(args.decoder_dir)
        print(f"approved encoders: {active}\nretained decoders: {retained}")
    else:
        if not args.sha256:
            parser.error("--sha256 is required")
        set_state(args.decoder_dir, args.sha256,
                  "approved" if args.action == "approve" else "decode_only", kind=args.kind)
        print(f"{args.action}: {args.sha256}")


if __name__ == "__main__":
    main()
