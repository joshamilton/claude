#!/usr/bin/env python
################################################################################
### pre_commit_sops.py
### [Contact block: see the nearest CLAUDE.md]
### Pre-commit: bump SOP metadata, render Word and PDF, and stage outputs.
### Intended as a prepare-commit-msg hook so the commit subject is available.
################################################################################

################################################################################
### Import packages
################################################################################

# Standard library imports (alphabetical order within group)
import argparse
import logging
import re
import subprocess
import sys
from datetime import date
from pathlib import Path
from typing import Optional

# Ensure src/ is importable when run as ``python src/pre_commit_sops.py``
sys.path.insert(0, str(Path(__file__).resolve().parent))

# Local imports (alphabetical order within group)
from bump_sop_metadata import (
    bump_sop_file,
    classify_sop_change,
    join_markdown,
    prepare_new_file_metadata,
    setup_logging,
    split_front_matter,
    validate_metadata,
)

################################################################################
### Constants and configuration
################################################################################

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_LOG_FILE = Path("logs") / f"{Path(__file__).stem}.log"
SOP_MD_PATTERN = re.compile(r"^sops/SOP-.*\.md$")
RENDER_SCRIPT = REPO_ROOT / "src" / "render_sop.py"
LOG_LEVELS = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]

################################################################################
### Logging
################################################################################

logger = logging.getLogger(__name__)


################################################################################
### Git helpers
################################################################################


def run_git(args: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    """Run a git command in the repository root.

    Args:
        args: Git arguments after ``git``.
        check: When True, raise on non-zero exit.

    Returns:
        Completed process with text output.

    Raises:
        RuntimeError: If check is True and git exits non-zero.
    """
    result = subprocess.run(
        ["git", *args],
        cwd=REPO_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    if check and result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise RuntimeError(f"git {' '.join(args)} failed: {detail}")
    return result


def staged_sop_markdown_files() -> list[Path]:
    """List staged SOP Markdown files under sops/.

    Returns:
        Absolute paths to staged ``sops/SOP-*.md`` files.
    """
    result = run_git(
        ["diff", "--cached", "--name-only", "--diff-filter=ACM"],
        check=True,
    )
    paths: list[Path] = []
    for line in result.stdout.splitlines():
        rel = line.strip()
        if not rel or not SOP_MD_PATTERN.match(rel):
            continue
        paths.append(REPO_ROOT / rel)
    return paths


def read_commit_subject(message_path: Optional[Path] = None) -> str:
    """Read the commit subject from the commit message file.

    Args:
        message_path: Path to the commit message file. Defaults to ``.git/COMMIT_EDITMSG``. Prefer calling this from a ``prepare-commit-msg`` hook so the file already contains the subject from ``git commit -m``.

    Returns:
        First non-empty, non-comment line of the commit message.

    Raises:
        ValueError: If no subject is available.
    """
    path = message_path or (REPO_ROOT / ".git" / "COMMIT_EDITMSG")
    if not path.exists():
        raise ValueError(
            "No commit message file found. Commit with "
            'git commit -m "subject" so the hook can read the subject.'
        )
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        return stripped
    raise ValueError(
        "Commit subject is empty. Use git commit -m \"subject\" "
        "so the hook can record the revision description."
    )


def read_git_author_name() -> str:
    """Resolve the git author name for revision history.

    Returns:
        Author display name.

    Raises:
        ValueError: If no author name can be resolved.
    """
    ident = run_git(["var", "GIT_AUTHOR_IDENT"], check=False)
    if ident.returncode == 0 and ident.stdout.strip():
        # Format: Name <email> timestamp timezone
        name = ident.stdout.split("<", 1)[0].strip()
        if name:
            return name

    configured = run_git(["config", "user.name"], check=False)
    if configured.returncode == 0 and configured.stdout.strip():
        return configured.stdout.strip()

    raise ValueError(
        "Could not determine git author name. Set user.name, for example: "
        "git config user.name \"Your Name\""
    )


def git_add(paths: list[Path]) -> None:
    """Stage paths with git add.

    Args:
        paths: Files to stage.
    """
    if not paths:
        return
    rels = [str(path.resolve().relative_to(REPO_ROOT.resolve())) for path in paths]
    run_git(["add", "--", *rels], check=True)


################################################################################
### Render helper
################################################################################


def render_sop_markdown(input_file: Path) -> tuple[Path, Path]:
    """Render a SOP Markdown file to Word and PDF via render_sop.py.

    Args:
        input_file: Path to the Markdown SOP.

    Returns:
        Tuple of (docx path, pdf path).

    Raises:
        RuntimeError: If rendering fails.
    """
    result = subprocess.run(
        [
            sys.executable,
            str(RENDER_SCRIPT),
            "--input-file",
            str(input_file),
        ],
        cwd=REPO_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise RuntimeError(
            f"render_sop.py failed for {input_file} "
            f"(exit {result.returncode}): {detail}"
        )
    return input_file.with_suffix(".docx"), input_file.with_suffix(".pdf")


def outputs_need_render(md_path: Path, docx_path: Path, pdf_path: Path) -> bool:
    """Return True if Word or PDF is missing or older than the Markdown.

    Args:
        md_path: Markdown SOP path.
        docx_path: Expected Word output path.
        pdf_path: Expected PDF output path.

    Returns:
        True when a render should run.
    """
    md_mtime = md_path.stat().st_mtime
    for path in (docx_path, pdf_path):
        if not path.exists():
            return True
        if path.stat().st_mtime < md_mtime:
            return True
    return False


################################################################################
### Per-file processing
################################################################################


def process_sop_file(
    sop_path: Path,
    *,
    author: str,
    description: str,
    today: date,
) -> bool:
    """Bump and/or render one staged SOP file.

    Args:
        sop_path: Path to the staged Markdown SOP.
        author: Git author name.
        description: Commit subject.
        today: Effective date for bumps.

    Returns:
        True if any file content was written or rendered (the caller should add the files to git again and normally exit with a non-zero status).
    """
    relative = sop_path.resolve().relative_to(REPO_ROOT.resolve()).as_posix()
    text = sop_path.read_text(encoding="utf-8")
    change_kind = classify_sop_change(
        REPO_ROOT,
        sop_path,
        text,
        commit_subject=description,
    )
    docx_path = sop_path.with_suffix(".docx")
    pdf_path = sop_path.with_suffix(".pdf")
    changed = False

    logger.info("SOP %s classified as %s", relative, change_kind)

    if change_kind == "substantive":
        bump_sop_file(
            sop_path,
            author=author,
            description=description,
            effective=today,
            dry_run=False,
            bump_version=True,
        )
        render_sop_markdown(sop_path)
        changed = True
        git_add([sop_path, docx_path, pdf_path])
        print(
            f"bumped and rendered {relative} -> "
            f"{docx_path.name}, {pdf_path.name}",
            file=sys.stderr,
        )
        return changed

    if change_kind == "new_file":
        metadata, body = split_front_matter(text)
        metadata = validate_metadata(metadata)
        updated = prepare_new_file_metadata(
            metadata,
            author=author,
            effective=today,
        )
        if updated != metadata:
            sop_path.write_text(join_markdown(updated, body), encoding="utf-8")
            changed = True
            logger.info("Updated placeholder metadata for new file %s", relative)
        if outputs_need_render(sop_path, docx_path, pdf_path) or changed:
            render_sop_markdown(sop_path)
            changed = True
        git_add([sop_path, docx_path, pdf_path])
        print(
            f"prepared and rendered new SOP {relative} "
            f"({docx_path.name}, {pdf_path.name})",
            file=sys.stderr,
        )
        return changed

    # metadata_only: do not bump; render if outputs missing/outdated
    if outputs_need_render(sop_path, docx_path, pdf_path):
        render_sop_markdown(sop_path)
        changed = True
        git_add([sop_path, docx_path, pdf_path])
        print(
            f"re-rendered {relative} (metadata-only change) -> "
            f"{docx_path.name}, {pdf_path.name}",
            file=sys.stderr,
        )
    else:
        git_add([sop_path, docx_path, pdf_path])
        print(f"no bump needed for {relative}", file=sys.stderr)
    return changed


################################################################################
### Argument parsing and main
################################################################################


def parse_arguments() -> argparse.Namespace:
    """Parse command-line arguments.

    Returns:
        Parsed arguments namespace.
    """
    parser = argparse.ArgumentParser(
        description="Git hook: bump SOP metadata, render Word and PDF files, and add them to the commit.",
        epilog="For more information, see README.md",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--log-file",
        type=Path,
        default=DEFAULT_LOG_FILE,
        metavar="FILE",
        help="Path to log file (default: logs/pre_commit_sops.log)",
    )
    parser.add_argument(
        "--log-level",
        type=str,
        choices=LOG_LEVELS,
        default="INFO",
        metavar="LEVEL",
        help="Logging level: DEBUG, INFO, WARNING, ERROR, CRITICAL (default: INFO)",
    )
    return parser.parse_args()


def main() -> None:
    """Main function for the pre-commit hook."""
    args = parse_arguments()
    setup_logging(args.log_level, args.log_file)

    try:
        if not (REPO_ROOT / ".git").exists():
            logger.error("Not a git repository: %s", REPO_ROOT)
            sys.exit(1)

        staged = staged_sop_markdown_files()
        if not staged:
            logger.info("No staged sops/SOP-*.md files; nothing to do")
            sys.exit(0)

        author = read_git_author_name()
        description = read_commit_subject()
        today = date.today()
        any_changed = False

        for sop_path in staged:
            if not sop_path.exists():
                logger.error("Staged SOP missing on disk: %s", sop_path)
                sys.exit(3)
            if process_sop_file(
                sop_path,
                author=author,
                description=description,
                today=today,
            ):
                any_changed = True

        # Git builds the commit from the index before this hook runs, so files staged here are not part of this attempt. Exit non-zero so git stops the attempt; the second attempt commits the staged files.
        sys.exit(1 if any_changed else 0)

    except FileNotFoundError as e:
        logger.error("File not found: %s", e)
        print(f"error: {e}", file=sys.stderr)
        sys.exit(3)
    except (ValueError, TypeError) as e:
        logger.error("Invalid data: %s", e)
        print(f"error: {e}", file=sys.stderr)
        sys.exit(4)
    except RuntimeError as e:
        logger.error("%s", e)
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        logger.exception("Unexpected error: %s", e)
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
