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
