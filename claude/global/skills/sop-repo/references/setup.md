# SOP repository setup

Follow the "Setup procedure" in the `project-setup` skill and the layout in the `scripting` skill, with the values and extra steps below. The repository is a Python script project. Read the `python` skill for the code rules. Read "Voice and Style" and "Document Format" in the global `CLAUDE.md` for the writing standards.

## Values to ask the user for

Ask for each value that the user has not given. Do not guess.

1. The SOP number prefix, written as `SOP-<prefix>-NNN` (for example `SOP-<department code>-001`). The file name of each SOP is its number.

2. The header text of the Word file (for example `Standard Operating Procedure (SOP) for <department>`).

3. The default owner name for the SOPs.

## Steps

1. Run the "Setup procedure" in the `project-setup` skill with these values:

    - `[env-dir]` is `config`. Copy `assets/config/environment.yml` of this skill to `config/[project-name].yml`. It already holds the packages. Pin versions as "Environment yml" in the `project-setup` skill says.

    - Folders created now: `config/`, `src/`, `templates/`, `sops/`.

    - `.gitignore` entries: the Python entries from the `python` skill.

2. Copy the three scripts from `assets/src/` to `src/`. In each file header, replace the line `### [Contact block: see the nearest CLAUDE.md]` with the contact block, found by the rule under "Placeholders" in the `project-setup` skill, with `[YEAR]` and `[project-name]` filled in and each line starting with `### `.

3. Copy `assets/templates/sop-template.md` and `assets/templates/sop-reference.docx` to `templates/`. In `templates/sop-template.md`, replace `SOP-XXX-000` with `SOP-<prefix>-000`, and replace the owner and author `Name` with the default owner.

4. Copy `assets/pre-commit-config.yaml` to `.pre-commit-config.yaml`.

5. Create the README from `assets/readme-template-sop.md`, following "Creating a first README" in the `readme` skill. Replace `<prefix>` with the SOP prefix.

6. Create the environment (the `project-setup` procedure does this). Then install the hook inside the environment, once the user has run `git init` (do not run `git init` yourself): `mamba run -n [project-name] pre-commit install`.

7. Tell the user to open `templates/sop-reference.docx` in Word and change the header text to the value from "Values to ask the user for". The renderer replaces the footer fields (title, number, version, effective date) in every SOP, so the user does not edit those. Tell the user not to add space before or after to any style in that file: the gaps in an SOP come from its blank lines (see `references/workflow.md`).

## Checks before handing over

Run every command in the environment (`mamba run -n [project-name]`).

1. Compile each script: `python -m py_compile src/<script>.py`. Run `python src/render_sop.py --help`.

2. Make a test SOP: copy `templates/sop-template.md` to `sops/SOP-<prefix>-001.md`, set the title, add a code block, and add one image under `sops/images/SOP-<prefix>-001/`. Render it with `python src/render_sop.py --input-file sops/SOP-<prefix>-001.md`. Also add a table with one short column and one long column, a bullet list, and headings down to level 4, with blank lines as in the template. Convert the PDF to images (for example `pdftoppm -r 70 -png`) and look at them: the title table, header, footer, numbered headings (a number such as `1.10.` must not leave a gap), code block, image, table borders and column widths, list indent, gaps that match the blank lines, and revision table.

3. Check that a SOP number that differs from the file name exits with status 4, and that a missing input file exits with status 3.

4. In a scratch copy of the repository (not the user's repository), run `git init`, install the hook, and commit the test SOP twice, as `references/workflow.md` describes. Check that the second attempt commits the Markdown, Word, and PDF files, and that a later edit raises the version and adds a revision row.

5. Delete the test SOP, its outputs, and its image folder from the user's repository. Tell the user which placeholders remain.

## Word and file access

The PDF step needs Microsoft Word. Word asks the user once for permission to open each new folder that the script writes to. The PDF step waits, and then fails, until the user grants access. When you test in a scratch folder, tell the user before the first Word run, and use a folder the user can grant.
