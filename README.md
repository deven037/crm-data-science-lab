# CRM Data Science

A local Python analysis project for the Practice CRM Data Studio. The CRM bridge saves selected datasets under `data/raw/` and runs `analysis.py` with the selected CSV.

## Run an analysis

```powershell
python analysis.py --dataset data/raw/example.csv --output-dir outputs
```

The script writes one JSON report to stdout and saves a cleaned CSV under `outputs/processed/`. The report includes chart labels and values as JSON so the CRM UI can render a bar chart without needing a local image file. Generated reports, processed datasets, local IDE settings, and practice CRM exports are excluded from Git.

Open this folder in PyCharm and edit `analysis.py` to build your own analysis. The Data Studio bridge runs locally on your computer; a GitHub copy does not run Python by itself.

## Hosted analysis workflow

The CRM can trigger this repository's `CRM dataset analysis` GitHub Actions workflow. The dataset is held temporarily by the CRM API and fetched by the runner over HTTPS; it is not committed to this repository or uploaded as an Actions artifact. The workflow captures script output and sends the JSON report back to the authenticated CRM API.

Before hosted analysis is enabled, configure:

- In the CRM API host (for example, Render): `ANALYSIS_GITHUB_REPOSITORY=deven037/crm-data-science-lab`, `ANALYSIS_GITHUB_REF=main`, `ANALYSIS_GITHUB_TOKEN` (a fine-grained token with Actions: write on this repository), `ANALYSIS_WORKFLOW_SECRET` (a random secret), and `PUBLIC_API_URL` (the public base URL of the CRM API).
- In this repository's Actions settings: add `ANALYSIS_WORKFLOW_SECRET` with the same random secret. The CRM API base URL is passed in the workflow dispatch input.

Keep all credentials out of the frontend and source control. The API limits datasets to 20 MB and 50,000 rows, limits each signed-in user to ten workflow requests per hour, and expires in-memory job data after ten minutes. Analysis runs for at most 120 seconds. The cleaned CSV is saved as a processed artifact; the JSON report, including chart data, is returned to the signed-in CRM user.



## Charts in the report

Each item of `charts` in the printed report is drawn by the CRM's Data Studio in the bank's colours, in light and dark mode, with a Chart / Table switch and pinning to the Dashboard. The helpers in `methods/methods.py` build and check one chart each; add what they return to `report["charts"]` in `analysis.py`:

| Helper | Draws |
| --- | --- |
| `bar_chart(title, labels, values, series=None, stacked=False)` | bars across |
| `column_chart(...)` | bars up (same options) |
| `line_chart(title, labels, values, series=None)` | one or more lines; a missing value leaves a gap |
| `area_chart(...)` | filled lines |
| `pie_chart(title, labels, values, donut=False)` | share of a whole; over 8 slices the CRM joins the rest as Other |
| `scatter_chart(title, df, x, y, label=None, group=None)` | one point per row, up to 2,000 |
| `histogram_chart(title, values, bins=10)` | counts per range |
| `box_chart(title, df, column, by=None)` | quartiles per group, outliers beyond 1.5 × IQR |
| `image_chart(title, figure, alt=...)` | a matplotlib / seaborn figure as a picture, up to 1 MB (add `matplotlib` to requirements.txt to use it) |

Common options: `format="money"` (₹ with lakh / crore) or `"percent"`, `x_label`, `y_label`, `width="full"` and `subtitle`. Bad input (lengths that don't match, NaN, too many labels) raises `ChartError` with a message naming the chart. The CRM's Data Studio has a **Chart contract** page listing every field.

```python
from methods.methods import column_chart, scatter_chart

report["charts"].append(column_chart("Average Amount by Stage", avg.index, avg.values, format="money"))
report["charts"].append(scatter_chart("Amount against probability", df, x="Amount", y="Probability", group="Stage", width="full"))
```

Run the helper checks with `python -m unittest discover tests`.
