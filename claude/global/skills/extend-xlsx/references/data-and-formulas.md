# Data and formulas

Read this before creating or changing a workbook that holds data or calculations, with or without charts. The sheet setup, formatting, label, and number rules are in `SKILL.md`. The steps for writing and checking the file are in `references/workflow.md`.

## 1. Data structure

1. Type each raw value once. Everything else is a formula. Never paste calculated values in place of formulas.

2. Keep raw observations in long format: one row per observation, one column per variable. If the observations come from several groups, experiments, or sources, put them in the same tab and add a column naming the group, so formulas can pick rows by it.

3. Keep the calculation tab narrow, with one row per thing being estimated. Do not add key columns or pulled-in copies of the raw values just to make a lookup work.

4. Put per-row helper values that a calculation needs on the raw tab beside the value. Helper columns on the calculation tab are acceptable when they keep the later formulas short.

5. Drop columns nothing uses. If an Excel function removes the need for a column, drop the column.

6. Build exactly what was asked. Do not add transformations, diagnostics, or comparison columns on your own. If a transformation is needed for the statistics, say so.

## 2. Formulas

1. Write one formula per column, identical on every row apart from the row number, so it can be dragged down. Check this by replacing each row's own number with a placeholder and counting the distinct formulas per column.

2. Do not use a sheet name that changes from row to row, because it cannot be dragged. Put the data in one tab and use a column as the criterion.

3. For ranges, use whole-column references such as `Sheet1!F:F` with `COUNTIFS`, `SUMIFS`, and `AVERAGEIFS`, which skip header text and empty cells. Do not use `$` ranges. A single fixed cell is the exception (see "Sheet setup" in `SKILL.md`). Chart series references keep the `$` that Excel writes.

4. Use Excel's own function where one exists: `AVERAGE`, `COUNT`, `STDEV`, `AVERAGEIFS`, `COUNTIFS`, etc. Do not write the algebra out by hand.

5. Avoid what is confusing or advanced for a reader who rarely uses Excel: nested `INDEX` and `MATCH`, array formulas, `COLUMNS()` counters, key columns built only for lookups, `IFERROR` that hides real errors. If a formula needs more than a few functions, add a helper column.

6. Post-2007 functions need the `_xlfn.` prefix when `openpyxl` writes them: `_xlfn.STDEV.S`, `_xlfn.T.INV.2T`. Excel truncates fractional degrees of freedom in `T.INV.2T`, so in a Python check, use `int(df)`.

## 3. Lookups

1. `VLOOKUP` is fine for a plain one-key lookup. Use `VLOOKUP`, not `XLOOKUP`. `XLOOKUP` exists only in Excel 365 and 2021.

2. `VLOOKUP` matches on the leftmost column of its range. If the key column is not column A, start the range at the key column and count the return index from there. Compute both from the table instead of hardcoding them, so the formulas survive a column being added or moved:

```python
columns = list(table.columns)
key, value = columns.index(key_column), columns.index(value_column)
first, last = get_column_letter(key + 1), get_column_letter(value + 1)
index = value - key + 1
```

3. Pass `FALSE` as the fourth argument for an exact match. Without it, a missing key silently returns a neighbor's value.

4. Confirm that each formula's range and index resolve to the headers you intend, instead of trusting your own arithmetic:

```python
header = wb[sheet].cell(row=1, column=col_index_from_string(first) + index - 1).value
```
