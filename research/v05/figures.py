"""Compact SVG views for the v0.5 public scorecards. Only numeric inputs."""

from research.v05.public import ARMS, ensure
from research.v05.tables_public import LABELS, pc

MINT = "#86EFCA"
APRICOT = "#E8A87C"
GRAY = "#989CA5"
TRACK = "#2B2D31"
LIGHT = """<style>@media(prefers-color-scheme:light){
rect[fill="#0D0E10"]{fill:#fafbfa} text[fill="#F2F2F3"]{fill:#18211e}
[fill="#989CA5"]{fill:#45504e} rect[fill="#2B2D31"]{fill:#dedfdf}
[fill="#86EFCA"]{fill:#006950} [fill="#E8A87C"]{fill:#9b4000}
path[stroke="#2B2D31"]{stroke:#ccd4d0} path[stroke="#F2F2F3"]{stroke:#18211e}}</style>"""


def compare_caps(figure, small, base, pressure):
    """Full-denominator accuracy plus cost per success at both caps."""
    f = figure(
        small,
        653 if small else 599,
        "LongBench v2 · forced choice",
        "503 items per arm. Each pair of bars shows absolute accuracy at 4,096 and 2,048 local tokens. Missing decisions receive zero. Standalone dollar cost includes selection and reading.",
    )
    f.svg.insert(-1, LIGHT)
    m = f.m
    f.text(m, 28, "LONGBENCH V2    /    503 ITEMS", 15, GRAY, mono=True)
    f.text(m, 63, "Accuracy and cost", 24 if small else 30)
    f.text(m, 91, "4,096 tokens", 15, MINT)
    f.text(m + 130, 91, "2,048 tokens", 15, APRICOT)
    f.text(m, 128, "Accuracy", 15, GRAY)
    f.text(f.right, 128, "USD / correct", 15, GRAY, "end")
    top = 144
    width = f.right - m - (191 if small else 265)
    for i, k in enumerate(ARMS):
        y = top + i * (94 if small else 84)
        f.line(m, y, f.right, y)
        f.text(m, y + 22, LABELS[k], 16)
        for j, (src, color) in enumerate(((base, MINT), (pressure, APRICOT))):
            row = src["arms"][k]
            ensure(row["assigned"] == 503)
            score = row["quality"]
            cost = row["per_accepted_usd"]
            mid = y + 40 + 22 * j
            f.rect(m, mid - 5, width, 10, TRACK)
            f.rect(m, mid - 5, width * score, 10, color)
            f.text(m + width + 12, mid + 5, pc(score), 15, color, mono=True)
            f.text(
                f.right, mid + 5, f"{cost:.6f}" if cost is not None else "—", 15, color, "end", True
            )
    bottom = top + 5 * (94 if small else 84)
    f.text(m, bottom + 10, "Scale 0 to 100%. Missing earns zero.", 15, GRAY)
    return f.finish()


def scaling(figure, small, report):
    bands = report["strata"]["l"]
    keys = sorted(bands, key=int)
    height = 153 + len(keys) * (160 if small else 148)
    f = figure(
        small,
        height,
        "RULER by context length",
        "Upstream task score including missing responses. Each row compares a single method on exactly the same items within its length band.",
    )
    f.svg.insert(-1, LIGHT)
    m = f.m
    f.text(m, 30, "RULER    /    LOCAL MLX READER", 15, GRAY, mono=True)
    f.text(m, 65, "Score by input length", 23 if small else 29)
    f.text(m, 91, "13 task variants per length", 15, GRAY)
    for i, band in enumerate(keys):
        group = bands[band]["arms"]
        y = 113 + i * (160 if small else 148)
        f.line(m, y, f.right, y)
        f.text(m, y + 24, f"{band}K", 17)
        f.text(f.right, y + 24, f"{group['v05']['assigned']} items", 15, GRAY, "end")
        s = m + (110 if small else 165)
        width = f.right - s - (76 if small else 123)
        for j, k in enumerate(ARMS):
            score = group[k]["quality"]
            pos = y + 45 + 20 * j
            color = MINT if k == "v05" else APRICOT if k == "bm25" else GRAY
            f.text(m, pos + 5, LABELS[k], 15)
            f.rect(s, pos - 4, width, 8, TRACK)
            f.rect(s, pos - 4, width * score, 8, color)
            f.text(f.right, pos + 5, pc(score), 15, color, "end", True)
    f.text(m, height - 19, "Official score, 0 to 100%. Missing = 0.", 15, GRAY)
    return f.finish()


def local_panel(figure, small, report, window):
    """Two independent scales. Neither elapsed time nor tokens claim a cash benefit."""
    import math

    arms = report["arms"]
    order = ("full", "bm25", "v05")
    n = arms["full"]["assigned"]
    display = {"full": "Full context", "bm25": "BM25 + Qwen", "v05": "Jev + Qwen"}
    times = {
        k: v["scenarios"]["metered"] / 1e9 / v["accepted"] if v["accepted"] else None
        for k, v in arms.items()
    }
    maximum = max(10, math.ceil(max((v or 0) for v in times.values()) / 10) * 10)
    f = figure(
        small,
        504,
        f"Qwen · {window}K matched inputs",
        f"{n} items for each arm. Top bars show the number correct. Lower bars show attributed seconds per correct answer, including selection and a share of measured startup and idle time. No hourly charge was paid.",
    )
    f.svg.insert(-1, LIGHT)
    m = f.m
    f.text(m, 28, f"QWEN    /    {window}K WINDOW    /    {n} ITEMS", 15, GRAY, mono=True)
    f.text(m, 65, "Accuracy and time", 26 if small else 30)
    f.text(m, 92, "One output token per question", 15, GRAY)
    for j, (label, unit, color) in enumerate(
        (
            ("Correct answers", f"0 to {n}", MINT),
            ("Seconds per correct", f"0 to {maximum} s", APRICOT),
        )
    ):
        y = 127 + j * 170
        f.text(m, y, label, 17)
        f.text(f.right, y, unit, 15, GRAY, "end")
        f.line(m, y + 14, f.right, y + 14)
        start = m + (118 if small else 177)
        width = f.right - start - (73 if small else 127)
        for i, k in enumerate(order):
            mid = y + 39 + i * 35
            r = arms[k]
            ensure(r["assigned"] == n)
            t = times[k]
            fraction = r["quality"] if j == 0 else (t or 0) / maximum
            value = f"{r['accepted']}/{n}" if j == 0 else ("—" if t is None else f"{t:.1f}")
            f.text(m, mid + 5, display[k], 15)
            f.rect(start, mid - 6, width, 12, TRACK)
            f.rect(start, mid - 6, width * fraction, 12, color)
            f.text(f.right, mid + 5, value, 15, color, "end", True)
    f.line(m, 435, f.right, 435)
    f.text(m, 460, "Time includes selection and setup.", 15, GRAY)
    f.text(m, 483, "No hourly fee was paid.", 15, GRAY)
    return f.finish()
