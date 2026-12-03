#!/usr/bin/env python
################################################################################
### bump_sop_metadata.py
### [Contact block: see the nearest CLAUDE.md]
### Bump SOP YAML version, effective date, and revision history.
################################################################################

################################################################################
### Import packages
################################################################################

# Standard library imports (alphabetical order within group)
import argparse
import hashlib
import json
import logging
import re
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any, Optional

# Third-party imports (alphabetical order within group)
import yaml

################################################################################
### Constants and configuration
################################################################################

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_LOG_FILE = Path("logs") / f"{Path(__file__).stem}.log"

REQUIRED_METADATA_KEYS = (
    "title",
    "sop_number",
    "version",
    "effective_date",
    "owner",
    "revision_history",
)
REVISION_ROW_KEYS = ("version", "date", "author", "description")
META_ONLY_KEYS = frozenset({"version", "effective_date", "revision_history"})
PLACEHOLDER_EFFECTIVE_DATE = "ddMMMyyyy"

MONTH_ABBREVIATIONS = (
    "JAN",
    "FEB",
    "MAR",
    "APR",
    "MAY",
    "JUN",
    "JUL",
    "AUG",
    "SEP",
    "OCT",
    "NOV",
    "DEC",
)

################################################################################
### Logging configuration
################################################################################

logger = logging.getLogger(__name__)


def setup_logging(log_level: str = "INFO", log_file: Optional[Path] = None) -> None:
    """Configure logging for the script.

    Args:
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL).
        log_file: Path to log file, or None for stream-only logging.
    """
    log_format = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    date_format = "%Y-%m-%d %H:%M:%S"

    handlers: list[logging.Handler] = []
    if log_file:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(log_file, mode="w"))

    logging.basicConfig(
        level=getattr(logging, log_level.upper()),
        format=log_format,
        datefmt=date_format,
        handlers=handlers if handlers else [logging.StreamHandler(sys.stderr)],
    )


################################################################################
### Date and version helpers
################################################################################


def format_document_date(value: date | datetime) -> str:
    """Format a date as ddMMMyyyy with an uppercase English month.

    Args:
        value: Date or datetime to format.

    Returns:
        Date string such as ``17JUL2026``.
    """
    if isinstance(value, datetime):
        value = value.date()
    return f"{value.day:02d}{MONTH_ABBREVIATIONS[value.month - 1]}{value.year:04d}"


def parse_version_tuple(version: str) -> tuple[int, int]:
    """Parse a major.minor version string into integers.

    Args:
        version: Version string such as ``1.0``.

    Returns:
        Tuple of (major, minor).

    Raises:
        ValueError: If version is not two non-negative integers separated by a dot.
    """
    match = re.fullmatch(r"(\d+)\.(\d+)", version.strip())
    if match is None:
        raise ValueError(
            f"Version must look like major.minor (for example 1.0); got {version!r}"
        )
    return int(match.group(1)), int(match.group(2))


def bump_minor_version(version: str) -> str:
    """Increment the minor part of a major.minor version string.

    Args:
        version: Version string such as ``1.0``.

    Returns:
        Bumped version such as ``1.1``.

    Raises:
        ValueError: If version is not two non-negative integers separated by a dot.
    """
    major, minor = parse_version_tuple(version)
    return f"{major}.{minor + 1}"


################################################################################
### Markdown / YAML helpers
################################################################################


class _QuotedStr(str):
    """String that YAML dumps with double quotes."""


def _represent_quoted_str(
    dumper: yaml.SafeDumper,
    data: _QuotedStr,
) -> yaml.Node:
    """Emit a double-quoted YAML string.

    Args:
        dumper: PyYAML dumper.
        data: String value to quote.

    Returns:
        YAML scalar node.
    """
    return dumper.represent_scalar("tag:yaml.org,2002:str", str(data), style='"')


yaml.add_representer(_QuotedStr, _represent_quoted_str, Dumper=yaml.SafeDumper)


def split_front_matter(text: str) -> tuple[dict[str, Any], str]:
    """Split YAML front matter from a Markdown document body.

    Args:
        text: Full Markdown file contents.

    Returns:
        Tuple of (metadata dict, Markdown body without front matter).

    Raises:
        ValueError: If YAML front matter is missing or invalid.
    """
    if not text.startswith("---"):
        raise ValueError("Markdown file must start with YAML front matter (---)")

    match = re.match(r"\A---\s*\n(.*?)\n---\s*\n?(.*)\Z", text, flags=re.DOTALL)
    if match is None:
        raise ValueError("Could not parse YAML front matter delimited by ---")

    raw_yaml, body = match.group(1), match.group(2)
    try:
        metadata = yaml.safe_load(raw_yaml)
    except yaml.YAMLError as e:
        raise ValueError(f"Invalid YAML front matter: {e}") from e

    if not isinstance(metadata, dict):
        raise ValueError("YAML front matter must be a mapping of keys to values")

    return metadata, body


def validate_metadata(metadata: dict[str, Any]) -> dict[str, Any]:
    """Validate required SOP metadata fields.

    Args:
        metadata: Parsed YAML front matter.

    Returns:
        The same metadata dict after validation.

    Raises:
        ValueError: If required fields are missing or mistyped.
    """
    missing = [key for key in REQUIRED_METADATA_KEYS if key not in metadata]
    if missing:
        raise ValueError(f"Missing required YAML fields: {', '.join(missing)}")

    for key in ("title", "sop_number", "version", "effective_date", "owner"):
        value = metadata[key]
        if value is None or str(value).strip() == "":
            raise ValueError(f"YAML field '{key}' must be a non-empty string")
        metadata[key] = str(value).strip()

    history = metadata["revision_history"]
    if not isinstance(history, list) or len(history) == 0:
        raise ValueError("YAML field 'revision_history' must be a non-empty list")

    cleaned_history: list[dict[str, str]] = []
    for index, row in enumerate(history):
        if not isinstance(row, dict):
            raise ValueError(
                f"revision_history item {index + 1} must be a mapping of fields"
            )
        cleaned_row: dict[str, str] = {}
        for key in REVISION_ROW_KEYS:
            if key not in row or row[key] is None or str(row[key]).strip() == "":
                raise ValueError(
                    f"revision_history item {index + 1} missing field '{key}'"
                )
            cleaned_row[key] = str(row[key]).strip()
        cleaned_history.append(cleaned_row)

    metadata["revision_history"] = cleaned_history
    return metadata


def content_fingerprint(metadata: dict[str, Any], body: str) -> str:
    """Hash non-meta YAML fields plus Markdown body for change detection.

    Args:
        metadata: Parsed YAML front matter.
        body: Markdown body without front matter.

    Returns:
        Hex SHA-256 digest of the substantive content.
    """
    substantive = {
        key: value
        for key, value in metadata.items()
        if key not in META_ONLY_KEYS
    }
    payload = json.dumps(
        {"meta": substantive, "body": body},
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def dump_front_matter(metadata: dict[str, Any]) -> str:
    """Serialize SOP metadata to YAML front-matter text (no surrounding ---).

    Args:
        metadata: Metadata mapping to write.

    Returns:
        YAML text for the front-matter block.
    """
    prepared: dict[str, Any] = {}
    for key, value in metadata.items():
        if key in {"title", "sop_number", "version", "effective_date", "owner"}:
            prepared[key] = _QuotedStr(str(value))
        elif key == "revision_history":
            prepared[key] = [
                {
                    "version": _QuotedStr(str(row["version"])),
                    "date": _QuotedStr(str(row["date"])),
                    "author": _QuotedStr(str(row["author"])),
                    "description": _QuotedStr(str(row["description"])),
                }
                for row in value
            ]
        else:
            prepared[key] = value

    dumped = yaml.dump(
        prepared,
        Dumper=yaml.SafeDumper,
        sort_keys=False,
        default_flow_style=False,
        allow_unicode=True,
        width=1000,
    )
    return dumped.rstrip() + "\n"


def join_markdown(metadata: dict[str, Any], body: str) -> str:
    """Join YAML front matter and Markdown body into a full SOP file.

    Args:
        metadata: Validated metadata.
        body: Markdown body without front matter.

    Returns:
        Full Markdown file text.
    """
    body_text = body if body.startswith("\n") or body == "" else "\n" + body
    if not body_text.endswith("\n"):
        body_text += "\n"
    return f"---\n{dump_front_matter(metadata)}---{body_text}"


def bump_sop_metadata(
    metadata: dict[str, Any],
    *,
    author: str,
    description: str,
    effective: date,
    bump_version: bool = True,
) -> dict[str, Any]:
    """Return updated metadata with version/date/history changes applied.

    Args:
        metadata: Validated metadata dict (will not be modified in place).
        author: Revision author name.
        description: Revision description (commit subject).
        effective: Effective date to store.
        bump_version: When True, increment the minor version.

    Returns:
        New metadata dict.
    """
    updated = dict(metadata)
    updated["revision_history"] = [dict(row) for row in metadata["revision_history"]]

    if bump_version:
        updated["version"] = bump_minor_version(str(metadata["version"]))
    else:
        updated["version"] = str(metadata["version"])

    updated["effective_date"] = format_document_date(effective)
    new_row = {
        "version": updated["version"],
        "date": updated["effective_date"],
        "author": author.strip(),
        "description": description.strip(),
    }
    updated["revision_history"] = [new_row, *updated["revision_history"]]
    return updated


def prepare_new_file_metadata(
    metadata: dict[str, Any],
    *,
    author: str,
    effective: date,
) -> dict[str, Any]:
    """Adjust metadata for a brand-new SOP file without forcing a version bump.

    Sets placeholder effective dates to today. Ensures revision history exists.

    Args:
        metadata: Validated metadata.
        author: Author name for a seeded history row if needed.
        effective: Today's date.

    Returns:
        Possibly updated metadata dict.
    """
    updated = dict(metadata)
    updated["revision_history"] = [dict(row) for row in metadata["revision_history"]]
    today = format_document_date(effective)

    if str(updated["effective_date"]).strip() == PLACEHOLDER_EFFECTIVE_DATE:
        updated["effective_date"] = today
        if updated["revision_history"]:
            first = dict(updated["revision_history"][0])
            if first.get("date") == PLACEHOLDER_EFFECTIVE_DATE:
                first["date"] = today
            if not first.get("author") or first.get("author") == "Name":
                first["author"] = author.strip()
            updated["revision_history"][0] = first

    return updated


################################################################################
### Substantive-change detection
################################################################################


def read_head_file(repo_root: Path, relative_path: str) -> Optional[str]:
    """Read a file from git HEAD, or None if it does not exist in HEAD.

    Args:
        repo_root: Repository root directory.
        relative_path: Path relative to the repo root (POSIX-style).

    Returns:
        File text from HEAD, or None if missing.
    """
    result = subprocess.run(
        ["git", "show", f"HEAD:{relative_path}"],
        cwd=repo_root,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return None
    return result.stdout


def already_bumped_for_commit(
    head_meta: dict[str, Any],
    current_meta: dict[str, Any],
    commit_subject: str,
) -> bool:
    """Return True if current YAML already reflects a bump for this commit.

    Used after pre-commit rewrites the file and exits non-zero: the second commit attempt still differs from HEAD in the body, but version and the top revision row already match this commit subject.

    Args:
        head_meta: Validated metadata from HEAD.
        current_meta: Validated metadata from the working / staged file.
        commit_subject: First line of the commit message.

    Returns:
        True when a second bump should be skipped.
    """
    subject = commit_subject.strip()
    if not subject:
        return False

    try:
        head_version = parse_version_tuple(str(head_meta["version"]))
        current_version = parse_version_tuple(str(current_meta["version"]))
    except ValueError:
        return False

    if current_version <= head_version:
        return False

    history = current_meta.get("revision_history") or []
    if not history:
        return False

    top = history[0]
    return (
        str(top.get("description", "")).strip() == subject
        and str(top.get("version", "")).strip() == str(current_meta["version"]).strip()
    )


def classify_sop_change(
    repo_root: Path,
    sop_path: Path,
    current_text: str,
    commit_subject: Optional[str] = None,
) -> str:
    """Classify how a SOP Markdown file changed relative to HEAD.

    Args:
        repo_root: Repository root directory.
        sop_path: Path to the SOP Markdown file.
        current_text: Current file contents (working tree / staged).
        commit_subject: Commit subject used to detect an already-applied bump from a prior pre-commit run (optional).

    Returns:
        One of ``new_file``, ``substantive``, or ``metadata_only``.

    Raises:
        ValueError: If the current file YAML is invalid.
    """
    relative = sop_path.resolve().relative_to(repo_root.resolve()).as_posix()
    head_text = read_head_file(repo_root, relative)

    current_meta, current_body = split_front_matter(current_text)
    current_meta = validate_metadata(current_meta)

    if head_text is None:
        return "new_file"

    head_meta, head_body = split_front_matter(head_text)
    head_meta = validate_metadata(head_meta)

    if content_fingerprint(current_meta, current_body) == content_fingerprint(
        head_meta,
        head_body,
    ):
        return "metadata_only"

    if commit_subject and already_bumped_for_commit(
        head_meta,
        current_meta,
        commit_subject,
    ):
        return "metadata_only"

    return "substantive"


################################################################################
### File bump API
################################################################################


def bump_sop_file(
    input_file: Path,
    *,
    author: str,
    description: str,
    effective: Optional[date] = None,
    dry_run: bool = False,
    bump_version: bool = True,
) -> tuple[dict[str, Any], str]:
    """Bump metadata in a SOP Markdown file.

    Args:
        input_file: Path to the Markdown SOP.
        author: Revision author.
        description: Revision description.
        effective: Effective date (default: today).
        dry_run: When True, do not write the file.
        bump_version: When True, increment the minor version.

    Returns:
        Tuple of (new metadata, full file text that would be / was written).

    Raises:
        FileNotFoundError: If input_file does not exist.
        ValueError: If metadata is invalid.
    """
    if not input_file.exists():
        raise FileNotFoundError(f"Input file not found: {input_file}")

    text = input_file.read_text(encoding="utf-8")
    metadata, body = split_front_matter(text)
    metadata = validate_metadata(metadata)
    when = effective if effective is not None else date.today()
    updated = bump_sop_metadata(
        metadata,
        author=author,
        description=description,
        effective=when,
        bump_version=bump_version,
    )
    new_text = join_markdown(updated, body)
    if not dry_run:
        input_file.write_text(new_text, encoding="utf-8")
        logger.info(
            "Bumped %s to version %s (effective %s)",
            input_file,
            updated["version"],
            updated["effective_date"],
        )
    return updated, new_text


################################################################################
### Argument parsing and main
################################################################################


def parse_arguments() -> argparse.Namespace:
    """Parse command-line arguments.

    Returns:
        Parsed arguments namespace.
    """
    parser = argparse.ArgumentParser(
        description=(
            "Bump SOP Markdown YAML version, effective date, and revision history."
        ),
        epilog="For more information, see README.md",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    required = parser.add_argument_group("required arguments")
    required.add_argument(
        "--input-file",
        type=Path,
        required=True,
        metavar="FILE",
        help="Path to the Markdown SOP file",
    )
    required.add_argument(
        "--author",
        type=str,
        required=True,
        metavar="NAME",
        help="Revision author name",
    )
    required.add_argument(
        "--description",
        type=str,
        required=True,
        metavar="TEXT",
        help="Revision description (commit subject)",
    )
    parser.add_argument(
        "--date",
        type=str,
        default=None,
        metavar="ddMMMyyyy",
        help="Effective date override (default: today)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the updated file to stdout without writing",
    )
    parser.add_argument(
        "--no-bump-version",
        action="store_true",
        help="Update date/history without incrementing the version",
    )
    parser.add_argument(
        "--log-file",
        type=Path,
        default=DEFAULT_LOG_FILE,
        metavar="FILE",
        help="Path to log file (default: logs/bump_sop_metadata.log)",
    )
    parser.add_argument(
        "--log-level",
        type=str,
        choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
        default="INFO",
        help="Set logging level (default: INFO)",
    )
    return parser.parse_args()


def parse_date_argument(value: str) -> date:
    """Parse a ddMMMyyyy date argument.

    Args:
        value: Date string such as ``17JUL2026``.

    Returns:
        Parsed date.

    Raises:
        ValueError: If the string is not a valid ddMMMyyyy date.
    """
    match = re.fullmatch(r"(\d{2})([A-Za-z]{3})(\d{4})", value.strip())
    if match is None:
        raise ValueError(f"Date must look like ddMMMyyyy; got {value!r}")
    day = int(match.group(1))
    month_token = match.group(2).upper()
    year = int(match.group(3))
    if month_token not in MONTH_ABBREVIATIONS:
        raise ValueError(f"Unknown month abbreviation: {month_token}")
    month = MONTH_ABBREVIATIONS.index(month_token) + 1
    return date(year, month, day)


def main() -> None:
    """Main function."""
    args = parse_arguments()
    setup_logging(args.log_level, args.log_file)

    try:
        effective = (
            parse_date_argument(args.date) if args.date else date.today()
        )
        _updated, new_text = bump_sop_file(
            args.input_file,
            author=args.author,
            description=args.description,
            effective=effective,
            dry_run=args.dry_run,
            bump_version=not args.no_bump_version,
        )
        if args.dry_run:
            sys.stdout.write(new_text)
    except FileNotFoundError as e:
        logger.error("File not found: %s", e)
        sys.exit(3)
    except PermissionError as e:
        logger.error("Permission denied: %s", e)
        sys.exit(3)
    except (ValueError, TypeError) as e:
        logger.error("Invalid data: %s", e)
        sys.exit(4)
    except Exception as e:
        logger.exception("Unexpected error: %s", e)
        sys.exit(1)


if __name__ == "__main__":
    main()
