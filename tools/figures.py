"""Create deterministic SVGs from aggregate tables or check the saved bytes."""

from pathlib import Path
from xml.sax.saxutils import escape
import argparse
import csv

ROOT = Path(__file__).resolve().parents[1] / "results"
ink = "#132f46"
teal = "#006f6a"
slate = "#425c71"


def text(x, y, label, size=18, color=ink, bold=False, end=False):
    anchor = "end" if end else "start"
    return f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" font-weight="{700 if bold else 400}" fill="{color}">{escape(str(label))}</text>'


def rect(x, y, w, h, color):
    return f'<rect x="{x}" y="{y}" width="{w:.4f}" height="{h}" fill="{color}" rx="3"/>'


def chart(title, subtitle, body, note):
    tags = [
        f'<svg xmlns="http://www.w3.org/2000/svg" role="img" viewBox="0 0 1000 440" font-family="Arial, sans-serif"><title>{title}</title>',
        rect(0, 0, 1000, 440, "#f6f9fa"),
        text(40, 55, title, 30, ink, True),
        text(40, 89, subtitle, 19, slate),
        *body,
        rect(40, 381, 920, 1, "#bed2dc"),
        text(40, 415, note, 17, slate),
        "</svg>",
    ]
    return "\n".join(tags) + "\n"


def table(name):
    with (ROOT / (name + ".csv")).open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def policies():
    body = [
        text(40, 140, "Policy", 17, slate, True),
        text(218, 140, "Retained for review", 17, slate, True),
        text(727, 140, "Dismissed", 17, slate, True, True),
        text(952, 140, "SAR-positive retained", 17, slate, True, True),
    ]
    for j, row in enumerate(table("final_policy_metrics")):
        y = 186 + j * 72
        share = int(row["n_retained"]) / int(row["n_total"])
        body.extend(
            [
                text(40, y, row["mode"], 22, ink, True),
                rect(218, y - 21, 245, 24, "#dde8ec"),
                rect(218, y - 21, 245 * share, 24, teal),
                text(553, y, format(int(row["n_retained"]), ","), 22, teal, True, True),
                text(
                    727,
                    y,
                    format(float(row["review_reduction"]), ".2%"),
                    22,
                    ink,
                    True,
                    True,
                ),
                text(
                    952,
                    y,
                    row["sar_retained"] + " / " + row["sar_positive_denominator"],
                    22,
                    ink,
                    True,
                    True,
                ),
            ]
        )
    return chart(
        "How much review does each policy retain?",
        "Evaluation  /  4,000 synthetic alerts  /  Shared Random Forest scores",
        body,
        "Bar length shows the share retained. Coverage adds 456 reviews over Balanced with the same SAR capture.",
    )


def reliance():
    body = []
    data = table("permutation_summary")[:6]
    for j, row in enumerate(data):
        drop = float(row["mean_ap_decrease"])
        y = 136 + j * 43
        body.extend(
            [
                text(40, y, row["feature"], 18, ink, True),
                rect(312, y - 16, 500, 18, "#dde8ec"),
                rect(312, y - 16, drop / 0.25 * 500, 18, teal),
                text(946, y, format(drop, ".4f"), 19, ink, True, True),
            ]
        )
    return chart(
        "Which predictors did the forest rely on?",
        "Development  /  Mean drop in average precision after permutation  /  Six largest values",
        body,
        "Each bar averages 10 shuffles in each of five validation folds. The scale runs from 0 to 0.25 AP units.",
    )


def main(write):
    for name, render in [("policy_tradeoffs", policies), ("reliance", reliance)]:
        p = ROOT / (name + ".svg")
        content = render().encode()
        if write:
            p.write_bytes(content)
        if p.read_bytes() != content:
            raise SystemExit("Figure mismatch " + name)
        print("PASS", name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write", action="store_true", help="Regenerate both result figures"
    )
    main(parser.parse_args().write)
