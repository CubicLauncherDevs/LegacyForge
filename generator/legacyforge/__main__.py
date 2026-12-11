import argparse
import sys
from pathlib import Path

from . import validate
from .generate import main as generate_main
from .overrides import Overrides


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="legacyforge")
    parser.add_argument("--root", default=".")
    subparsers = parser.add_subparsers(dest="command", required=True)

    generate_parser = subparsers.add_parser("generate", help="generate and validate metadata")
    generate_parser.add_argument("--meta", default="meta")
    generate_parser.add_argument("--cache", default=".cache")
    generate_parser.add_argument("--jobs", type=int, default=6)
    generate_parser.add_argument(
        "--only",
        action="append",
        default=[],
        help="process selected versions for diagnostics; implies --dry-run",
    )
    generate_parser.add_argument("--dry-run", action="store_true")
    generate_parser.add_argument("--accept-artifact-changes", action="store_true")
    generate_parser.add_argument("--accept-removals", action="store_true")

    validate_parser = subparsers.add_parser("validate", help="validate generated metadata")
    validate_parser.add_argument("--meta", default="meta")
    validate_parser.add_argument("--schemas", default="schemas")

    args = parser.parse_args(argv)
    if args.command == "generate":
        return generate_main(
            [
                "--root",
                args.root,
                "--meta",
                args.meta,
                "--cache",
                args.cache,
                "--jobs",
                str(args.jobs),
                *(["--dry-run"] if args.dry_run else []),
                *(["--accept-artifact-changes"] if args.accept_artifact_changes else []),
                *(["--accept-removals"] if args.accept_removals else []),
                *[item for value in args.only for item in ("--only", value)],
            ]
        )

    root = Path(args.root).resolve()
    overrides = Overrides.load(root / "overrides")
    result = validate.validate_repository((root / args.meta).resolve(), (root / args.schemas).resolve(), overrides)
    if result.ok:
        print("metadata is valid")
        return 0
    for message in result.errors:
        print(message, file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
