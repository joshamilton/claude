#!/usr/bin/env python
################################################################################
### render_sop.py
### [Contact block: see the nearest CLAUDE.md]
### Render a Markdown SOP to Word and PDF using the project reference doc.
################################################################################

################################################################################
### Import packages
################################################################################

# Standard library imports (alphabetical order within group)
import argparse
import logging
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Optional
from xml.sax.saxutils import escape as xml_escape

# Third-party imports (alphabetical order within group)
import yaml
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, Twips
from docx.text.paragraph import Paragraph
from docx2pdf import convert as docx2pdf_convert

################################################################################
### Constants and configuration
################################################################################

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REFERENCE_DOC = REPO_ROOT / "templates" / "sop-reference.docx"
DEFAULT_OUTPUT_DIR = REPO_ROOT / "sops"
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

CONTROLLED_DOCUMENT_NOTE = (
    "This document is controlled and maintained. Please refer to the Revision History section for updates and changes. To revise this SOP: (1) add a new row to the Revision History table; (2) bump the version number in the title table at the top of the document and in the footer; (3) update the effective date in the title table and in the footer so both match the new revision."
)

CUSTOM_PROP_FMTID = "{D5CDD505-2E9C-101B-9397-08002B2CF9AE}"
NS_CUSTOM = "http://schemas.openxmlformats.org/officeDocument/2006/custom-properties"
NS_VT = "http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"

# Title metadata table layout (twips; 1440 twips = 1 inch) Letter page 12240 wide with 1440 left/right margins -> 9360 content width.
TITLE_TABLE_CONTENT_WIDTH_TWIPS = 9360
TITLE_TABLE_LABEL_WIDTH_TWIPS = 2700
TITLE_TABLE_FONT_PT = 14

# Footer SOP Title display: long titles crowd Effective Date / Number / Version.
FOOTER_TITLE_MAX_CHARS = 35
FOOTER_TITLE_ELLIPSIS_SUFFIX = " ... "

# Left indent (twips) matching the heading text position set by the heading numbering in templates/sop-reference.docx (Heading 1 to Heading 6).
HEADING_TEXT_LEFT_INDENT_TWIPS = {
    1: 480,
    2: 900,
    3: 1440,
    4: 1980,
    5: 2520,
    6: 3060,
}

# Table column widths (twips). Rough width of one character: 12 pt Times New Roman text, and 10 pt Courier New text (Verbatim Char style).
TABLE_TEXT_CHAR_TWIPS = 100
TABLE_CODE_CHAR_TWIPS = 120
TABLE_CELL_PADDING_TWIPS = 236

# Pandoc lists: the text sits 360 twips right of its marker, and each deeper level moves 720 twips to the right.
LIST_HANGING_TWIPS = 360
LIST_LEVEL_STEP_TWIPS = 720
CODE_PARAGRAPH_STYLES = frozenset({"SourceCode", "Console"})
BODY_PARAGRAPH_STYLES = frozenset(
    {
        "Normal",
        "BodyText",
        "FirstParagraph",
        "Compact",
    }
)
HEADING_STYLE_LEVELS = {
    "Heading1": 1,
    "Heading2": 2,
    "Heading3": 3,
    "Heading4": 4,
    "Heading5": 5,
    "Heading6": 6,
}


################################################################################
### Logging configuration
################################################################################

logger = logging.getLogger(__name__)


def setup_logging(log_level: str = "INFO", log_file: Optional[Path] = None) -> None:
    """Configure logging for the script.

    Uses a minimal logging approach: errors, warnings, and important status messages go to the log file.

    Args:
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL).
        log_file: Path to log file, or None for stream-only logging. CLI utilities should pass ``args.log_file`` from argparse (default ``logs/<script>.log``) or an explicit ``--log-file`` override.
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
### Argument parsing
################################################################################


def parse_arguments() -> argparse.Namespace:
    """Parse command-line arguments.

    Returns:
        Parsed arguments namespace.
    """
    parser = argparse.ArgumentParser(
        description=(
            "Render a Markdown SOP under sops/ to Word (.docx) and PDF "
            "using templates/sop-reference.docx. PDF conversion uses "
            "docx2pdf and Microsoft Word."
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
        help="Path to the Markdown SOP file to render",
    )

    parser.add_argument(
        "--reference-doc",
        type=Path,
        default=DEFAULT_REFERENCE_DOC,
        metavar="FILE",
        help=(
            "Pandoc Word reference document "
            f"(default: {DEFAULT_REFERENCE_DOC})"
        ),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        metavar="DIR",
        help=(
            "Directory for the output .docx and .pdf files "
            f"(default: {DEFAULT_OUTPUT_DIR})"
        ),
    )
    parser.add_argument(
        "--log-file",
        type=Path,
        default=DEFAULT_LOG_FILE,
        metavar="FILE",
        help="Path to log file (default: logs/render_sop.log)",
    )
    parser.add_argument(
        "--log-level",
        type=str,
        choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
        default="INFO",
        help="Set logging level (default: INFO)",
    )

    return parser.parse_args()


################################################################################
### Markdown and YAML helpers
################################################################################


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


def escape_table_cell(value: str) -> str:
    """Escape a value for use in a Markdown pipe table cell.

    Args:
        value: Cell text.

    Returns:
        Escaped cell text safe for a pipe table.
    """
    return value.replace("|", "\\|").replace("\n", " ").strip()


def format_footer_title(title: str) -> str:
    """Truncate a long SOP title for footer display.

    Titles longer than ``FOOTER_TITLE_MAX_CHARS`` are cut to that length and followed by ``FOOTER_TITLE_ELLIPSIS_SUFFIX`` so the footer number/version line is not pushed aside. The full title remains in the title table.

    Args:
        title: Full SOP title from YAML.

    Returns:
        Title text safe to show in the Word footer.
    """
    cleaned = title.strip()
    if len(cleaned) <= FOOTER_TITLE_MAX_CHARS:
        return cleaned
    return f"{cleaned[:FOOTER_TITLE_MAX_CHARS]}{FOOTER_TITLE_ELLIPSIS_SUFFIX}"


def build_title_table(metadata: dict[str, Any]) -> str:
    """Build a Markdown title metadata table from YAML fields.

    The first data row is used as the pandoc table header syntax (required by pipe tables). A later step removes Word header-row formatting so the block does not show a Field/Value header.

    Args:
        metadata: Validated SOP metadata.

    Returns:
        Markdown pipe table for the SOP title block.
    """
    rows = [
        ("SOP Title:", metadata["title"]),
        ("SOP Number:", metadata["sop_number"]),
        ("Version:", metadata["version"]),
        ("Effective Date:", metadata["effective_date"]),
    ]
    # First row satisfies pandoc's pipe-table header requirement.
    lines = [
        f"| {escape_table_cell(rows[0][0])} | {escape_table_cell(rows[0][1])} |",
        "| --- | --- |",
    ]
    for label, value in rows[1:]:
        lines.append(
            f"| {escape_table_cell(label)} | {escape_table_cell(value)} |"
        )
    return "\n".join(lines)


def build_revision_table(revision_history: list[dict[str, str]]) -> str:
    """Build a Markdown revision-history table from YAML.

    Args:
        revision_history: List of revision row dicts.

    Returns:
        Markdown pipe table for the Revision History section.
    """
    lines = [
        "| Version | Date | Author | Description of Change |",
        "| --- | --- | --- | --- |",
    ]
    for row in revision_history:
        lines.append(
            "| "
            + " | ".join(
                escape_table_cell(row[key]) for key in REVISION_ROW_KEYS
            )
            + " |"
        )
    return "\n".join(lines)


def replace_revision_history_section(body: str, revision_table: str) -> str:
    """Replace the Revision History section body with a generated table.

    Args:
        body: Markdown body without YAML front matter.
        revision_table: Markdown table to insert under Revision History.

    Returns:
        Body with the Revision History section content replaced.
    """
    pattern = re.compile(
        r"(^# Revision History[ \t]*\n)(.*?)(?=^# |\Z)",
        flags=re.MULTILINE | re.DOTALL,
    )
    replacement = rf"\1\n{revision_table}\n\n"
    if pattern.search(body) is None:
        return (
            body.rstrip()
            + "\n\n# Revision History\n\n"
            + revision_table
            + "\n"
        )
    return pattern.sub(replacement, body, count=1)


FENCE_PATTERN = re.compile(r"^ {0,3}(`{3,}|~{3,})")
LIST_ITEM_PATTERN = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s")


def blank_lines_to_empty_paragraphs(body: str) -> str:
    """Turn each blank line in the Markdown body into one empty line in Word.

    Pandoc reads a blank line as the end of a paragraph and writes no empty paragraph, so the gaps the author typed would not show in Word. Each blank line outside a fenced code block becomes a paragraph that holds only ``&nbsp;``. A blank line between two list items is kept as it is, so the list stays one list.

    Args:
        body: Markdown body without YAML front matter.

    Returns:
        Markdown body in which every blank line is an empty paragraph.
    """
    lines = body.split("\n")
    output: list[str] = []
    fence: Optional[str] = None
    index = 0

    while index < len(lines):
        line = lines[index]

        match = FENCE_PATTERN.match(line)
        if fence is None and match:
            fence = match.group(1)
        elif fence is not None and match and match.group(1).startswith(fence[0]):
            if len(match.group(1)) >= len(fence) and line.strip() == match.group(1):
                fence = None

        if fence is not None or line.strip() != "":
            output.append(line)
            index += 1
            continue

        # A run of blank lines outside a code block.
        end = index
        while end < len(lines) and lines[end].strip() == "":
            end += 1
        previous_line = output[-1] if output else ""
        next_line = lines[end] if end < len(lines) else ""
        between_list_items = bool(
            LIST_ITEM_PATTERN.match(previous_line)
            and LIST_ITEM_PATTERN.match(next_line)
        )
        if between_list_items or not output or end == len(lines):
            output.extend([""] * (end - index))
        else:
            output.append("")
            for _ in range(end - index):
                output.extend(["&nbsp;", ""])
        index = end

    return "\n".join(output)


def ensure_blank_line_before_level1_headings(body: str) -> str:
    """Ensure a blank line appears before each level-1 Markdown heading.

    Pandoc needs a blank line before a heading. The line added here is a plain blank line, not an empty paragraph.

    Args:
        body: Markdown body text.

    Returns:
        Body with a blank line before each ``# `` heading.
    """
    return re.sub(r"([^\n])\n(# [^#\n])", r"\1\n\n\2", body)


def build_pandoc_markdown(metadata: dict[str, Any], body: str) -> str:
    """Build the Markdown stream passed to pandoc.

    Adds the title metadata table and controlled-document note at the top (with an empty line before and after the note), replaces the Revision History section with a table built from YAML, and turns each blank line of the body into an empty line in Word.

    Args:
        metadata: Validated SOP metadata.
        body: Markdown body without YAML front matter.

    Returns:
        Complete Markdown text for pandoc.
    """
    title_table = build_title_table(metadata)
    revision_table = build_revision_table(metadata["revision_history"])
    body_with_history = replace_revision_history_section(body, revision_table)
    body_with_history = blank_lines_to_empty_paragraphs(body_with_history.strip())
    body_with_history = ensure_blank_line_before_level1_headings(body_with_history)
    return (
        f"{title_table}\n\n"
        "&nbsp;\n\n"
        f"{CONTROLLED_DOCUMENT_NOTE}\n\n"
        "&nbsp;\n\n"
        f"{body_with_history}\n"
    )


################################################################################
### Pandoc and Word file changes
################################################################################


def run_pandoc(
    markdown_text: str,
    output_path: Path,
    reference_doc: Path,
) -> None:
    """Run pandoc to convert Markdown to a Word document.

    Args:
        markdown_text: Markdown content to convert.
        output_path: Destination .docx path.
        reference_doc: Pandoc Word reference document.

    Raises:
        FileNotFoundError: If the pandoc executable is not found.
        RuntimeError: If pandoc exits with a non-zero status.
    """
    pandoc = shutil.which("pandoc")
    if pandoc is None:
        raise FileNotFoundError(
            "pandoc was not found on PATH; activate the project environment"
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        suffix=".md",
        delete=False,
    ) as tmp:
        tmp.write(markdown_text)
        tmp_path = Path(tmp.name)

    try:
        result = subprocess.run(
            [
                pandoc,
                str(tmp_path),
                "-o",
                str(output_path),
                f"--reference-doc={reference_doc}",
            ],
            check=False,
            capture_output=True,
            text=True,
        )
    finally:
        tmp_path.unlink(missing_ok=True)

    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise RuntimeError(
            f"pandoc failed with exit code {result.returncode}: {detail}"
        )


def build_custom_properties_xml(metadata: dict[str, Any]) -> bytes:
    """Build docProps/custom.xml for SOP Word custom properties.

    Args:
        metadata: Validated SOP metadata.

    Returns:
        UTF-8 XML bytes for custom.xml.
    """
    values = [
        ("SOP Title", format_footer_title(metadata["title"])),
        ("SOP Number", metadata["sop_number"]),
        ("SOP Version", metadata["version"]),
        ("SOP Effective Date", metadata["effective_date"]),
        ("SOP Owner", metadata["owner"]),
    ]

    property_blocks: list[str] = []
    for index, (name, value) in enumerate(values, start=2):
        property_blocks.append(
            "<property "
            f'fmtid="{CUSTOM_PROP_FMTID}" '
            f'pid="{index}" '
            f'name="{xml_escape(name)}">'
            f"<vt:lpwstr>{xml_escape(value)}</vt:lpwstr>"
            "</property>"
        )

    xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Properties xmlns="{NS_CUSTOM}" xmlns:vt="{NS_VT}">'
        + "".join(property_blocks)
        + "</Properties>"
    )
    return xml.encode("utf-8")


def update_footer_field_results(
    footer_xml: bytes,
    metadata: dict[str, Any],
) -> bytes:
    """Update cached DOCPROPERTY field results in a footer part.

    Handles both ``w:fldSimple`` fields and complex fields (begin / instrText / separate / end). Uses text replacement so OOXML namespaces are preserved.

    Args:
        footer_xml: Raw footer XML bytes.
        metadata: Validated SOP metadata.

    Returns:
        Updated footer XML bytes.
    """
    text = footer_xml.decode("utf-8")
    mapping = {
        "SOP Title": format_footer_title(metadata["title"]),
        "SOP Number": metadata["sop_number"],
        "SOP Version": metadata["version"],
        "SOP Effective Date": metadata["effective_date"],
    }

    for prop_name, value in mapping.items():
        safe_value = xml_escape(value)
        updated = False

        simple_pattern = re.compile(
            rf'(<w:fldSimple\b[^>]*\bw:instr=" DOCPROPERTY &quot;'
            rf"{re.escape(prop_name)}"
            rf'&quot;[^"]*"[^>]*>)(.*?)(</w:fldSimple>)',
            flags=re.DOTALL,
        )
        text, simple_count = simple_pattern.subn(
            rf"\1<w:r><w:t>{safe_value}</w:t></w:r>\3",
            text,
        )
        if simple_count:
            updated = True

        # Complex field: replace cached result between "separate" and "end".
        complex_pattern = re.compile(
            rf'(<w:instrText[^>]*>\s*DOCPROPERTY "{re.escape(prop_name)}"'
            rf'[^<]*</w:instrText></w:r>'
            rf'<w:r[^>]*>\s*<w:fldChar\b[^>]*w:fldCharType="separate"[^/]*/>'
            rf"\s*</w:r>)"
            rf"(.*?)"
            rf'(<w:r[^>]*>\s*<w:fldChar\b[^>]*w:fldCharType="end"[^/]*/>'
            rf"\s*</w:r>)",
            flags=re.DOTALL,
        )
        text, complex_count = complex_pattern.subn(
            rf"\1<w:r><w:t>{safe_value}</w:t></w:r>\3",
            text,
        )
        if complex_count:
            updated = True

        if not updated:
            # Some footers (first page, even pages) hold no fields.
            logger.debug(
                "No footer DOCPROPERTY field found for %s",
                prop_name,
            )

    return text.encode("utf-8")


def demote_first_table_header_row(document_xml: bytes) -> bytes:
    """Remove header-row marking from the first table in document.xml.

    Pandoc pipe tables require a header row in Markdown. For the SOP title block, that first row is real metadata (SOP Title), not a Field/Value label row, so Word header formatting is cleared.

    Args:
        document_xml: Raw word/document.xml bytes.

    Returns:
        Updated document.xml bytes.
    """
    text = document_xml.decode("utf-8")
    table_match = re.search(r"<w:tbl\b[\s\S]*?</w:tbl>", text)
    if table_match is None:
        return document_xml

    table = table_match.group(0)
    row_match = re.search(r"<w:tr\b[\s\S]*?</w:tr>", table)
    if row_match is None:
        return document_xml

    first_row = row_match.group(0)
    cleaned_row = re.sub(r"<w:tblHeader\s*/>", "", first_row)
    cleaned_row = re.sub(r"<w:tblHeader[^>]*/>", "", cleaned_row)
    cleaned_row = re.sub(
        r"<w:tblHeader[^>]*>[\s\S]*?</w:tblHeader>",
        "",
        cleaned_row,
    )
    if cleaned_row == first_row:
        return document_xml

    cleaned_table = (
        table[: row_match.start()] + cleaned_row + table[row_match.end() :]
    )
    updated = (
        text[: table_match.start()]
        + cleaned_table
        + text[table_match.end() :]
    )
    return updated.encode("utf-8")


def _set_table_width_pct(table_element: OxmlElement, pct_fiftieths: int) -> None:
    """Set a table width as a percent of the page content width.

    Args:
        table_element: The ``w:tbl`` element.
        pct_fiftieths: Width in fiftieths of a percent (5000 = 100%).
    """
    tbl_pr = table_element.tblPr
    if tbl_pr is None:
        tbl_pr = OxmlElement("w:tblPr")
        table_element.insert(0, tbl_pr)

    tbl_w = tbl_pr.find(qn("w:tblW"))
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    tbl_w.set(qn("w:type"), "pct")
    tbl_w.set(qn("w:w"), str(pct_fiftieths))


def _set_table_column_widths(
    table_element: OxmlElement,
    widths_twips: list[int],
) -> None:
    """Set explicit column widths on a table grid and cells.

    Args:
        table_element: The ``w:tbl`` element.
        widths_twips: Column widths in twips.
    """
    tbl_grid = table_element.tblGrid
    if tbl_grid is None:
        tbl_grid = OxmlElement("w:tblGrid")
        table_element.insert(1, tbl_grid)
    for child in list(tbl_grid):
        tbl_grid.remove(child)
    for width in widths_twips:
        grid_col = OxmlElement("w:gridCol")
        grid_col.set(qn("w:w"), str(width))
        tbl_grid.append(grid_col)

    for row in table_element.tr_lst:
        cells = row.tc_lst
        for cell, width in zip(cells, widths_twips):
            tc_pr = cell.tcPr
            if tc_pr is None:
                tc_pr = OxmlElement("w:tcPr")
                cell.insert(0, tc_pr)
            tc_w = tc_pr.find(qn("w:tcW"))
            if tc_w is None:
                tc_w = OxmlElement("w:tcW")
                tc_pr.append(tc_w)
            tc_w.set(qn("w:type"), "dxa")
            tc_w.set(qn("w:w"), str(width))


def style_title_metadata_table(docx_path: Path) -> None:
    """Format tables and align body, code, and figures in the Word file.

    Args:
        docx_path: Path to the generated .docx file.

    Raises:
        FileNotFoundError: If docx_path does not exist.
        ValueError: If the document has no tables.
    """
    if not docx_path.exists():
        raise FileNotFoundError(f"Word file not found: {docx_path}")

    document = Document(str(docx_path))
    if not document.tables:
        raise ValueError(f"No tables found in {docx_path}")

    _style_title_table(document)
    _align_body_with_parent_headings(document)

    document.save(str(docx_path))
    logger.info(
        "Styled tables and aligned body, code, and figures in %s",
        docx_path,
    )


def _style_title_table(document: Document) -> None:
    """Apply font, width, and spacing to the first (title metadata) table.

    Args:
        document: Open python-docx Document.
    """
    table = document.tables[0]
    tbl = table._tbl

    _set_table_width_pct(tbl, 5000)
    label_width = TITLE_TABLE_LABEL_WIDTH_TWIPS
    value_width = TITLE_TABLE_CONTENT_WIDTH_TWIPS - label_width
    _set_table_column_widths(tbl, [label_width, value_width])

    for row in table.rows:
        for idx, cell in enumerate(row.cells):
            cell.width = Twips(label_width if idx == 0 else value_width)
            for paragraph in cell.paragraphs:
                for run in paragraph.runs:
                    run.font.size = Pt(TITLE_TABLE_FONT_PT)
                    run.font.name = "Times New Roman"


def _set_paragraph_left_indent(paragraph: Paragraph, left_twips: int) -> None:
    """Set a paragraph's left indent in twips.

    Args:
        paragraph: python-docx Paragraph to update.
        left_twips: Left indent in twips.
    """
    p_pr = paragraph._p.get_or_add_pPr()
    ind = p_pr.find(qn("w:ind"))
    if ind is None:
        ind = OxmlElement("w:ind")
        p_pr.append(ind)
    ind.set(qn("w:left"), str(left_twips))
    # Clear hanging/first-line so code lines up with heading text.
    if qn("w:hanging") in ind.attrib:
        del ind.attrib[qn("w:hanging")]
    if qn("w:firstLine") in ind.attrib:
        del ind.attrib[qn("w:firstLine")]


def _paragraph_has_image(paragraph: Paragraph) -> bool:
    """Return True if the paragraph contains a drawing or VML picture.

    Args:
        paragraph: python-docx Paragraph to inspect.

    Returns:
        True when the paragraph XML includes ``w:drawing`` or ``w:pict``.
    """
    element = paragraph._p
    return (
        element.find(".//" + qn("w:drawing")) is not None
        or element.find(".//" + qn("w:pict")) is not None
    )


def _table_column_widths(table_element: OxmlElement, total_twips: int) -> list[int]:
    """Choose the column widths of a table from the text in its cells.

    Each column gets at least the width of its longest word. Columns that hold more text than that share the remaining width, so short columns (for example Role or Version) stay narrow.

    Args:
        table_element: The ``w:tbl`` element.
        total_twips: Width that the whole table may use, in twips.

    Returns:
        One width per column, in twips, that adds up to ``total_twips``.
    """
    column_count = len(table_element.tblGrid.findall(qn("w:gridCol")))
    longest_word = [0] * column_count
    longest_text = [0] * column_count

    for row in table_element.tr_lst:
        for index, cell in enumerate(row.tc_lst[:column_count]):
            # One (character, width) pair for each character in the cell.
            characters: list[tuple[str, int]] = []
            for run in cell.iter(qn("w:r")):
                run_style = run.find(f"{qn('w:rPr')}/{qn('w:rStyle')}")
                is_code = (
                    run_style is not None
                    and run_style.get(qn("w:val")) == "VerbatimChar"
                )
                width = (
                    TABLE_CODE_CHAR_TWIPS if is_code else TABLE_TEXT_CHAR_TWIPS
                )
                for text in run.iter(qn("w:t")):
                    characters.extend((char, width) for char in text.text or "")

            word_width = 0
            for char, width in characters:
                word_width = 0 if char.isspace() else word_width + width
                longest_word[index] = max(longest_word[index], word_width)
            longest_text[index] = max(
                longest_text[index], sum(width for _, width in characters)
            )

    padding = TABLE_CELL_PADDING_TWIPS
    minimum = [word + padding for word in longest_word]
    wanted = [
        max(text + padding, low) for text, low in zip(longest_text, minimum)
    ]

    if sum(wanted) <= total_twips:
        widths = [w * total_twips / sum(wanted) for w in wanted]
    elif sum(minimum) >= total_twips:
        widths = [m * total_twips / sum(minimum) for m in minimum]
    else:
        spare = total_twips - sum(minimum)
        extra = [w - m for w, m in zip(wanted, minimum)]
        widths = [m + spare * e / sum(extra) for m, e in zip(minimum, extra)]

    result = [int(width) for width in widths]
    result[-1] += total_twips - sum(result)
    return result


def _indent_and_fit_table(table_element: OxmlElement, indent_twips: int) -> None:
    """Indent a table and size its columns to the text in its cells.

    Args:
        table_element: The ``w:tbl`` element.
        indent_twips: Left indent in twips (the parent heading text position).
    """
    total = TITLE_TABLE_CONTENT_WIDTH_TWIPS - indent_twips

    tbl_pr = table_element.tblPr
    tbl_w = tbl_pr.find(qn("w:tblW"))
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    tbl_w.set(qn("w:type"), "dxa")
    tbl_w.set(qn("w:w"), str(total))

    # Schema order inside w:tblPr: tblStyle, tblW, tblInd, tblLayout, tblLook.
    tbl_ind = tbl_pr.find(qn("w:tblInd"))
    if tbl_ind is None:
        tbl_ind = OxmlElement("w:tblInd")
        tbl_w.addnext(tbl_ind)
    tbl_ind.set(qn("w:type"), "dxa")
    tbl_ind.set(qn("w:w"), str(indent_twips))

    tbl_layout = tbl_pr.find(qn("w:tblLayout"))
    if tbl_layout is None:
        tbl_layout = OxmlElement("w:tblLayout")
        tbl_ind.addnext(tbl_layout)
    tbl_layout.set(qn("w:type"), "fixed")

    _set_table_column_widths(table_element, _table_column_widths(table_element, total))


def _align_body_with_parent_headings(document: Document) -> None:
    """Indent body, list, code, image, and table blocks to the parent heading text.

    Numbered Heading styles use a left indent from the outline list. Pandoc places the text, lists, code blocks, figures, and tables that follow a heading at the left margin. This moves each of them to the heading text position, so everything under a heading lines up with it. A list marker sits at that position and its text one step to the right. Table columns are sized to their text. The title table at the top is not moved.

    Args:
        document: Open python-docx Document.
    """
    title_table = document.tables[0]._tbl
    current_level: Optional[int] = None
    indented_images = 0

    for element in document.element.body.iterchildren():
        left = HEADING_TEXT_LEFT_INDENT_TWIPS.get(current_level, 360)

        if element.tag == qn("w:tbl"):
            if element is not title_table:
                _indent_and_fit_table(element, left)
            continue
        if element.tag != qn("w:p"):
            continue

        paragraph = Paragraph(element, document)
        p_pr = element.pPr

        style_id = None
        if p_pr is not None and p_pr.pStyle is not None:
            style_id = p_pr.pStyle.val

        if style_id in HEADING_STYLE_LEVELS:
            current_level = HEADING_STYLE_LEVELS[style_id]
            continue

        if current_level is None:
            continue

        style_name = paragraph.style.name if paragraph.style is not None else ""
        is_code = style_id in CODE_PARAGRAPH_STYLES or style_name in {
            "Source Code",
            "Console",
        }
        is_body = (
            style_id in BODY_PARAGRAPH_STYLES
            or style_id is None
            or style_name in {"Normal", "Body Text", "First Paragraph"}
        )
        is_image = _paragraph_has_image(paragraph)
        if not (is_code or is_body or is_image):
            continue

        num_pr = p_pr.numPr if p_pr is not None else None
        if num_pr is not None:
            level = num_pr.ilvl.val if num_pr.ilvl is not None else 0
            _set_paragraph_left_indent(
                paragraph,
                left + level * LIST_LEVEL_STEP_TWIPS + LIST_HANGING_TWIPS,
            )
            element.pPr.find(qn("w:ind")).set(
                qn("w:hanging"), str(LIST_HANGING_TWIPS)
            )
            continue

        _set_paragraph_left_indent(paragraph, left)
        if is_image:
            # Keep figures left-aligned with parent text (not centered).
            paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
            indented_images += 1

    if indented_images:
        logger.info(
            "Left-aligned %s image paragraph(s) with parent heading text",
            indented_images,
        )


def set_word_custom_properties(
    docx_path: Path,
    metadata: dict[str, Any],
) -> None:
    """Write SOP custom properties and refresh footer field display text.

    Pandoc may leave docProps/custom.xml empty even when using a reference document. This step writes the five SOP properties and updates footer field result text so Word shows current values.

    Args:
        docx_path: Path to the generated .docx file.
        metadata: Validated SOP metadata.

    Raises:
        FileNotFoundError: If docx_path does not exist.
        ValueError: If the .docx package is missing expected parts.
    """
    if not docx_path.exists():
        raise FileNotFoundError(f"Word file not found: {docx_path}")

    custom_xml = build_custom_properties_xml(metadata)

    with zipfile.ZipFile(docx_path, "r") as zin:
        namelist = zin.namelist()
        if "docProps/custom.xml" not in namelist:
            raise ValueError(
                f"{docx_path} is missing docProps/custom.xml; "
                "check templates/sop-reference.docx"
            )
        parts: dict[str, bytes] = {
            name: zin.read(name) for name in namelist if not name.endswith("/")
        }

    parts["docProps/custom.xml"] = custom_xml
    if "word/document.xml" in parts:
        parts["word/document.xml"] = demote_first_table_header_row(
            parts["word/document.xml"]
        )

    for name in list(parts):
        if re.fullmatch(r"word/footer\d+\.xml", name):
            parts[name] = update_footer_field_results(parts[name], metadata)

    tmp_path = docx_path.with_suffix(".docx.tmp")
    with zipfile.ZipFile(docx_path, "r") as zin:
        infos = zin.infolist()

    with zipfile.ZipFile(tmp_path, "w") as zout:
        for info in infos:
            if info.is_dir():
                zout.writestr(info, b"")
                continue
            data = parts.get(info.filename)
            if data is None:
                continue
            new_info = zipfile.ZipInfo(
                filename=info.filename,
                date_time=info.date_time,
            )
            new_info.compress_type = info.compress_type
            new_info.external_attr = info.external_attr
            new_info.create_system = info.create_system
            zout.writestr(new_info, data)

    tmp_path.replace(docx_path)


################################################################################
### Rendering
################################################################################


def convert_docx_to_pdf(docx_path: Path, pdf_path: Path) -> Path:
    """Convert a Word SOP to PDF using docx2pdf and Microsoft Word.

    Args:
        docx_path: Path to the finished .docx file.
        pdf_path: Destination .pdf path.

    Returns:
        Path to the written .pdf file.

    Raises:
        FileNotFoundError: If docx_path does not exist.
        RuntimeError: If Word or docx2pdf fails, or the PDF is not written.
    """
    if not docx_path.exists():
        raise FileNotFoundError(f"Word file not found: {docx_path}")

    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    if pdf_path.exists():
        pdf_path.unlink()

    try:
        docx2pdf_convert(str(docx_path), str(pdf_path))
    except Exception as e:
        raise RuntimeError(
            "PDF conversion failed. Install Microsoft Word and grant Word access to the folder. "
            f"Underlying error: {e}"
        ) from e

    if not pdf_path.exists() or pdf_path.stat().st_size == 0:
        raise RuntimeError(
            f"PDF was not written to {pdf_path}. Confirm Microsoft Word is "
            "installed and that it has access to the folder."
        )

    return pdf_path


def render_sop(
    input_file: Path,
    reference_doc: Path,
    output_dir: Path,
) -> Path:
    """Render one Markdown SOP to a Word document and PDF.

    Args:
        input_file: Path to the Markdown SOP file.
        reference_doc: Path to the pandoc Word reference document.
        output_dir: Directory where the .docx and .pdf files will be written.

    Returns:
        Path to the written .docx file.

    Raises:
        FileNotFoundError: If input_file, reference_doc, or pandoc is missing.
        ValueError: If the Markdown or YAML is invalid.
        RuntimeError: If pandoc or PDF conversion fails.
        PermissionError: If a file cannot be read or written.
    """
    if not input_file.exists():
        raise FileNotFoundError(f"Input file not found: {input_file}")
    if input_file.suffix.lower() != ".md":
        raise ValueError(f"Input file must be a Markdown (.md) file: {input_file}")
    if not reference_doc.exists():
        raise FileNotFoundError(f"Reference document not found: {reference_doc}")

    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{input_file.stem}.docx"
    pdf_path = output_dir / f"{input_file.stem}.pdf"

    text = input_file.read_text(encoding="utf-8")
    metadata, body = split_front_matter(text)
    metadata = validate_metadata(metadata)
    if metadata["sop_number"] != input_file.stem:
        raise ValueError(
            f"YAML sop_number '{metadata['sop_number']}' does not "
            f"match the file name '{input_file.stem}'"
        )
    logger.info(
        "Parsed %s (%s version %s)",
        metadata["sop_number"],
        metadata["title"],
        metadata["version"],
    )

    pandoc_markdown = build_pandoc_markdown(metadata, body)

    run_pandoc(pandoc_markdown, output_path, reference_doc)
    logger.info("pandoc wrote %s", output_path)

    style_title_metadata_table(output_path)
    set_word_custom_properties(output_path, metadata)
    logger.info("Updated title table and custom properties in %s", output_path)

    convert_docx_to_pdf(output_path, pdf_path)
    logger.info("Wrote PDF %s", pdf_path)

    return output_path


################################################################################
### Main function
################################################################################


def main() -> None:
    """Main function."""
    args = parse_arguments()
    setup_logging(args.log_level, args.log_file)

    try:
        output_path = render_sop(
            input_file=args.input_file,
            reference_doc=args.reference_doc,
            output_dir=args.output_dir,
        )
        pdf_path = output_path.with_suffix(".pdf")
        logger.info("Wrote %s", output_path)
        logger.info("Wrote %s", pdf_path)
    except FileNotFoundError as e:
        logger.error("File not found: %s", e)
        sys.exit(3)
    except PermissionError as e:
        logger.error("Permission denied: %s", e)
        sys.exit(3)
    except (ValueError, TypeError) as e:
        logger.error("Invalid data: %s", e)
        sys.exit(4)
    except RuntimeError as e:
        logger.error("%s", e)
        sys.exit(1)
    except Exception as e:
        logger.exception("Unexpected error: %s", e)
        sys.exit(1)


if __name__ == "__main__":
    main()
