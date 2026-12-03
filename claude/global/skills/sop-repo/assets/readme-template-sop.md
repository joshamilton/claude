# [project-name]

[Contact block: see the nearest CLAUDE.md]

## Overview

Convert Standard Operating Procedures (SOPs) written in Markdown into controlled Word (`.docx`) and PDF documents.

Key features:

- Markdown under `sops/` is the source of truth for the content and the document control fields of each SOP.

- Figures live under `sops/images/<sop number>/` and are linked from the Markdown with paths that start at the repository root.

- Word output uses `templates/sop-reference.docx` for fonts, numbered headings, header, and footer.

- A git hook raises the version, sets the effective date, adds a revision history row, and renders the Word and PDF files at each commit.

Processing overview:

1. An SOP is a Markdown file with YAML front matter (title, number, version, effective date, owner, revision history) and the sections of the template.

2. The renderer builds Word-ready Markdown (title table, controlled-document note, revision table) and converts it with pandoc using the Word reference file.

3. The renderer adjusts the tables, footer fields, and indentation in the Word file, then converts it to PDF with Microsoft Word.

## Installation

### Setup mamba

```bash
curl -L -O "https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-$(uname)-$(uname -m).sh"
bash Miniforge3-$(uname)-$(uname -m).sh
```

PDF output needs Microsoft Word. Word asks for permission to open each new folder.

### Create the environment

```bash
mamba env create -f config/[project-name].yml
mamba activate [project-name]
pre-commit install
```

## Usage

Inputs:

- SOPs: `sops/SOP-<prefix>-NNN.md`

- Figures: `sops/images/<sop number>/`

- Word reference file: `templates/sop-reference.docx`

- Blank SOP: `templates/sop-template.md`

Steps:

1. Copy `templates/sop-template.md` to `sops/SOP-<prefix>-NNN.md`, with the next free number.

2. Fill in the YAML front matter and the sections. Save figures under `sops/images/<sop number>/` and link them with paths such as `sops/images/<sop number>/image1.png`.

3. Stage the SOP and commit with a one-line subject. The first attempt stops after the hook renders and stages the files. Run the same command again.

```bash
mamba activate [project-name]
git add sops/SOP-<prefix>-NNN.md
git commit -m "<one-line subject>"
git commit -m "<one-line subject>"
```

Do not edit the SOP between the two attempts. Stage every edit before the first attempt.

To render without a commit:

```bash
python src/render_sop.py --input-file sops/SOP-<prefix>-NNN.md
```

## Results

| Path | Role |
|------|------|
| `sops/SOP-*.md` | Source Markdown SOPs |
| `sops/SOP-*.docx` | Controlled Word SOPs |
| `sops/SOP-*.pdf` | PDF SOPs |
| `logs/` | Log files of the last run of each script |

## Detailed Usage

### The SOP file

- The YAML holds `title`, `sop_number`, `version`, `effective_date`, `owner`, and `revision_history` (`version`, `date`, `author`, `description`). `sop_number` must equal the file name without `.md`.

- Dates are written `ddMMMyyyy`, for example `17JUL2026`.

- Nested Markdown headings become numbered Word headings. Put the fences of code blocks at the left margin.

- Each blank line becomes one empty line in the Word and PDF files. Blank lines inside code blocks and between list items are not shown.

- The Revision History section is built from the YAML. Do not edit it by hand.

### The git hook

The hook runs when the commit message is prepared. For each staged `sops/SOP-*.md` it does the following:

1. For a changed existing SOP: raises the minor version (`1.0` to `1.1`), sets the effective date to today, and adds a revision history row (version, date, git author, commit subject).

2. For a new SOP: keeps the version, and replaces a placeholder date with today.

3. Renders the Word and PDF files and stages them with the Markdown file.

Git builds the commit before the hook runs, so the hook exits with status 1 to stop the first attempt. The second attempt commits all three files. An unstaged edit to a file that the hook rewrites makes the hook fail with "patch does not apply". A commit made outside the environment fails with a missing module error.

### src/render_sop.py

Options:

- `--input-file` - Markdown SOP to render (required).

- `--reference-doc` - Word reference file (default: `templates/sop-reference.docx`).

- `--output-dir` - folder for the `.docx` and `.pdf` files (default: `sops`).

- `--log-file` - log file (default: `logs/render_sop.log`).

- `--log-level` - `DEBUG`, `INFO`, `WARNING`, `ERROR`, or `CRITICAL` (default: `INFO`).

Exit codes: 0 success, 1 unexpected error, 2 invalid arguments, 3 file not found or file error, 4 invalid input data.

Run it from the repository root, so pandoc can find the images.

### src/bump_sop_metadata.py

Raises the version, sets the effective date, and adds a revision row in one SOP. The hook calls it. Options: `--input-file`, `--author`, `--description` (all required), `--date`, `--dry-run`, `--no-bump-version`, `--log-file`, and `--log-level`.

### src/pre_commit_sops.py

The git hook entry point. It bumps, renders, and adds the staged SOPs to the commit (see the commit steps above). Options: `--log-file` (default: `logs/pre_commit_sops.log`) and `--log-level` (default: `INFO`).

## Repo structure

```text
[project-name]/
|-- README.md
|-- .gitignore
|-- .pre-commit-config.yaml
|-- config/
|   `-- [project-name].yml
|-- src/
|   |-- render_sop.py
|   |-- bump_sop_metadata.py
|   `-- pre_commit_sops.py
|-- templates/
|   |-- sop-template.md
|   `-- sop-reference.docx
`-- sops/
    |-- SOP-<prefix>-NNN.md
    |-- SOP-<prefix>-NNN.docx
    |-- SOP-<prefix>-NNN.pdf
    `-- images/
        `-- SOP-<prefix>-NNN/
```

- `config/` - the conda environment file.

- `src/` - the renderer, the version bump, and the hook entry point.

- `templates/` - the blank SOP and the Word reference file.

- `sops/` - the Markdown SOPs, the generated Word and PDF files, and the figures.

- `.pre-commit-config.yaml` - the hook that bumps and renders staged SOPs.
