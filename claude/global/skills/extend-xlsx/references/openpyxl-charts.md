# Building Excel charts with openpyxl

Read this before writing any chart code.

The task: adding native Excel charts to an `.xlsx` file using `openpyxl`. Native means a real Excel chart object that updates when the cells change, not a picture.

## 1. Choose the approach before writing any code

Ask first: does the file already have a chart, or can the user quickly make one?

- If yes, use it as a template. Follow the template workflow, #2 below.

- If no, build from scratch, but tell the user that it will look nothing what Excel produces, and offer to switch to the template route once they have styled one.

## 2. The template workflow

Have the user build one chart in Excel exactly how they want it, then save.

Extract it once into a small template workbook that your script reads on every run:

```python
import copy, openpyxl

chart = copy.deepcopy(openpyxl.load_workbook(theirs)[sheet]._charts[0])

template = openpyxl.Workbook()
sheet = template.active
sheet.title = "template"
sheet.append(["key", "x", "y"])
for i in range(20):
    sheet.append([f"row{i+1}", 0.01 * (i + 1), 1.0 + i])

series = chart.series[0]
series.xVal.numRef.f = "'template'!$B$2:$B$21"
series.yVal.numRef.f = "'template'!$C$2:$C$21"
series.tx.strRef.f = "'template'!$C$1"
series.xVal.numRef.numCache = None       # drop values cached from their data
series.yVal.numRef.numCache = None
series.tx.strRef.strCache = None
sheet.add_chart(chart, "E2")
template.save("config/chart_template.xlsx")
```

Put the template somewhere git does not track, so the script remains outside the git scope. Expose it as a CLI argument such as `--chart-template` and validate that it exists alongside the other inputs.

Then, for each target sheet, copy and re-point it:

```python
chart = copy.deepcopy(template_chart)
last_row = row_count + 1
series = chart.series[0]
series.xVal.numRef.f = f"'{tab}'!$B$2:$B${last_row}"
series.yVal.numRef.f = f"'{tab}'!$C$2:$C${last_row}"
series.tx.strRef.f = f"'{tab}'!$C$1"
series.xVal.numRef.numCache = None
series.yVal.numRef.numCache = None
series.tx.strRef.strCache = None
worksheet.add_chart(chart, "E2")
```

Always clear the caches. A cached value is what Excel last computed; leaving a stale one in means the chart can draw the old numbers until Excel recalculates.

## 3. Four traps that will bite you

These are all verified behavior. Re-check them against your installed version.

### Axis titles collapse to one run

Excel splits a title typed in parts across several text runs. Set the first run's text and drop the rest, keeping the first run so its font survives:

```python
for paragraph in axis.title.tx.rich.p:
    runs = paragraph.r or []
    if runs:
        runs[0].t = text
        paragraph.r = [runs[0]]
```

### A literal "None" gets printed on the chart

`openpyxl.drawing.text.Paragraph.__init__` substitutes `[RegularTextRun()]` when `r` is `None`, and that run's text serializes as the string `None`. After a read-and-write cycle it appears inside the `txPr` blocks and Excel prints it.

Critically, the stray run's `.t` is the string `"None"`, not `None`, so filtering with `if run.t` keeps it. Those blocks set formatting only and should hold no runs at all, so clear them outright:

```python
for rich_text in (axis.txPr, axis.title.txPr):
    if rich_text is not None:
        for paragraph in rich_text.p or []:
            paragraph.r = []
```

### openpyxl never writes `autoTitleDeleted`

`ChartBase._write()` builds the chart container without it and gives you no hook to set it. Without the flag, Excel stamps the series name across the top of every chart as an automatic title. Patch the saved file:

```python
with zipfile.ZipFile(path) as src, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as dst:
    for item in src.infolist():
        data = src.read(item.filename)
        if item.filename.startswith("xl/charts/chart") and item.filename.endswith(".xml"):
            text = data.decode("utf-8")
            if "autoTitleDeleted" not in text:
                data = text.replace("<chart>", '<chart><autoTitleDeleted val="1"/>', 1).encode("utf-8")
        dst.writestr(item, data)
shutil.move(str(tmp), str(path))
```

Note that openpyxl writes the chart namespace as the default, so the element is `<chart>` and not `<c:chart>`. Check your own output before relying on a string replacement.

## 4. Building from scratch, if you must

```python
from openpyxl.chart import Reference, ScatterChart, Series
from openpyxl.chart.axis import ChartLines
from openpyxl.chart.marker import Marker

chart = ScatterChart()
chart.width, chart.height = 15.0, 7.5
chart.legend = None
x = Reference(ws, min_col=2, min_row=2, max_row=last_row)
y = Reference(ws, min_col=3, min_row=1, max_row=last_row)
series = Series(y, x, title_from_data=True)
series.marker = Marker(symbol="circle", size=5)
series.graphicalProperties.line.noFill = True   # markers only, no connecting line
chart.series.append(series)
for axis in (chart.x_axis, chart.y_axis):
    axis.delete = False
    axis.majorGridlines = ChartLines()
```

Set the marker fill explicitly or it renders bare. Scheme colors need `ColorChoice(schemeClr=SchemeColor(val="accent1"))`, not a plain string. Expect to also set gridline color, axis-line color and tick-label text properties before it stops looking unstyled.

## 5. Formulas in the cells the chart reads

1. Follow "Formulas" in `references/data-and-formulas.md`, including the `VLOOKUP` rules.

2. Let a missing lookup return `#N/A` rather than wrapping it to produce a blank string. Excel charts skip `#N/A`. An empty string can plot as zero and invent a data point.

## 6. Check a chart before you claim anything

Follow "Checking the file" in `references/workflow.md` for the checks that apply to every workbook. For a chart, also do all of this:

1. Diff your chart XML against the user's original. Unzip both, pretty-print `xl/charts/chartN.xml`, and normalize away the noise before comparing: `numCache`, `strCache`, `extLst`, `printSettings`, `AlternateContent`, the generated `axId` and `crossAx` numbers, the `c:` namespace prefix, `<a:prstDash val="solid"/>` and `<a:effectLst/>`. What remains is real. This is the only way to know whether the styling actually carried over.

2. Grep the output for `<a:t>` to see exactly which text will appear, and confirm `autoTitleDeleted` is present in every chart part.

3. Reload with `openpyxl` and check the series references, marker fill, and axis titles.

If something still looks wrong, do not iterate by guessing. Ask the user to fix one chart in Excel and save it, then rebuild the template from that.

## 7. Think about the data, not just the chart

Say so if the numbers will not plot well, before building:

- Values spanning several orders of magnitude crush almost every point against one axis. Check the ratio of largest to smallest and the share of points below a tenth of the maximum, then offer a log scale.

- A single extreme outlier flattens everything else. Offer a log scale or a label.

- If some rows have no data, say how many points the chart will actually show, and name the missing rows on the figure so the smaller count is explained where it is seen.
