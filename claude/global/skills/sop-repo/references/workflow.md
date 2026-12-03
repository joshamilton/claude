# SOP workflow

How a user writes, edits, commits, and renders an SOP in a repository built from this skill. The generated README holds the same steps for the user.

## 1. The SOP file

An SOP is `sops/SOP-<prefix>-NNN.md`. It starts with YAML front matter:

- `title`, `sop_number`, `version`, `effective_date`, `owner`, and `revision_history` (a list of `version`, `date`, `author`, and `description`). All are required.

- `sop_number` must equal the file name without `.md`. The renderer exits with status 4 when they differ.

- Dates are written `ddMMMyyyy` with an uppercase month (for example `17JUL2026`). The placeholder `ddMMMyyyy` in a new SOP is replaced with today's date by the hook.

The body is the sections of `templates/sop-template.md`. Use nested Markdown headings: they become numbered Word headings. Put the opening and closing fences of a code block at the left margin. The Revision History section is built from the YAML, so do not edit it by hand.

Blank lines and layout:

1. Each blank line outside a code block becomes one empty line in the Word and PDF files (two blank lines give two). The styles in `templates/sop-reference.docx` add no space before or after a paragraph, so every gap comes from a blank line in the SOP.

2. A blank line between two list items is not shown, so a list stays together.

3. Headings from level 1 to level 6 are numbered. Body text, lists, code blocks, images, and tables under a heading are indented to the start of the heading text, so everything lines up with its heading. Headings 7 to 9 are not set up or tested.

4. Table borders come from the `Table` style in the reference file. The renderer sets the column widths: each column is as wide as its longest word needs, and the columns with more text share the rest. The title table at the top is not resized.

Save images under `sops/images/<sop number>/` and link them with paths that start at the repository root (`![<caption>](sops/images/<sop number>/image1.png)`). Run commands from the repository root.

## 2. Creating an SOP

1. Copy `templates/sop-template.md` to `sops/SOP-<prefix>-NNN.md` with the next free number.

2. Fill in the YAML and the sections.

3. Stage the file and commit (see "The git hook").

## 3. The git hook

The hook runs when a commit message is prepared, so it can read the subject of `git commit -m`. It works only when the repository environment is active (`mamba activate [project-name]`), because the hook entry runs `python`.

For each staged `sops/SOP-*.md`:

1. A changed existing SOP gets its minor version raised (`1.0` to `1.1`), its effective date set to today, and a new first row in `revision_history` (version, date, git author name, commit subject).

2. A new SOP keeps its version. A placeholder date is replaced with today.

3. The Word and PDF files are rendered next to the Markdown file.

4. The Markdown, Word, and PDF files are staged.

Git builds the commit from the index before the hook runs, so files staged by the hook are not in that attempt. The hook exits with status 1 to stop the attempt. Run the same command again: the second attempt commits all three files and does not bump again.

```bash
git add sops/SOP-<prefix>-NNN.md
git commit -m "<one-line subject>"
# First attempt stops with "Failed". This is expected.
git commit -m "<one-line subject>"
```

Rules:

1. Use a one-line subject with `-m`. The subject is the revision description.

2. Do not edit the SOP between the two attempts. An unstaged edit to a file that the hook rewrites makes the hook fail with "patch does not apply". Stage every edit before the first attempt.

3. A commit made outside the environment fails with a missing module error. Activate the environment and commit again.

## 4. Rendering by hand

```bash
python src/render_sop.py --input-file sops/SOP-<prefix>-NNN.md
```

Options: `--reference-doc`, `--output-dir`, `--log-file`, `--log-level`. Exit codes: 0 success, 1 unexpected error, 2 invalid arguments, 3 file not found or file error, 4 invalid input data.
