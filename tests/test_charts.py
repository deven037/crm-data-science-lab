"""Checks for the chart helpers in methods/methods.py. Run: python -m unittest discover tests"""

import json
import math
import unittest

import pandas as pd

from methods.methods import (
    ChartError, analyze_module, area_chart, bar_chart, box_chart, column_chart, histogram_chart, image_chart,
    line_chart, pie_chart, scatter_chart,
)

DEALS = pd.DataFrame({
    "Name": [f"Deal {i}" for i in range(1, 11)],
    "Stage": ["Won", "Won", "Lost", "Lost", "Open", "Open", "Open", "Won", "Lost", None],
    "Amount": [100, 120, 90, 80, 300, 310, 290, 110, 5000, 150],
    "Probability": [100, 100, 0, 0, 50, 60, 40, 100, 0, None],
})


def as_json(chart):
    """The chart must survive json.dumps with allow_nan=False, as analysis.py prints it."""
    return json.loads(json.dumps(chart, allow_nan=False))


class CategoryCharts(unittest.TestCase):
    def test_bar_with_values(self):
        counts = DEALS["Stage"].value_counts()
        chart = as_json(bar_chart("Deals by Stage", counts.index, counts.values, y_label="Deals"))
        self.assertEqual(chart, {"title": "Deals by Stage", "type": "bar", "y_label": "Deals", "labels": ["Won", "Lost", "Open"], "values": [3, 3, 3]})

    def test_column_with_series_and_stacked(self):
        chart = as_json(column_chart("Won and lost", ["Mumbai", "Pune"], series={"Won": [6, 4], "Lost": [3, 5]}, stacked=True, format="money"))
        self.assertEqual(chart["series"], [{"name": "Won", "values": [6, 4]}, {"name": "Lost", "values": [3, 5]}])
        self.assertTrue(chart["stacked"])
        self.assertEqual(chart["format"], "money")
        self.assertNotIn("values", chart)

    def test_series_from_a_pivot_table(self):
        table = DEALS.pivot_table(index="Stage", columns="Name", values="Amount", aggfunc="sum").iloc[:, :2].fillna(0)
        chart = bar_chart("Pivot", table.index, series=table.to_dict("list"))
        self.assertEqual(len(chart["series"]), 2)

    def test_line_keeps_gaps(self):
        chart = as_json(line_chart("Trend", ["Jan", "Feb", "Mar"], [1.5, float("nan"), 3]))
        self.assertEqual(chart["values"], [1.5, None, 3])
        self.assertEqual(area_chart("Area", ["a"], [1], stacked=True)["type"], "area")

    def test_numpy_numbers_become_plain(self):
        chart = bar_chart("x", pd.Index(["a", "b"]), pd.Series([1.0, 2.25]).values)
        self.assertEqual(chart["values"], [1, 2.25])
        self.assertIsInstance(chart["values"][0], int)

    def test_refuses_bad_input(self):
        cases = [
            lambda: bar_chart("x", ["a", "b"], [1]),
            lambda: bar_chart("x", ["a"], [float("nan")]),
            lambda: bar_chart("x", ["a"], ["one"]),
            lambda: bar_chart("x", ["a"]),
            lambda: bar_chart("x", ["a"], [1], series={"s": [1]}),
            lambda: bar_chart("", ["a"], [1]),
            lambda: bar_chart("x", [], []),
            lambda: bar_chart("x", [str(i) for i in range(61)], list(range(61))),
            lambda: bar_chart("x", ["a"], [1], format="euro"),
            lambda: bar_chart("x", ["a"], [1], width="half"),
            lambda: column_chart("x", ["a"], series={str(i): [i] for i in range(9)}),
            lambda: pie_chart("x", ["a", "b"], [1, -1]),
            lambda: pie_chart("x", ["a"], [0]),
        ]
        for i, case in enumerate(cases):
            with self.subTest(case=i), self.assertRaises(ChartError):
                case()

    def test_message_names_the_chart(self):
        with self.assertRaisesRegex(ChartError, 'Chart "Deals": 2 labels but 1 values'):
            bar_chart("Deals", ["a", "b"], [1])

    def test_pie_and_donut(self):
        self.assertEqual(pie_chart("p", ["a", "b"], [1, 3])["type"], "pie")
        self.assertEqual(pie_chart("p", ["a", "b"], [1, 3], donut=True, format="percent")["type"], "donut")


class DataFrameCharts(unittest.TestCase):
    def test_scatter(self):
        chart = as_json(scatter_chart("Amount against probability", DEALS, x="Amount", y="Probability", label="Name", group="Stage", x_format="money"))
        self.assertEqual(len(chart["points"]), 9, "the row with no probability is skipped")
        self.assertEqual(chart["points"][0], {"x": 100, "y": 100, "label": "Deal 1", "group": "Won"})
        self.assertEqual((chart["x_label"], chart["y_label"], chart["x_format"]), ("Amount", "Probability", "money"))
        self.assertNotIn("y_format", chart)

    def test_scatter_refuses(self):
        with self.assertRaises(ChartError):
            scatter_chart("x", DEALS, x="Stage", y="Amount")
        with self.assertRaises(ChartError):
            scatter_chart("x", DEALS, x="Nope", y="Amount")
        big = pd.DataFrame({"a": range(2001), "b": range(2001)})
        with self.assertRaisesRegex(ChartError, "sample"):
            scatter_chart("x", big, x="a", y="b")

    def test_histogram(self):
        chart = as_json(histogram_chart("Spread", DEALS["Amount"], bins=[0, 100, 200, 400, 6000], format="money"))
        self.assertEqual(chart["bins"], [0, 100, 200, 400, 6000])
        self.assertEqual(chart["values"], [2, 4, 3, 1])
        self.assertEqual(sum(chart["values"]), 10)
        self.assertEqual(len(chart["bins"]), len(chart["values"]) + 1)
        self.assertEqual(len(histogram_chart("n", DEALS["Amount"], bins=5)["values"]), 5)
        with self.assertRaises(ChartError):
            histogram_chart("x", [None, None])

    def test_box_by_group_with_outliers(self):
        chart = as_json(box_chart("Amount by Stage", DEALS, column="Amount", by="Stage", format="money"))
        labels = [b["label"] for b in chart["boxes"]]
        self.assertEqual(labels, ["Won", "Lost", "Open", "Missing"])
        self.assertEqual(chart["boxes"][3]["outliers"], [])
        spread = pd.DataFrame({"v": [10, 11, 12, 13, 14, 15, 100], "g": ["a"] * 7})
        box = box_chart("Spread", spread, column="v", by="g")["boxes"][0]
        self.assertEqual(box["outliers"], [100])
        self.assertEqual((box["min"], box["max"]), (10, 15), "whiskers stop at the furthest value inside the fences")
        for b in chart["boxes"]:
            self.assertTrue(b["min"] <= b["q1"] <= b["median"] <= b["q3"] <= b["max"])

    def test_box_one_group(self):
        chart = box_chart("Amount", DEALS, column="amount")
        self.assertEqual(len(chart["boxes"]), 1)
        self.assertEqual(chart["boxes"][0]["label"], "Amount")


class Pictures(unittest.TestCase):
    def test_image_from_bytes(self):
        chart = as_json(image_chart("Pic", b"\x89PNG fake", alt="A picture", note="seaborn"))
        self.assertEqual(chart["image"]["format"], "png")
        self.assertEqual(chart["note"], "seaborn")
        with self.assertRaises(ChartError):
            image_chart("Pic", b"x", alt="")
        with self.assertRaises(ChartError):
            image_chart("Pic", b"x" * 1_000_001, alt="big")

    def test_image_from_matplotlib(self):
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
        except ImportError:
            self.skipTest("matplotlib is not installed")
        fig, ax = plt.subplots(figsize=(3, 2))
        ax.plot([1, 2, 3])
        chart = image_chart("Line", fig, alt="Rising line", format="svg")
        plt.close(fig)
        self.assertGreater(len(chart["image"]["data"]), 100)


class DefaultReport(unittest.TestCase):
    def test_default_charts_are_unchanged(self):
        report = analyze_module(DEALS, "deals")
        self.assertEqual([c["type"] for c in report["charts"]], ["bar", "bar"])
        self.assertEqual(set(report["charts"][0]), {"title", "type", "labels", "values"})
        self.assertFalse(any(isinstance(v, float) and math.isnan(v) for c in report["charts"] for v in c["values"]))


if __name__ == "__main__":
    unittest.main()
