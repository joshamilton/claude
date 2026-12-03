---
title: "SOP Title"
sop_number: "SOP-XXX-000"
version: "1.0"
effective_date: "ddMMMyyyy"
owner: "Name"
revision_history:
  - version: "1.0"
    date: "ddMMMyyyy"
    author: "Name"
    description: "Initial version"
---

# Purpose

Describe the purpose of this SOP.

# Scope

Define to whom this SOP applies to what work it covers.

# Prerequisites

Describe all prerequisites required for carrying out the SOP.

# Definitions and Acronyms

Include definitions for all specialized words and acronyms.

# References & Cross-Referenced Documents

List related documents, external guidelines, and other SOPs.

# Procedure

Detail the step-by-step procedure. Use nested Markdown headings so Word Heading styles apply (Heading 2 under each level-1 section, Heading 3 under Heading 2, and so on). Use fenced code blocks for commands. Start the opening and closing fences at the left margin (do not indent them).

## First major step

### Sub-step detail

## Second major step

```
example-command --flag value
```

# Revision History

Revision history is stored in the YAML `revision_history` field above. Do not edit a table in this section by hand. When you render the SOP, `src/render_sop.py` builds the revision table from that YAML.

# Appendices

Add supplementary materials that support the SOP, or leave this section empty if none are needed.
