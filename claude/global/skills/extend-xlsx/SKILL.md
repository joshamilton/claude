---
name: extend-xlsx
description: Use when creating, editing, or reviewing an Excel workbook (.xlsx) for personal or client work, including building one with openpyxl, adding formulas or sheets, or adding a native Excel chart. Extends the Anthropic `xlsx` skill.
---

# Excel workbooks and charts

This skill extends the guidance in the Anthropic skill named `xlsx`. Use that skill for how to read, write, and recalculate a workbook. Use this skill for how the workbook looks and how its formulas and charts are built. Where the two disagree, this skill wins. Less formatting is better.

It has three reference files:

- `references/data-and-formulas.md`: read this before creating or changing a workbook that holds data or calculations. It covers how to structure the raw and calculation tabs, and the formula rules.

- `references/workflow.md`: read this when writing, recalculating, or checking a workbook. It covers how to write the file, recalculate it in Excel, and check the numbers before reporting.

- `references/openpyxl-charts.md`: read this before writing any chart code. It covers the choice between a template and building from scratch, the template workflow, and how to check a chart you cannot see.

This skill assumes the global standing instructions (`~/.claude/CLAUDE.md`) are in effect, in particular "Run the script yourself first" and the rules about verifying instead of asserting.

## 1. Sheet setup

1. Start the data in cell A1. Do not write the sheet name inside the sheet.

2. Do not put notes, descriptions, or section comments in cells. Do not add a Notes tab or cell comments. A label says what a cell holds.

3. Do not freeze panes.

4. Do not define named ranges, and do not use Excel Tables or filters.

5. Refer to a single fixed cell by address, for example `'<sheet name>'!$B$5`. Rules for ranges are in `references/data-and-formulas.md`.

## 2. Formatting

1. Use bold and italics only. Do not use font colors, fills, borders, centering, or changes of font name or size.

2. When a layout needs more than bold and italics, apply a built-in Excel cell style (`Bad`, `Good`, or `Neutral`) and do not set fonts, fills, and borders by hand. In `openpyxl`, set `cell.style` to the style name.

3. Do not change row heights or turn on text wrapping. Keep header and label text short instead. A column may be widened to fit its content, within reason.

4. Write headers and labels in plain, everyday words that say what the column holds, not a symbol or a statistician's phrase. Use title case: capitalize every word except these short joining words: a, an, and, as, at, but, by, for, in, of, on, or, per, the, to, vs. A joining word is still capitalized when it starts the label or starts the text inside parentheses. Do not change text that comes from the data, such as a category name that a formula looks up.

## 3. Numbers

1. Show every date as `yyyy-mm-dd`.

2. Do not use other number formats: no percent symbols, thousands separators, or fixed decimals on raw, intermediate, or result columns. Leave all other numbers in the General format.

3. State the unit in the column header or the row label. Write `<name> (%)` for a value on a scale from 0 to 100. Write `<name> (<unit>)` for any other unit.

4. Store a percent as a number from 0 to 100, so a rate of 15.3% is stored as `15.3`. A formula that uses the rate divides it by 100.

## 4. Existing workbooks

1. Keep the formatting that is already there. Do not strip it, and do not restyle existing cells to match these rules.

2. Apply the rules above to the sheets, rows, and columns you add.
