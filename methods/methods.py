"""Reusable data loading, cleaning, and CRM module analysis helpers."""

from pathlib import Path

import pandas as pd


MODULE_COLUMNS = {
    "leads": "Status",
    "contacts": "Company",
    "accounts": "Industry",
    "deals": "Stage",
    "products": "Category",
    "campaigns": "Status",
    "tickets": "Status",
    "quotes": "Status",
    "tasks": "Status",
    "activities": "Type",
    "notifications": "Type",
}


def load_data(file_name, sheet_name=0):
    path = Path(file_name)
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(path)
    if suffix in {".xlsx", ".xls"}:
        return pd.read_excel(path, sheet_name=sheet_name)
    raise ValueError(f"Unsupported dataset format: {path.suffix or '(no extension)'}")


def _find_column(df, requested):
    if not requested:
        return None
    return next((column for column in df.columns if str(column).strip().casefold() == requested.casefold()), None)


def _category_chart(df, column):
    """Return CRM-renderable chart data; the CRM UI renders this JSON as a bar chart."""
    counts = df[column].fillna("Missing").astype(str).value_counts(dropna=False)
    return {
        "title": f"Record count by {column}",
        "type": "bar",
        "labels": [str(label) for label in counts.index],
        "values": [int(value) for value in counts.values],
    }


def numeric_statistics_tables(df):
    """Build tables for numeric summaries, position, spread, and outliers.

    Standard deviation and variance use population formulas (ddof=0). Outliers
    are values outside the usual 1.5 * IQR fences.
    """
    central_position_rows = []
    spread_outlier_rows = []
    for column in df.columns:
        if not pd.api.types.is_numeric_dtype(df[column]):
            continue

        values = df[column].dropna()
        if values.empty:
            continue

        q1 = float(values.quantile(0.25))
        median = float(values.quantile(0.50))
        q3 = float(values.quantile(0.75))
        iqr = q3 - q1
        lower_fence = q1 - 1.5 * iqr
        upper_fence = q3 + 1.5 * iqr
        modes = values.mode()
        mode_text = ", ".join(str(round(float(value), 2)) for value in modes)
        outlier_count = int(((values < lower_fence) | (values > upper_fence)).sum())

        central_position_rows.append([
            str(column),
            int(values.count()),
            round(float(values.mean()), 2),
            round(median, 2),
            mode_text,
            round(float(values.quantile(0.10)), 2),
            round(q1, 2),
            round(median, 2),
            round(q3, 2),
            round(float(values.quantile(0.90)), 2),
        ])
        spread_outlier_rows.append([
            str(column),
            round(float(values.min()), 2),
            round(float(values.max()), 2),
            round(float(values.max() - values.min()), 2),
            round(float(values.var(ddof=0)), 2),
            round(float(values.std(ddof=0)), 2),
            round(iqr, 2),
            round(lower_fence, 2),
            round(upper_fence, 2),
            outlier_count,
        ])

    if not central_position_rows:
        return []

    return [
        {
            "title": "Central tendency and position",
            "columns": ["Column", "Count", "Mean", "Median", "Mode", "P10", "Q1 / P25", "Q2 / P50", "Q3 / P75", "P90"],
            "rows": central_position_rows,
        },
        {
            "title": "Spread and outliers",
            "columns": ["Column", "Minimum", "Maximum", "Range", "Variance", "Std dev", "IQR", "Lower fence", "Upper fence", "Outlier count"],
            "rows": spread_outlier_rows,
        },
    ]


def analyze_module(df, module="dataset"):
    module_key = str(module or "dataset").strip().casefold()
    requested_column = MODULE_COLUMNS.get(module_key)
    column = _find_column(df, requested_column)
    if column is None:
        # For unfamiliar schemas, choose the first categorical column with useful values.
        candidates = [c for c in df.columns if not pd.api.types.is_numeric_dtype(df[c])]
        column = next((c for c in candidates if 1 < df[c].nunique(dropna=True) <= 30), None)

    summary = [
        {"label": "Input rows", "value": int(len(df))},
        {"label": "Missing values", "value": int(df.isna().sum().sum())},
        {"label": "Duplicate rows", "value": int(df.duplicated().sum())},
        {"label": "Total columns", "value": int(len(df.columns))},
    ]
    for numeric_column in df.columns:
        if pd.api.types.is_numeric_dtype(df[numeric_column]):
            values = df[numeric_column].dropna()
            if not values.empty:
                summary.extend([
                    {"label": f"{numeric_column} total", "value": round(float(values.sum()), 2)},
                    {"label": f"{numeric_column} average", "value": round(float(values.mean()), 2)},
                ])

    tables = []
    charts = []
    if column is not None:
        summary.append({
            "label": f"{column} categories",
            "value": int(df[column].nunique(dropna=True)),
        })
        charts.append(_category_chart(df, column))
        tables.append(category_distribution_table(df, column))

    # When both field types are available, compare the numeric measure across
    # each category (for example, average Value for each Source).
    numeric_columns = [
        c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])
    ]
    if column is not None and numeric_columns:
        numeric_column = numeric_columns[0]
        grouped_averages = df.groupby(column, dropna=False)[numeric_column].mean().dropna()
        if not grouped_averages.empty:
            charts.append({
                "title": f"Average {numeric_column} by {column}",
                "type": "bar",
                "labels": ["Missing" if pd.isna(label) else str(label) for label in grouped_averages.index],
                "values": [round(float(value), 2) for value in grouped_averages.values],
            })
    return {
        "title": f"{module_key.title()} dataset analysis",
        "summary": summary,
        "charts": charts,
        "tables": tables,
        "logs": [f"Analyzed {len(df)} rows across {len(df.columns)} columns."],
    }


def raw_dataset_report(df, column=None, dataset_name=""):
    """Backward-compatible entry point for a general or selected-column report."""
    report = analyze_module(df, dataset_name or "dataset")
    selected = _find_column(df, column)
    if selected is not None:
        report["charts"] = [_category_chart(df, selected)]
        report["summary"].append({"label": f"{selected} categories", "value": int(df[selected].nunique(dropna=True))})
    report["title"] = f"Analysis of {dataset_name}" if dataset_name else report["title"]
    report["duplicates"] = int(df.duplicated().sum())
    return report


def clean_data(df, drop_missing_record_from_column=None, remove_duplicated=True):
    cleaned = df.copy()

    #standardized columns
    for column in cleaned.select_dtypes(include=["object", "string"]).columns:
        cleaned[column] = cleaned[column].str.strip()

    original_rows = len(cleaned)
    if drop_missing_record_from_column:
        requested = drop_missing_record_from_column
        if isinstance(requested, str):
            requested = [requested]
        available = [column for column in requested if column in cleaned.columns]
        if available:
            cleaned = cleaned.dropna(subset=available)
    if remove_duplicated:
        cleaned = cleaned.drop_duplicates()
    cleaned = cleaned.reset_index(drop=True)

    validated_rows = []
    value_column = _find_column(cleaned, "Value")

    if value_column is not None:
        numeric_values = pd.to_numeric(cleaned[value_column], errors='coerce')
        negative_count = int((numeric_values < 0).sum())
        validated_rows.append({
            "label" : "Negative Values Rows",
            "value" : negative_count
        })

    return {
        "title": "Data cleaning",
        "summary": [
            {"label": "Original rows", "value": int(original_rows)},
            {"label": "Final rows", "value": int(len(cleaned))},
            {"label": "Removed rows", "value": int(original_rows - len(cleaned))},
        ] + validated_rows,
        "data": cleaned,
    }

def missing_values_table(df):
    rows = []
    logs = []

    for column in df.columns:
        missing_count = int(df[column].isna().sum())
        missing_percentage = (
            round(missing_count / len(df) * 100, 2)
            if len(df) > 0
            else 0
        )

        rows.append([
            str(column),
            missing_count,
            missing_percentage,
        ])

    rows_with_missing = df[df.isna().any(axis=1)]
    log_limit = 20
    for index, record in rows_with_missing.head(log_limit).iterrows():
        missing_columns = record.index[record.isna()].tolist()
        logs.append(
            f"Dataset row {index + 1} has missing values in {missing_columns}: "
            f"{record.to_dict()}"
        )

    remaining = len(rows_with_missing) - min(len(rows_with_missing), log_limit)
    if remaining > 0:
        logs.append(f"{remaining} more rows with missing values were not listed.")

    table = {
        "title": "Missing Value Table",
        "columns": ["Column", "Missing Count", "Missing Percentage"],
        "rows": rows,
    }
    return table, logs

def category_distribution_table(df, column):
    """Return each category's count and percentage of all dataset rows."""
    values = df[column].fillna("Missing").astype(str)
    counts = values.value_counts(dropna=False)
    total_rows = len(values)

    rows = []
    for category, count in counts.items():
        percentage = count / total_rows * 100 if total_rows else 0
        rows.append([
            str(category),
            int(count),
            round(percentage, 2),
        ])

    return {
        "title": f"{column} distribution",
        "columns": ["Category", "Count", "Percentage of rows"],
        "rows": rows,
    }

# ---------------------------------------------------------------------------
# Chart helpers: each returns one item for the report's "charts" list, in the
# shape the CRM's Data Studio draws (bar, column, line, area, pie, donut,
# scatter, histogram, box, image). They check the input first and raise
# ChartError with a clear message instead of sending a broken chart.
# ---------------------------------------------------------------------------

CHART_FORMATS = ("number", "money", "percent")
MAX_LABELS = 60
MAX_SERIES = 8
MAX_POINTS = 2000
MAX_OUTLIERS = 50
MAX_IMAGE_BYTES = 1_000_000


class ChartError(ValueError):
    """A chart helper was given data it cannot turn into a chart."""


def _plain(value):
    """A numpy / pandas scalar as a plain Python value."""
    return value.item() if hasattr(value, "item") else value


def _number(value, title, where, allow_missing=False):
    value = _plain(value)
    if value is None or (isinstance(value, float) and value != value) or value is pd.NA or value is pd.NaT:
        if allow_missing:
            return None
        raise ChartError(f'Chart "{title}": {where} is empty (NaN). Fill or drop missing values first.')
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ChartError(f'Chart "{title}": {where} is {value!r}, not a number.')
    if value in (float("inf"), float("-inf")):
        raise ChartError(f'Chart "{title}": {where} is infinite.')
    return int(value) if float(value).is_integer() and abs(value) < 2 ** 53 else round(float(value), 4)


def _numbers(values, title, where, allow_missing=False):
    return [_number(v, title, f"{where} item {i + 1}", allow_missing) for i, v in enumerate(list(values))]


def _labels(labels, title):
    out = ["Missing" if _plain(label) is None or (isinstance(_plain(label), float) and _plain(label) != _plain(label)) else str(_plain(label)) for label in list(labels)]
    if not out:
        raise ChartError(f'Chart "{title}": there are no labels.')
    if len(out) > MAX_LABELS:
        raise ChartError(f'Chart "{title}": {len(out)} labels; the CRM draws up to {MAX_LABELS}. Keep the largest and join the rest as "Other".')
    return out


def _format(fmt, title, name="format"):
    if fmt not in CHART_FORMATS:
        raise ChartError(f'Chart "{title}": {name} must be one of {", ".join(CHART_FORMATS)}, not {fmt!r}.')
    return fmt


def _base(title, chart_type, *, format="number", x_label=None, y_label=None, width=None, subtitle=None):
    if not isinstance(title, str) or not title.strip():
        raise ChartError("Every chart needs a title.")
    chart = {"title": title.strip(), "type": chart_type}
    if format != "number":
        chart["format"] = _format(format, title)
    if x_label:
        chart["x_label"] = str(x_label)
    if y_label:
        chart["y_label"] = str(y_label)
    if width is not None:
        if width != "full":
            raise ChartError(f'Chart "{title}": width can only be "full".')
        chart["width"] = "full"
    if subtitle:
        chart["subtitle"] = str(subtitle)
    return chart


def _category_chart_data(chart, labels, values, series, allow_missing):
    title = chart["title"]
    chart["labels"] = _labels(labels, title)
    n = len(chart["labels"])
    if (values is None) == (series is None):
        raise ChartError(f'Chart "{title}": give either values or series, not both.' if values is not None else f'Chart "{title}": give values or series.')
    if values is not None:
        nums = _numbers(values, title, "values", allow_missing)
        if len(nums) != n:
            raise ChartError(f'Chart "{title}": {n} labels but {len(nums)} values.')
        chart["values"] = nums
        return chart
    items = list(series.items()) if isinstance(series, dict) else [(s.get("name"), s.get("values")) for s in series]
    if not items:
        raise ChartError(f'Chart "{title}": series is empty.')
    if len(items) > MAX_SERIES:
        raise ChartError(f'Chart "{title}": {len(items)} series; the CRM draws up to {MAX_SERIES}.')
    chart["series"] = []
    for name, vals in items:
        nums = _numbers(vals, title, f'series "{name}"', allow_missing)
        if len(nums) != n:
            raise ChartError(f'Chart "{title}": {n} labels but series "{name}" has {len(nums)} values.')
        chart["series"].append({"name": str(name), "values": nums})
    return chart


def bar_chart(title, labels, values=None, *, series=None, stacked=False, format="number", x_label=None, y_label=None, width=None, subtitle=None):
    """Bars across, one per label. series={"Won": [...], "Lost": [...]} draws several; stacked=True stacks them."""
    chart = _category_chart_data(_base(title, "bar", format=format, x_label=x_label, y_label=y_label, width=width, subtitle=subtitle), labels, values, series, False)
    if stacked:
        chart["stacked"] = True
    return chart


def column_chart(title, labels, values=None, *, series=None, stacked=False, format="number", x_label=None, y_label=None, width=None, subtitle=None):
    """Bars up, one per label. Same options as bar_chart."""
    chart = _category_chart_data(_base(title, "column", format=format, x_label=x_label, y_label=y_label, width=width, subtitle=subtitle), labels, values, series, False)
    if stacked:
        chart["stacked"] = True
    return chart


def line_chart(title, labels, values=None, *, series=None, format="number", x_label=None, y_label=None, width=None, subtitle=None):
    """One or more lines over the labels (usually dates or months). A missing value leaves a gap."""
    return _category_chart_data(_base(title, "line", format=format, x_label=x_label, y_label=y_label, width=width, subtitle=subtitle), labels, values, series, True)


def area_chart(title, labels, values=None, *, series=None, stacked=False, format="number", x_label=None, y_label=None, width=None, subtitle=None):
    """Like line_chart, with the area under each line filled."""
    chart = _category_chart_data(_base(title, "area", format=format, x_label=x_label, y_label=y_label, width=width, subtitle=subtitle), labels, values, series, True)
    if stacked:
        chart["stacked"] = True
    return chart


def pie_chart(title, labels, values, *, donut=False, format="number", width=None, subtitle=None):
    """Share of a whole. donut=True draws a ring with the total in the middle. Over 8 slices, the CRM joins the rest as Other."""
    chart = _category_chart_data(_base(title, "donut" if donut else "pie", format=format, width=width, subtitle=subtitle), labels, values, None, False)
    if any(v < 0 for v in chart["values"]):
        raise ChartError(f'Chart "{title}": a pie cannot show negative values.')
    if sum(chart["values"]) <= 0:
        raise ChartError(f'Chart "{title}": the values add up to nothing.')
    return chart


def _column_of(df, name, title):
    found = _find_column(df, name) if isinstance(name, str) else None
    if found is None:
        raise ChartError(f'Chart "{title}": the dataset has no column {name!r}.')
    return found


def scatter_chart(title, df, x, y, *, label=None, group=None, x_format="number", y_format="number", x_label=None, y_label=None, width=None, subtitle=None):
    """One point per row: column x across, column y up. label names each point; group colours them. Rows with an empty x or y are skipped."""
    chart = _base(title, "scatter", x_label=x_label or x, y_label=y_label or y, width=width, subtitle=subtitle)
    xc, yc = _column_of(df, x, title), _column_of(df, y, title)
    lc = _column_of(df, label, title) if label else None
    gc = _column_of(df, group, title) if group else None
    for col in (xc, yc):
        if not pd.api.types.is_numeric_dtype(df[col]):
            raise ChartError(f'Chart "{title}": column {col!r} is not numeric.')
    rows = df.dropna(subset=[xc, yc])
    if rows.empty:
        raise ChartError(f'Chart "{title}": no rows have both {xc} and {yc}.')
    if len(rows) > MAX_POINTS:
        raise ChartError(f'Chart "{title}": {len(rows)} points; the CRM draws up to {MAX_POINTS}. Sample the rows first, for example df.sample({MAX_POINTS}).')
    if gc is not None and rows[gc].nunique(dropna=False) > MAX_SERIES:
        raise ChartError(f'Chart "{title}": {rows[gc].nunique(dropna=False)} groups; the CRM colours up to {MAX_SERIES}.')
    points = []
    for _, row in rows.iterrows():
        point = {"x": _number(row[xc], title, "x"), "y": _number(row[yc], title, "y")}
        if lc is not None and pd.notna(row[lc]):
            point["label"] = str(_plain(row[lc]))
        if gc is not None:
            point["group"] = "Missing" if pd.isna(row[gc]) else str(_plain(row[gc]))
        points.append(point)
    chart["points"] = points
    if x_format != "number":
        chart["x_format"] = _format(x_format, title, "x_format")
    if y_format != "number":
        chart["y_format"] = _format(y_format, title, "y_format")
    return chart


def histogram_chart(title, values, bins=10, *, format="number", x_label=None, y_label=None, width=None, subtitle=None):
    """How many values fall in each range. bins is a count or a list of edges. Empty values are skipped."""
    import numpy as np

    chart = _base(title, "histogram", format=format, x_label=x_label, y_label=y_label, width=width, subtitle=subtitle)
    data = pd.Series(values).dropna()
    if data.empty:
        raise ChartError(f'Chart "{title}": there are no values.')
    if not pd.api.types.is_numeric_dtype(data):
        raise ChartError(f'Chart "{title}": the values are not numeric.')
    if isinstance(bins, int) and not 1 <= bins <= MAX_LABELS:
        raise ChartError(f'Chart "{title}": bins must be between 1 and {MAX_LABELS}.')
    counts, edges = np.histogram(data.astype(float), bins=bins)
    if len(counts) > MAX_LABELS:
        raise ChartError(f'Chart "{title}": {len(counts)} bins; the CRM draws up to {MAX_LABELS}.')
    chart["bins"] = _numbers(edges, title, "bins")
    chart["values"] = [int(c) for c in counts]
    return chart


def _box(values, label, title):
    data = pd.Series(values).dropna().astype(float)
    if data.empty:
        return None
    q1, median, q3 = (float(data.quantile(q)) for q in (0.25, 0.5, 0.75))
    low, high = q1 - 1.5 * (q3 - q1), q3 + 1.5 * (q3 - q1)
    inside = data[(data >= low) & (data <= high)]
    outliers = data[(data < low) | (data > high)].sort_values()
    return {
        "label": label,
        "min": _number(inside.min(), title, "min"),
        "q1": _number(q1, title, "q1"),
        "median": _number(median, title, "median"),
        "q3": _number(q3, title, "q3"),
        "max": _number(inside.max(), title, "max"),
        "outliers": _numbers(outliers.head(MAX_OUTLIERS), title, "outliers"),
    }


def box_chart(title, df, column, by=None, *, format="number", y_label=None, width=None, subtitle=None):
    """Quartiles of one numeric column, per group of by (or one box for all rows). Whiskers reach the furthest values within 1.5 x IQR; the rest are outliers."""
    chart = _base(title, "box", format=format, y_label=y_label, width=width, subtitle=subtitle)
    col = _column_of(df, column, title)
    if not pd.api.types.is_numeric_dtype(df[col]):
        raise ChartError(f'Chart "{title}": column {col!r} is not numeric.')
    if by is None:
        groups = [(str(col), df[col])]
    else:
        bc = _column_of(df, by, title)
        groups = [("Missing" if pd.isna(key) else str(_plain(key)), part[col]) for key, part in df.groupby(bc, dropna=False, sort=False)]
    if len(groups) > MAX_LABELS:
        raise ChartError(f'Chart "{title}": {len(groups)} groups; the CRM draws up to {MAX_LABELS}.')
    chart["boxes"] = [b for b in (_box(values, label, title) for label, values in groups) if b]
    if not chart["boxes"]:
        raise ChartError(f'Chart "{title}": column {col!r} has no values.')
    return chart


def image_chart(title, figure, *, alt, format="png", note=None, width=None, subtitle=None):
    """A picture made in Python (a matplotlib / seaborn figure, or image bytes). alt says in words what it shows. Up to 1 MB."""
    import base64
    import io

    chart = _base(title, "image", width=width, subtitle=subtitle)
    if format not in ("png", "svg", "jpeg"):
        raise ChartError(f'Chart "{title}": format must be png, svg or jpeg.')
    if not isinstance(alt, str) or not alt.strip():
        raise ChartError(f'Chart "{title}": alt must say in words what the picture shows.')
    if isinstance(figure, (bytes, bytearray)):
        data = bytes(figure)
    elif hasattr(figure, "savefig"):
        buffer = io.BytesIO()
        figure.savefig(buffer, format=format, bbox_inches="tight", dpi=144 if format != "svg" else None)
        data = buffer.getvalue()
    else:
        raise ChartError(f'Chart "{title}": give a matplotlib figure or image bytes.')
    if len(data) > MAX_IMAGE_BYTES:
        raise ChartError(f'Chart "{title}": the picture is {len(data) // 1024} KB; keep it under {MAX_IMAGE_BYTES // 1000} KB (smaller figsize or dpi, or png).')
    chart["image"] = {"format": format, "data": base64.b64encode(data).decode("ascii"), "alt": alt.strip()}
    if note:
        chart["note"] = str(note)
    return chart
