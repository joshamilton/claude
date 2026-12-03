---
name: sop-repo
description: Use when the user asks to create a repository for Standard Operating Procedures (SOPs), for personal or client work. Deploys the scripts, templates, and git hook that turn Markdown SOPs into controlled Word and PDF files with a version, date, and revision history.
---

# SOP repository

This skill builds a repository in which each SOP is a Markdown file. A command renders it to a controlled Word file (`.docx`) and a PDF. A git hook bumps the version, the effective date, and the revision history at each commit. It has two reference files:

- `references/setup.md` - read this when creating a new SOP repository. It covers:

    - the values to ask the user for

    - the files to copy from `assets/`

    - the checks to run before handing the repository over, and the Word permissions the PDF step needs

- `references/workflow.md` - read this when a user writes, edits, commits, or renders an SOP. It covers:

    - the SOP file and its YAML fields

    - images and code blocks

    - how the git hook works and why a commit needs two attempts

    - rendering by hand, and its options and exit codes

The files in `assets/` are the working scripts and templates:

- `assets/src/render_sop.py`, `assets/src/bump_sop_metadata.py`, and `assets/src/pre_commit_sops.py`: the renderer, the version bump, and the hook entry point. They follow the `python` and `scripting` skills.

- `assets/templates/sop-template.md` and `assets/templates/sop-reference.docx`: the blank SOP and the Word styles, header, and footer.

- `assets/config/environment.yml`: the environment file, with `[project-name]` as the name.

- `assets/pre-commit-config.yaml`: the hook file. It is copied to `.pre-commit-config.yaml`.

- `assets/readme-template-sop.md`: the README template. It follows the `readme` skill.

The project layout, the environment yml rules, the `.gitignore`, and the contact block come from the `project-setup` skill and the `scripting` skill. Follow them, and use this skill for what is specific to SOPs.
