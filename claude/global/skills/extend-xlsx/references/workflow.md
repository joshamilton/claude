# Workflow: writing, recalculating, and checking a workbook

Read this when you write, recalculate, or check a workbook. The behaviors here were verified against `openpyxl` 3.1.5, and some contradict older documentation. Re-check them against the installed version.

## 1. Writing the file

1. `openpyxl` writes formulas with no stored values. Anything that reads the file without Excel (`pandas`, `data_only=True`, a previewer) sees blanks. Open the file in Excel, recalculate, and save so the values are stored. Also set `wb.calculation.fullCalcOnLoad = True`.

2. Write the new version under a new name beside the old one, and say which file you wrote. Do not overwrite a workbook the user has been editing.

## 2. Checking the file

1. You cannot see the rendered sheet. Check the numbers instead, and say plainly that you could not see the result.

2. Check results with an independent calculation in Python from the raw values, not from the workbook's formulas. Log the values you expect each formula to produce, so the user can compare them with what Excel shows.

3. When a change was not meant to alter the numbers, also compare against the previous version. Handle exact zeros in relative-difference checks (a standard deviation of 0, the log of 1).

4. Check that there are no error cells, every empty formula result is explained, and formulas are uniform per column (see "Formulas" in `references/data-and-formulas.md`).

5. Check that none of these crept in: fills, filters, Tables, comments, named ranges, frozen panes, or number formats other than dates.
