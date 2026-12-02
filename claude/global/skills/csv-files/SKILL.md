---
name: csv-files
description: Use when writing any CSV file from code, for personal or client work. Keeps numbers with at most 15 significant digits, preventing Excel from reading them as text. /Shows how to do it in pandas and in R.
---

# Writing CSV files

Users open CSV files in Excel. Excel keeps 15 significant digits, and a longer number can be read as text.

1. Write every CSV with at most 15 significant digits per number, in whatever language or library writes the file.

2. Define the number format once in the project's shared helper module and import it. Do not repeat it in each script.

3. Round further only when the user asks for it.

## 1. Python (pandas)

`to_csv` writes up to 17 digits by default (for example `0.30000000000000004`). Pass `float_format="%.15g"` to every `to_csv` call, with the format string defined once in the shared helper module. This also covers numbers of 16 or more digits, which it writes as `1.23456789012346e+18`.

## 2. R

1. `write.csv()` in base R writes at most 15 significant digits for ordinary numbers.

2. `readr::write_csv()` writes up to 17 digits (for example `0.30000000000000004`). Apply `signif(x, 15)` to the numeric columns before calling it, or use `write.csv()`. Put the step in a helper function in the shared helper module.

3. A whole number of 16 or more digits needs a different step. `write.csv()` writes it with more than 15 digits, and `signif(x, 15)` does not change that. `readr::write_csv()` writes it after `signif(x, 15)` in a form such as `123456789012346e4`. Convert the column with `sprintf("%.15g", x)` and write it with `readr::write_csv()`, which does not put quotes around the text.
