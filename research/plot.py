"""Graphite figures from verified local records. Standard-library SVG, no remote assets."""

import argparse
import asyncio
import json
from base64 import b64encode
from html import escape
from pathlib import Path

from pilot.replay import recording, report
from research.controls import compact, word_overlap
from research.controls.fixtures import LABELS, cases

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "evidence"
BG, SURFACE, EDGE = "#0D0E10", "#16171A", "#2B2D31"
TEXT, SUB, KEPT, LOST, BASE = "#F2F2F3", "#989CA5", "#86EFCA", "#E8A87C", "#737780"


def font(name):
    return b64encode((ROOT / f"research/fonts/{name}.woff2").read_bytes()).decode()


class Figure:
    def __init__(self, small, height, title, desc):
        self.small = small
        self.w = 360 if small else 840
        self.m = 17 if small else 28
        self.right = self.w - self.m
        self.svg = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{height}" viewBox="0 0 {self.w} {height}" role="img" aria-labelledby="title description">',
            f'<title id="title">{escape(title)}</title><desc id="description">{escape(desc)}</desc>',
            "<metadata>Geist subsets. Copyright 2024 The Geist Project Authors. SIL Open Font License 1.1. See research/fonts/OFL.txt.</metadata>",
            "<style>",
            "@font-face{font-family:GraphiteSans;src:url(data:font/woff2;base64,"
            + font("sans")
            + ') format("woff2");font-weight:500}',
            "@font-face{font-family:GraphiteMono;src:url(data:font/woff2;base64,"
            + font("mono")
            + ') format("woff2");font-weight:400}',
            'text{font-family:GraphiteSans,"Geist Sans",Geist,-apple-system,BlinkMacSystemFont,"Segoe UI",Arial,sans-serif;font-weight:500;font-variant-numeric:tabular-nums}',
            '.n{font-family:GraphiteMono,"Geist Mono",ui-monospace,SFMono-Regular,Consolas,"Liberation Mono",monospace;font-weight:400}',
            "</style>",
        ]
        self.rect(0, 0, self.w, height, BG)

    def text(self, x, y, label, size=15, color=TEXT, align="start", mono=False):
        size = max(size, 15 if self.small else 14)
        css = ' class="n"' if mono else ""
        self.svg.append(
            f'<text x="{x:g}" y="{y:g}" font-size="{size}" fill="{color}" text-anchor="{align}"{css}>{escape(str(label))}</text>'
        )

    def line(self, x, y, a, b, color=EDGE, width=1, dash=""):
        style = f' stroke-dasharray="{dash}"' if dash else ""
        self.svg.append(
            f'<path d="M{x:g} {y:g}L{a:g} {b:g}" stroke="{color}" stroke-width="{width}" fill="none"{style}/>'
        )

    def rect(self, x, y, w, h, fill, stroke="none", sw=1):
        self.svg.append(
            f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>'
        )

    def dot(self, x, y, c, r=3):
        self.svg.append(f'<circle cx="{x:g}" cy="{y:g}" r="{r:g}" fill="{c}" stroke="{BG}"/>')

    def mark(self, x, y, hit):
        if hit:
            self.line(x - 5, y, x - 1, y + 4, BG, 2)
            self.line(x - 1, y + 4, x + 6, y - 4, BG, 2)
        else:
            self.line(x - 4, y - 4, x + 4, y + 4, LOST, 1.8)
            self.line(x - 4, y + 4, x + 4, y - 4, LOST, 1.8)

    def finish(self):
        return "\n".join([*self.svg, "</svg>", ""])


def history(small, case, row):
    """One equal column per source block. All picks come from the v1 replay."""
    source, code = LABELS[case.name][0]
    blocks = [b.id for b in case.history]
    pos = blocks.index(source) + 1
    f = Figure(
        small,
        340 if small else 318,
        case.task,
        f"{code} is in block {pos} of {len(blocks)}. Recency keeps the last note. Recorded Jev keeps the code.",
    )
    m, r = f.m, f.right
    f.text(
        m,
        29,
        "INTERNAL  /  MIDDLE" if small else "INTERNAL FIXTURE   /   MIDDLE     ·     RECORDED JEV",
        13,
        SUB,
        mono=True,
    )
    f.text(r, 29, f"CAP {row['cap']} TOKENS", 13, TEXT, "end", True)
    f.text(m, 62 if small else 67, case.task, 18 if small else 26)
    f.line(m, 79 if small else 89, r, 79 if small else 89)
    left = m if small else 163
    end = r if small else 698
    gap = 4 if small else 6
    width = (end - left + gap) / len(blocks) - gap
    if not small:
        f.text(m, 117, "History", 14, SUB)
        f.text(r, 117, "Tokens", 14, SUB, "end")
        for i in range(len(blocks)):
            f.text(
                left + i * (width + gap) + width / 2,
                117,
                f"{i + 1:02}",
                14,
                KEPT if i + 1 == pos else SUB,
                "middle",
                True,
            )
    for j, (name, key) in enumerate(
        [("Original", None), ("Recency", "recency"), ("Jev 1.16.0", "jev")]
    ):
        result = row["policies"].get(key)
        selected = blocks if result is None else result["selection"]
        amount = row["before"] if result is None else result["after"]
        y = 117 + j * 64 if small else 132 + j * 43
        baseline = y - 9 if small else y + 20
        f.text(m, baseline, name, 15 if small else 17)
        f.text(
            r,
            baseline,
            str(amount) + (" tokens" if small else ""),
            14 if small else 17,
            TEXT,
            "end",
            True,
        )
        h = 23 if small else 28
        for i, block in enumerate(blocks):
            x = left + i * (width + gap)
            active = block in selected
            if block == source:
                f.rect(x, y, width, h, KEPT if active else SURFACE, "none" if active else LOST, 1.7)
                if j == 0 and small:
                    f.text(x + width / 2, y + 16, f"{pos:02}", 13, BG, "middle", True)
                else:
                    f.mark(x + width / 2, y + h / 2, active)
            elif active:
                f.rect(x, y, width, h, SURFACE if j == 0 and small else BASE, BASE)
                if j == 0 and small:
                    f.text(x + width / 2, y + 16, f"{i + 1:02}", 13, SUB, "middle", True)
            else:
                f.rect(x, y, width, h, SURFACE, EDGE)
    f.line(m, 284 if small else 263, r, 284 if small else 263)
    y = 316 if small else 296
    f.text(
        m,
        y,
        "Recency missed it" if small else f"Recency lost block {pos:02}",
        15 if small else 17,
        LOST,
    )
    f.text(
        r,
        y,
        f"Jev kept {code}" if small else f"Jev kept block {pos:02}   /   {code}",
        15 if small else 17,
        KEPT,
        "end",
    )
    return f.finish()


def matrix(small, rows):
    f = Figure(
        small,
        512 if small else 535,
        "Matched-budget evidence retention",
        "One mark per method and case. A filled check means every clue remained. A crossed outline means at least one was lost.",
    )
    m, r = f.m, f.right
    f.text(m, 28, "INTERNAL   /   ORIGINAL CAPS", 13, SUB, mono=True)
    f.text(m, 59, "Which inputs kept every clue?", 19 if small else 24)
    columns = [146, 201, 255, 316] if small else [287, 435, 575, 737]
    methods = ["recency", "overlap", "jev-recorded", "overlap+query"]
    titles = (
        ["Recent", "Words", "Jev", "Words+"]
        if small
        else ["Recency", "Word overlap", "Jev 1.16.0", "Words + query"]
    )
    split = 282 if small else 655
    f.line(split, 78, split, 445 if small else 467)
    f.text(
        columns[1],
        91,
        "v1 · fixed windows" if small else "v1   /   Fixed windows · recorded Jev",
        13 if small else 15,
        SUB,
        "middle",
    )
    f.text(columns[-1], 91, "v2" if small else "v2 · local", 13 if small else 15, SUB, "middle")
    for x, label in zip(columns, titles, strict=True):
        f.text(x, 116, label, 13 if small else 16, TEXT, "middle")
    f.text(m, 116, "Case", 13 if small else 16, SUB)
    y = 143
    totals = [0] * len(methods)
    for row in rows:
        f.line(m, y - 12, r, y - 12)
        name = row["case"] + (" *" if row["case"] in ("protected", "fits") else "")
        f.text(m, y + 5, name, 13 if small else 15, TEXT, mono=True)
        for i, (x, method) in enumerate(zip(columns, methods, strict=True)):
            hit = row["methods"][method][0] == row["required"]
            totals[i] += hit
            f.rect(x - 11, y - 7, 22, 14, KEPT if hit else BG, "none" if hit else LOST, 1.4)
            f.mark(x, y, hit)
        y += 24 if small else 26
    f.line(m, y - 12, r, y - 12)
    f.text(m, y + 9, "All clues", 14 if small else 17)
    for x, score in zip(columns, totals, strict=True):
        f.text(x, y + 9, f"{score}/{len(rows)}", 13 if small else 17, TEXT, "middle", True)
    if small:
        f.text(m, y + 33, "Words+ adds a window. Jev is recorded.", 13, SUB)
        f.text(m, y + 54, "* No scoring needed.", 13, SUB)
    else:
        f.text(
            m, y + 46, "* No scoring needed. All methods used the same per-case input cap.", 15, SUB
        )
    return f.finish()


def log_gap(small, case, original, enhanced):
    source, clue = LABELS[case.name][0]
    raw = next(b.text for b in case.history if b.id == source).encode()
    start = raw.index(clue.encode())
    n = len(raw)
    f = Figure(
        small,
        337 if small else 324,
        "One error falls between windows",
        f"The tool log has {n} bytes. The clue begins at {start}. The v1 excerpt misses it. A local query window recovers it.",
    )
    m, r = f.m, f.right
    f.text(m, 28, "INTERNAL   /   LOG-GAP", 13, SUB, mono=True)
    f.text(r, 28, f"CAP {case.budget}", 13, TEXT, "end", True)
    f.text(m, 60, "Where the error disappeared", 18 if small else 24)

    def x(i):
        return m + i * (r - m) / n

    y0 = 135 if small else 124
    for j, (name, selection, after) in enumerate(
        (
            ("v1   Recorded Jev", original["selection"][source], original["after"]),
            ("v2   Local words + query", enhanced.audit[1].retained, enhanced.after),
        )
    ):
        y = y0 + j * (84 if small else 87)
        f.text(m, y - 10, name, 14 if small else 16)
        f.text(r, y - 10, f"{after} tokens", 13 if small else 15, TEXT, "end", True)
        f.rect(m, y, r - m, 20, SURFACE, EDGE)
        for i, k in selection:
            f.rect(x(i), y, x(k) - x(i), 20, KEPT if i <= start < k else BASE)
        hit = any(i <= start and start + len(clue.encode()) <= k for i, k in selection)
        if not hit:
            f.rect(x(start) - 4, y - 3, 8, 26, "none", LOST, 1.6)
        f.text(
            m,
            y + 39,
            "Error recovered" if hit else "Error omitted",
            14 if small else 15,
            KEPT if hit else LOST,
        )
    f.line(m, 81, r, 81)
    f.line(m, 277 if small else 270, r, 277 if small else 270)
    f.text(
        m,
        301 if small else 300,
        f"{clue}" if small else f"{clue}   /   bytes [{start}, {start + len(clue)}) of {n:,}",
        14 if small else 16,
        TEXT,
        mono=True,
    )
    if small:
        f.text(m, 322, f"Bytes [{start}, {start + len(clue)}) of {n:,}", 13, SUB, mono=True)
    return f.finish()


def quality(small, points):
    f = Figure(
        small,
        753 if small else 411,
        "Retention across budgets and the observed frontier",
        "Only offline local methods on the twelve project fixtures. The frontier compares total tokens with the number of cases retaining every clue.",
    )
    by = {(p["method"], p["level"]): p for p in points}
    m = f.m
    panel = 326 if small else 367
    f.text(
        m,
        28,
        "INTERNAL  /  LOCAL ONLY"
        if small
        else "INTERNAL FIXTURES   /   LOCAL METHODS ONLY     ·     NO JEV CURVE",
        13,
        SUB,
        mono=True,
    )
    f.text(m, 63, "Retention by budget", 20 if small else 22)
    f.text(m, 88, "Cases retaining every clue", 14 if small else 15, SUB)
    start = m + 25
    end = m + (194 if small else 221)

    def y(n):
        return 324 - 17 * n

    for n in (0, 3, 6, 9, 12):
        f.line(start, y(n), end, y(n))
        f.text(start - 10, y(n) + 4, n, 13, SUB, "end", True)
    levels = ("1/8", "1/4", "1/2", "3/4")
    xs = [start, start + (end - start) * 0.2, start + (end - start) * 0.6, end]
    for px, label in zip(xs, ("12.5", "25", "50", "75"), strict=True):
        f.text(px, 349, label, 13, SUB, "middle", True)
    f.text(end + 14, 349, "% optional", 13, SUB)
    f.text(m, 384, "Full history retains all 12 cases.", 14 if small else 15, SUB)
    for method, name, c, dash in [
        ("suffix", "Strict suffix", SUB, "2 3"),
        ("recency", "Recency", SUB, ""),
        ("recency+query", "Recent + query", TEXT, "5 3"),
        ("overlap", "Lexical", KEPT, "5 3"),
        ("overlap+query", "Lexical + query", KEPT, ""),
    ]:
        a = None
        for px, key in zip(xs, levels, strict=True):
            value = by[method, key]["all"]
            if (
                method.startswith("overlap")
                and value != by[method.replace("overlap", "bm25"), key]["all"]
            ):
                raise ValueError("lexical methods need separate labels")
            if a:
                f.line(*a, px, y(value), c, 2, dash)
            a = px, y(value)
            f.dot(px, y(value), c, 3.5)
        dy = {"suffix": 8, "recency+query": -8, "overlap": 4, "overlap+query": -4}.get(method, 0)
        f.text(end + 12, y(value) + 5 + dy, name, 13 if small else 14, c)
    if small:
        f.line(m, 403, f.right, 403)
    else:
        f.line(424, 48, 424, 384)
    ox = m if small else 453
    oy = 354 if small else 0
    f.text(ox, oy + 79 if small else 63, "Quality vs. actual size", 20 if small else 22)
    f.text(
        ox,
        oy + 105 if small else 88,
        "Total tokens / cases with all clues",
        14 if small else 15,
        SUB,
    )

    def rx(tokens):
        return ox + 24 + (tokens - 2500) * (panel - 40) / 7000

    def ry(n):
        return oy + 324 - (15 if small else 16) * n

    for n in (0, 3, 6, 9, 12):
        f.line(ox + 24, ry(n), ox + panel - 16, ry(n))
        f.text(ox + 14, ry(n) + 4, n, 13, SUB, "end", True)
    for tick in (3000, 5000, 7000, 9000):
        f.text(rx(tick), oy + 349, f"{tick // 1000}k", 13, SUB, "middle", True)
    unique = {(p["tokens"], p["all"], p["frontier"]) for p in points if p["frontier"] is not None}
    for tokens, n, front in sorted(unique, key=lambda t: (t[2], t[0], t[1])):
        f.dot(rx(tokens), ry(n), KEPT if front else BASE, 4.8 if front else 3.6)
    best = sorted((t, n) for t, n, front in unique if front)
    for (t, n), dx, dy in [(best[0], 11, 22), (best[-2], 9, -8), (best[-1], -12, -11)]:
        f.text(rx(t) + dx, ry(n) + dy, f"{t:,}/{n}", 13, KEPT, "end" if dx < 0 else "start", True)
    f.dot(ox + 4, oy + 379, KEPT, 5)
    f.text(ox + 16, oy + 384, "Frontier", 14, KEPT)
    f.dot(ox + 105, oy + 379, BASE, 4)
    f.text(ox + 117, oy + 384, "Dominated", 14, SUB)
    f.text(ox + panel - 6, oy + 384, "Tokens", 13, SUB, "end", True)
    return f.finish()


def boundary(small, grid):
    valid = [g for g in grid if "excluded" not in g]
    sample = next(g for g in valid if (g["width"], g["offset"], g["side"]) == (128, 64, "left"))
    joint = [sum(all(g[k]) for g in valid) for k in ("original", "proposal")]
    target = [sum(g[k][0] for g in valid) for k in ("original", "proposal")]
    n = len(valid)
    f = Figure(
        small,
        545 if small else 345,
        "Moving a window can lose a dependency",
        f"In {n} placements, moving the window increased target hits from {target[0]} to {target[1]}. Joint coverage fell from {joint[0]} to {joint[1]}.",
    )
    m, r = f.m, f.right
    f.text(m, 28, "V4   /   WINDOW PLACEMENT", 14, SUB, mono=True)
    f.text(m, 63, "A match can cost a dependency", 19 if small else 26)
    f.line(m, 81, r, 81)
    end = r if small else 469
    start = sample["fixed"][1][0]
    stop = sample["moved"][1][1]

    def x(i):
        return m + (i - start) * (end - m) / (stop - start)

    f.text(m, 111, "Dependency", 15)
    f.text(x(sample["labels"][0][0] + 16), 111, "Target", 15, align="middle")
    for a, b in sample["labels"]:
        for pos in (x(a), x(b)):
            for y in (120, 191):
                f.line(pos, y, pos, y + 43, BASE, 1, "2 4")
    for y, kind, label in [(131, "fixed", "Fixed"), (202, "moved", "Shifted")]:
        s, e = sample[kind][1]
        f.rect(m, y, end - m, 27, SURFACE)
        f.rect(x(s), y, x(e) - x(s), 27, EDGE, BASE)
        for a, b in sample["labels"]:
            f.rect(x(a), y + 4, x(b) - x(a), 19, LOST)
            left, right = max(a, s), min(b, e)
            if left < right:
                f.rect(x(left), y + 4, x(right) - x(left), 19, KEPT)
        f.text(m, y + 47, label, 15)
        f.text(end, y + 47, f"[{s}, {e})", 15, SUB, "end", True)
    f.dot(m + 5, 279, KEPT, 5)
    f.text(m + 17, 284, "Retained", 15, SUB)
    f.dot(m + 117, 279, LOST, 5)
    f.text(m + 129, 284, "Omitted", 15, SUB)
    f.text(m, 311, "Middle window in source bytes", 15, SUB)
    ox, oy = (m, 234) if small else (521, 0)
    if small:
        f.line(m, 330, r, 330)
    else:
        f.line(495, 102, 495, 318)
    f.text(ox, oy + 124, f"Across {n} placements", 18)
    for row, (title, values) in enumerate([("Target intact", target), ("Both intact", joint)]):
        y = oy + 157 + 87 * row
        f.text(ox, y, title, 15)
        for j, name in enumerate(["Fixed", "Shifted"]):
            q = y + 24 + j * 25
            f.text(ox, q, name, 15, SUB)
            length = r - ox - 113
            f.rect(ox + 73, q - 10, length, 9, EDGE)
            f.rect(
                ox + 73, q - 10, length * values[j] / n, 9, KEPT if values[j] >= values[0] else LOST
            )
            f.text(r, q, values[j], 15, TEXT, "end", True)
    return f.finish()


def joint(small, record):
    """A feasibility result, not a recall estimate. Show all four related families."""
    from .preflight import summary

    cases = record["cases"]
    counts = summary(cases)
    if counts != record["summary"] or counts["false_refusal"] or counts["missed_infeasible"]:
        raise ValueError("preflight result inconsistent")
    rows = [r for c in cases for r in c["rows"]]
    if not all(r["marginal"] for r in rows):
        raise ValueError("individual visibility changed")
    total, failed = len(rows), counts["marginal_only"]
    f = Figure(
        small,
        465 if small else 330,
        "Visible separately, missing together",
        f"All {total} constructed pairs are individually visible. {failed} pairs cannot fit in one legal handoff.",
    )
    m, r = f.m, f.right
    f.text(
        m,
        30,
        "V9  /  RANGE CHECKS" if small else "V9   /   CONSTRUCTED RANGE CHECKS",
        14,
        SUB,
        mono=True,
    )
    f.text(r, 30, "0 SENT" if small else "NO INFERENCE", 14, SUB, "end", True)
    f.text(
        m, 64, "When two facts won't fit" if small else "Visible separately, missing together", 25
    )
    if small:
        f.text(m, 94, f"All {total} pairs visible separately.", 16, SUB)
        f.text(m, 117, f"{failed} cannot fit together.", 16, LOST)
    else:
        f.text(
            m,
            92,
            f"All {total} pairs have both spans in view. For {failed}, no single legal handoff can carry both.",
            16,
            SUB,
        )
    y = 147 if small else 124
    for x, color, label in [(m, KEPT, "Can fit"), (m + 115, LOST, "Cannot fit")]:
        f.rect(x, y - 11, 12, 12, color)
        f.text(x + 20, y, label, 15)
    if not small:
        f.text(r, y, "FIT  /  TOTAL", 14, SUB, "end", True)
    for i, (key, title) in enumerate(
        (
            ("same", "One log"),
            ("parallel", "Parallel results"),
            ("separate", "Separate tools"),
            ("protected", "Rule and log"),
        )
    ):
        items = [row for row in rows if row["family"] == key]
        n = len(items)
        accepted = sum(row["accepted"] for row in items)
        if n != 108:
            raise ValueError("family grid changed")
        y = (185 + 61 * i) if small else (162 + 37 * i)
        x = m if small else 215
        width = (r - x) if small else (r - x - 137)
        fit = width * accepted / n
        f.text(m, y, title, 16)
        f.text(r, y, f"{accepted} / {n}", 15, TEXT, "end", True)
        top = y + 10 if small else y - 13
        f.rect(x, top, fit, 16, KEPT)
        if fit < width:
            f.rect(x + fit, top, width - fit, 16, LOST)
            f.line(x + fit, top, x + fit, top + 16, BG, 2)
    f.line(m, 414 if small else 294, r, 414 if small else 294)
    f.text(
        m,
        444 if small else 317,
        "Feasibility only. No ranking tested."
        if small
        else "Even when both spans fit, the ranking and final packing can leave one out.",
        15,
        SUB,
    )
    return f.finish()


def release(small, report):
    rows = report["summary"]["all"]
    methods = (
        ("split", "Jev split"),
        ("joint", "Jev joint"),
        ("lookup", "Signed lookup"),
        ("full", "Full history"),
    )
    f = Figure(
        small,
        489 if small else 375,
        "Which evidence supported the right action?",
        "128 synthetic release decisions. Split scoring made eight false approvals. Joint scoring, a signed lookup and full history tied. Lookup cost least of the three.",
    )
    m, r = f.m, f.right
    f.text(m, 30, "V30  /  RELEASE DECISIONS", 15, SUB, mono=True)
    f.text(r, 30, "N = 128" if small else "128 SYNTHETIC UPDATES", 15, SUB, "end", True)
    f.text(
        m,
        65,
        "Three policies tied at 128/128" if small else "Three policies tied on correct actions",
        20 if small else 26,
    )
    f.line(m, 85, r, 85)
    cost_max = max(rows[k]["logical_nano"] for k, _ in methods)
    if not small:
        for x, label in [
            (m, "Policy"),
            (184, "Correct out of 128"),
            (446, "False approvals"),
            (603, "Estimated cost in USD"),
        ]:
            f.text(x, 116, label, 15, SUB)
    for i, (key, name) in enumerate(methods):
        cell = rows[key]
        good = cell["correct"]
        unsafe = cell["false_proceed"]
        cost = cell["logical_nano"]
        cost_text = f"${cost / 1e9:.6f}"
        y = 111 + 83 * i if small else 154 + 45 * i
        f.text(m, y, name, 17)
        if small:
            f.text(r, y, f"{good}/128 correct", 15, KEPT if good == 128 else TEXT, "end", True)
            f.rect(m, y + 13, r - m, 6, EDGE)
            f.rect(m, y + 13, (r - m) * good / 128, 6, KEPT)
            f.text(m, y + 45, f"{unsafe} false approvals", 15, LOST if unsafe else SUB)
            f.text(r, y + 45, cost_text, 16, TEXT, "end", True)
        else:
            f.rect(184, y - 11, 177, 10, EDGE)
            f.rect(184, y - 11, 177 * good / 128, 10, KEPT)
            f.text(414, y, good, 17, TEXT, "end", True)
            f.text(497, y, unsafe, 17, LOST if unsafe else SUB, "middle", True)
            f.rect(603, y - 11, 95, 10, EDGE)
            f.rect(603, y - 11, 95 * cost / cost_max, 10, SUB)
            f.text(r, y, cost_text, 16, TEXT, "end", True)
    f.line(m, 422 if small else 316, r, 422 if small else 316)
    if small:
        f.text(m, 449, "Full history exceeds the input cap.", 15, SUB)
        f.text(m, 472, "Estimated USD for all 128 decisions.", 15, SUB)
    else:
        f.text(
            m,
            350,
            "Full history exceeds the cap. Each estimate uses recorded input at $0.021 per million tokens.",
            15,
            SUB,
        )
    return f.finish()


def queries(small, report):
    groups = report["strata"]
    f = Figure(
        small,
        421 if small else 322,
        "The winning method changed with the question",
        "48 literal and 48 symptom assignments, including related page layouts. Counts show all required evidence retained.",
    )
    m, r = f.m, f.right
    f.text(m, 29, "V18  /  LOG PAGES", 15, SUB, mono=True)
    f.text(r, 29, "24 DOMAINS", 15, SUB, "end", True)
    f.text(
        m,
        64,
        "Which method kept the clue?" if small else "The stronger method changed with the question",
        20 if small else 25,
    )
    f.line(m, 82, r, 82)
    for n, (letter, task) in enumerate((("A", "Exact identifier"), ("B", "Symptom description"))):
        y = 114 + 130 * n if small else 119 + 82 * n
        f.text(m, y, task, 17)
        for i, (key, label, color) in enumerate(
            (("jev", "Jev", KEPT), ("char3", "Trigrams", LOST))
        ):
            valid = [groups[f"{width}-{letter}"][key] for width in [512, 1024]]
            hits = sum(s["complete"] for s in valid)
            size = sum(s["assigned"] for s in valid)
            x = m if small else 254
            yy = y + (37 if small else 0) + i * 34
            left = x + 91
            w = r - left - 68
            f.text(x, yy, label, 16, SUB)
            f.rect(left, yy - 11, w, 10, EDGE)
            if hits:
                f.rect(left, yy - 11, w * hits / size, 10, color)
            else:
                f.line(left, yy - 14, left, yy + 2, color, 2)
            f.text(r, yy, f"{hits}/{size}", 16, color, "end", True)
    f.line(m, 353 if small else 267, r, 353 if small else 267)
    if small:
        f.text(m, 381, "Both views exposed the target.", 15, SUB)
        f.text(m, 404, "Every Jev miss kept a different page.", 15, SUB)
    else:
        f.text(
            m,
            300,
            "All 96 targets were visible. Every Jev miss kept the right exchange but chose a different page.",
            15,
            SUB,
        )
    return f.finish()


def alignment(small, report):
    """The complete 64 by 64 incidence matrix, run-length encoded by identical rows."""
    from itertools import groupby

    case = next(r for r in report["layouts"] if r["style"] == "status" and r["width"] == 1024)
    f = Figure(
        small,
        653 if small else 444,
        "What fits beside a required log entry?",
        "The aligned layout can retain every same-row pair and cannot isolate them. Shifting loses every same-row dependency. Both layouts together need nearly twice the traffic.",
    )
    m, r = f.m, f.right
    f.text(m, 28, "V36  /  PARALLEL LOGS", 15, SUB, mono=True)
    f.text(
        r,
        28,
        "64 by 64" if small else "64 ROWS PER LOG    /    1,024-BYTE PAGES",
        15,
        SUB,
        "end",
        True,
    )
    f.text(
        m,
        62,
        "Can we separate the entries?" if small else "Which pairs can fit in one handoff?",
        21 if small else 25,
    )
    f.line(m, 80, r, 80)
    comments = ("Same row kept", "Same row lost", "Both options")
    for index, (key, label) in enumerate(
        (("aligned", "Aligned"), ("shift", "Shifted"), ("both", "Both layouts"))
    ):
        rows = case["arms"][key]["rows"]
        x = m if small else m + 274 * index
        y = 137 + 152 * index if small else 144
        step = 2 if small else 3
        f.text(x + 145 if small else x, y + 42 if small else y - 20, label, 17 if small else 18)
        f.text(x + 145 if small else x, y + 69 if small else y + 219, comments[index], 15, SUB)
        f.rect(x, y, 64 * step, 64 * step, EDGE)
        offset = 0
        for line, group in groupby(rows):
            height = step * len(list(group))
            column = 0
            for tone, span in groupby(line):
                width = step * len(list(span))
                if tone != "2":
                    f.rect(x + column, y + offset, width, height, {"1": LOST, "3": KEPT}[tone])
                column += width
            offset += height
        if small:
            n = sum(s.count("1") + s.count("3") for s in rows)
            f.text(x + 145, y + 98, f"{n:,} pairs fit", 15, TEXT, mono=True)
    for x, c, name in zip(
        ([m, 119, 225] if small else [m, 238, 430]),
        (LOST, KEPT, EDGE),
        ("Paired", "Either", "Apart")
        if small
        else ("Paired only", "Either choice", "Separate only"),
        strict=True,
    ):
        y = 111 if small else 393
        f.rect(x, y - 11, 13, 13, c, BASE if c == EDGE else "none")
        f.text(x + 21, y, name, 15)
    if small:
        f.line(m, 585, r, 585)
        f.text(m, 611, "A runs down. B runs across.", 15, SUB)
        f.text(m, 634, "Same positions lie on the diagonal.", 15, SUB)
    else:
        f.text(
            m,
            425,
            "Row A runs down and row B across. The diagonal represents matching positions.",
            15,
            SUB,
        )
    return f.finish()


def linked(small, report):
    f = Figure(
        small,
        532 if small else 361,
        "V38 next-action accuracy and price",
        "Literal requests tie. On 48 paraphrases Jev achieved 47 correct, the signed join 19 and full history 45. Jev cost most per correct answer.",
    )
    m, r = f.m, f.right
    f.text(m, 30, "V38  /  NEXT ACTION", 15, SUB, mono=True)
    f.text(r, 30, "N = 96" if small else "24 CASES    /    96 DECISIONS", 15, SUB, "end", True)
    f.text(
        m,
        63,
        "Where Jev gained" if small else "The gain came from paraphrased requests",
        21 if small else 26,
    )
    f.line(m, 82, r, 82)
    start = (m, 196) if small else (179, 431)
    for x, text in zip(start, ("Literal", "Paraphrase"), strict=True):
        f.text(x, 109, text, 16, SUB)
    if not small:
        f.text(m, 109, "Selector", 15, SUB)
        f.text(r, 109, "USD / 1k correct", 15, SUB, "end")
    for j, (key, label) in enumerate(
        (("jev", "Jev"), ("join", "Signed join"), ("full", "Full history"))
    ):
        group = report["summary"]["all"][key]
        price = group["logical_nano"] / group["correct"] / 1e6
        y = 144 + j * 104 if small else 151 + j * 53
        f.text(m, y, label, 17)
        f.text(r, y, f"${price:.4f}", 16, TEXT, "end", True)
        for left, v in zip(start, ("literal", "indirect"), strict=True):
            cells = [row for row in report["rows"] if row["variant"] == v]
            series = [
                [row["arms"][key]["correct"] for row in cells if row["point"] // 2 == k]
                for k in (0, 1)
            ]
            if not all(len(s) == 24 for s in series):
                raise ValueError("missing paired action")
            step = 5 if small else 7
            for k, turn in enumerate(series):
                for index, correct in enumerate(turn):
                    x = left + index * step + (index // 6) * 4
                    top = y + (14 if small else -15) + k * 11
                    f.rect(x, top, step - 1, 9, KEPT if correct else LOST)
            correct = sum(map(sum, series))
            f.text(
                left if small else left + 192,
                y + 56 if small else y,
                f"{correct}/48",
                15,
                TEXT,
                mono=True,
            )
    y = 449 if small else 303
    f.line(m, y - 24, r, y - 24)
    for x, name, color in ((m, "Correct", KEPT), (m + 108, "Wrong or abstained", LOST)):
        f.rect(x, y - 10, 10, 10, color)
        f.text(x + 18, y, name, 15, SUB)
    if small:
        f.text(m, y + 27, "Top row before update, bottom after.", 15, SUB)
        f.text(m, y + 51, "USD per 1,000 correct classifications.", 15, SUB)
        f.text(m, y + 72, "Full history exceeds the matched cap.", 15, SUB)
    else:
        f.text(r, y, "Top row before update, bottom after.", 15, SUB, "end")
        f.text(
            m,
            y + 34,
            "Prices use measured model input. Full history exceeds the matched cap.",
            15,
            SUB,
        )
    return f.finish()


def growth(small, report):
    f = Figure(
        small,
        596 if small else 418,
        "One growing telemetry stream",
        "Of 192 requests at the final checkpoint, 128 were cache hits and 64 were newly scored. An exact repeat sent none.",
    )
    m, r = f.m, f.right
    f.text(m, 29, "V44  /  SCALE", 15, SUB, mono=True)
    f.text(
        r,
        29,
        "CAP 24,576" if small else "ONE STREAM    /    INPUT CAP 24,576",
        15,
        SUB,
        "end",
        True,
    )
    f.text(
        m,
        62,
        "How much did each step cost?"
        if small
        else "Only the appended exchanges needed new scores",
        20 if small else 24,
    )
    f.line(m, 82, r, 82)
    for x, label, color in ((m, "New calls", KEPT), (m + 135, "Cache hits", SUB)):
        f.rect(x, 100, 12, 12, color)
        f.text(x + 20, 112, label, 15, TEXT)
    if not small:
        for x, label, align in [
            (m, "Input tokens", "start"),
            (183, "Scoring slots", "start"),
            (619, "New / reused", "end"),
            (r, "Compaction", "end"),
        ]:
            f.text(x, 149, label, 15, SUB, align)
        f.line(183, 160, 183, 366)
        f.line(519, 160, 519, 366)
    for j, i in enumerate((0, 4, 5, 6, 7, 8)):
        row = report["stages"][i]
        cold, hit = row["sends"], row["hits"]
        y = 148 + j * 64 if small else 182 + j * 34
        x = m if small else 183
        w = (r - m if small else 336) / 192
        duration = row["decision_ns"] / 1e9
        f.text(m, y, "Exact repeat" if j == 5 else f"{row['before']:,}", 16, mono=True)
        f.text(
            r,
            y,
            f"{duration:.2f} s" if duration >= 1 else f"{duration * 1e3:.1f} ms",
            16,
            TEXT,
            "end",
            True,
        )
        f.text(223 if small else 619, y, f"{cold} / {hit}", 15, SUB, "end", True)
        dy = y + 12 if small else y - 11
        f.rect(x, dy, 192 * w, 9, EDGE)
        if cold:
            f.rect(x, dy, cold * w, 9, KEPT)
        if hit:
            f.rect(x + cold * w, dy, hit * w, 9, SUB)
    y = 532 if small else 398
    f.line(m, y - 26, r, y - 26)
    f.text(
        m,
        y,
        "New / reused. Same objective only."
        if small
        else "Same objective only. Timings include pacing. The terminal packet kept both required facts.",
        15,
        SUB,
    )
    if small:
        f.text(m, y + 23, "Times include deliberate pacing.", 15, SUB)
        f.text(m, y + 46, "Both final facts survived.", 15, SUB)
    return f.finish()


def catalog(small):
    from .followup_tables import result

    rows = result(53)["steps"][:5]
    f = Figure(
        small,
        452 if small else 376,
        "A rule returns. A test goes missing.",
        "Cedar. Presence of four records over five decisions. Dashed marks predate the patch. A missing smoke test must block delivery.",
    )
    x = f.m
    f.text(x, 32, "CODING   /   CEDAR", 15, KEPT, mono=True)
    f.text(x, 67, "What reached the next step?", 22 if small else 29)
    f.text(
        x,
        93,
        "Whole records in each selected packet."
        if small
        else "Five decisions from a single source. The second objective displaced the identity rule.",
        15,
        SUB,
    )
    positions = (169, 212, 255, 300) if small else (375, 480, 585, 690)
    names = (
        ("Key", "Rule", "Fix", "Test")
        if small
        else ("Identity", "Replay rule", "Final patch", "Smoke test")
    )
    for p, label in zip(positions, names, strict=True):
        f.text(p, 129, label, 15, SUB, "middle")
    if not small:
        f.text(x, 129, "Objective", 15, SUB)
        f.text(283, 129, "Source / kept", 15, SUB, "end")
    for i, (label, row) in enumerate(
        zip(("Identity", "Replay", "Return", "Patch", "Verify"), rows, strict=True)
    ):
        y = 158 + i * (46 if small else 34)
        cell = row["methods"]["jev"]
        f.line(x, y - 18, f.right, y - 18)
        f.text(x, y + 2, label, 16)
        tokens = f"{row['before']:,} / {cell['after']:,}"
        if small:
            f.text(x, y + 20, tokens, 15, SUB, mono=True)
        else:
            f.text(283, y + 2, tokens, 16, SUB, "end", True)
        for j, (name, p) in enumerate(
            zip(("identity", "precedence", "fix", "smoke"), positions, strict=True)
        ):
            py = y + (5 if small else -4)
            if i < 4 and j > 1:
                f.line(p - 5, py, p + 5, py, BASE, 1.5)
            else:
                hit = name in cell["kept"]
                if hit:
                    f.dot(p, py, KEPT, 10)
                f.mark(p, py, hit)
    foot = 388 if small else 329
    f.text(x, foot, "Check = kept    x = omitted    - = later", 15, SUB)
    f.text(
        x,
        foot + 26,
        "Smoke test missing. Handoff blocked."
        if small
        else "The final patch survived. The host blocked verification because the smoke result was absent.",
        15,
        LOST,
    )
    if small:
        f.text(x, foot + 48, "Counts show source / kept tokens.", 15, SUB)
    return f.finish()


def lineage(small):
    from .agent_tables import methods

    rows = dict(methods())
    f = Figure(
        small,
        475 if small else 387,
        "Ownership transfer under pressure",
        "Correct decisions and inference cost per thousand correct classifications. Each method was tested on 32 synthetic assignments.",
    )
    x = f.m
    f.text(x, 33, "DECISIONS   /   32 ASSIGNMENTS", 15, KEPT, mono=True)
    f.text(x, 67, "Quality and cost", 24 if small else 29)
    f.text(x, 95, "USD per 1,000 correct classifications.", 15, SUB)
    if not small:
        f.text(214, 128, "Correct decisions", 15, SUB)
        f.text(540, 128, "Inference cost per 1,000 correct", 15, SUB)
    for i, k in enumerate(
        ("Grouped Jev", "Jev joint", "Jev pages", "Issue TF-IDF", "Full", "Known path")
    ):
        d = rows[k]
        y = (133 + i * 50) if small else (157 + i * 34)
        color = KEPT if i == 0 else LOST if i == 2 else TEXT
        f.text(x, y, k, 16, color)
        cost = d["per_correct_nano"] / 1e6
        f.text(220 if small else 488, y, f"{d['correct']} / 32", 15, color, "end", True)
        f.text(f.right, y, f"${cost:.4f}", 15, color, "end", True)
        for at, length, value, offset in (
            (x if small else 214, 160 if small else 186, d["correct"] / 32, 12),
            (205 if small else 540, 138 if small else 172, cost / 0.11, 12),
        ):
            a = y + offset if small else y - 9
            f.rect(at, a, length, 7, EDGE)
            f.rect(at, a, length * value, 7, color if i in (0, 2) else BASE)
    if small:
        f.text(x, 438, "Left = correct    Right = cost", 15, SUB)
        f.text(x, 460, "Full exceeds the cap. Known IDs are ideal.", 15, SUB)
    else:
        f.text(
            x,
            367,
            "Full exceeds the matched cap. Known path assumes the right issue has already been identified.",
            15,
            SUB,
        )
    return f.finish()


def cache_return(small):
    from .correction.proof import traffic

    data = traffic()
    fig = Figure(
        small,
        560 if small else 428,
        "Fewer planned calls, conditional token savings",
        "Eight offline timelines. Filling spare request space reduced planned requests on every turn. Only the return reduced local scoring tokens.",
    )
    m, r = fig.m, fig.right
    fig.text(m, 32, "V67   /   8 TIMELINES", 15, KEPT, mono=True)
    fig.text(r, 32, "OFFLINE", 15, SUB, "end", True)
    fig.text(m, 68, "The return matters", 24 if small else 29)
    fig.text(m, 96, "Planned requests, by objective", 16, SUB)
    for x, label, col in [(m, "Current", BASE), (m + 116, "Spare space", KEPT)]:
        fig.rect(x, 116, 14, 9, col)
        fig.text(x + 21, 126, label, 15)
    if not small:
        fig.text(r, 126, "Change in local scoring tokens", 15, SUB, "end")
    fig.line(m, 145, r, 145)
    for i, (key, label) in enumerate(
        [
            ("initial", "Initial A"),
            ("append", "Append"),
            ("switch", "Switch to B"),
            ("return", "Return to A"),
        ]
    ):
        a, b = (data[k][key] for k in ("native", "fill"))
        y = 170 + i * (80 if small else 55)
        delta = b["score_local"] - a["score_local"]
        fig.text(m, y if small else y + 8, label, 16)
        fig.text(
            r,
            y if small else y + 8,
            f"{delta:+,}" + (" tokens" if small else ""),
            15,
            KEPT if delta < 0 else LOST,
            "end",
            True,
        )
        for j, (val, col) in enumerate([(a, BASE), (b, KEPT)]):
            x = m if small else 184
            base = y + (16 if small else -8) + j * 20
            width = 250 if small else 375
            fig.rect(x, base, width, 8, EDGE)
            fig.rect(x, base, width * val["misses"] / 1234, 8, col)
            fig.text(x + width + 67, base + 9, f"{val['misses']:,}", 15, TEXT, "end", True)
    y = 481 if small else 371
    fig.line(m, y - 10, r, y - 10)
    fig.text(
        m,
        y + 15,
        "2,888 to 1,774 planned calls"
        if small
        else "2,888 to 1,774 planned calls across all four stages. No provider calls were made.",
        16,
        KEPT,
    )
    fig.text(
        m,
        y + 39,
        "178,433 more tokens before return"
        if small
        else "Before returning to A, the new layout used 178,433 more local scoring tokens.",
        15,
        SUB,
    )
    if small:
        fig.text(m, y + 62, "No provider calls were made.", 15, SUB)
    return fig.finish()


def attempts(small):
    from .tables import read

    f = Figure(
        small,
        441 if small else 415,
        "Time per request",
        "Host clocks from admission through validation. Each study has its own distribution over all successful requests, including network time.",
    )
    x = f.m
    f.text(x, 32, "LATENCY   /   JEV 1.16", 15, KEPT, mono=True)
    f.text(x, 68, "Time per request", 24 if small else 29)
    f.text(x, 94, "Share of attempts in 25 ms bins.", 15, SUB)
    n = 21
    width = (f.right - x) / n
    for i, (k, label) in enumerate(((52, "Catalog"), (56, "Stream"))):
        color = KEPT if not i else LOST
        values = read(f"agent-v{k}-measured")["attempts"]
        times = read("agent-usage")["studies"][str(k)]["attempt_ns"]
        counts = [0] * n
        for r in values:
            counts[min(n - 1, r["result"]["attempt_ns"] // 25_000_000)] += 1
        y = 128 + i * (137 if small else 123)
        f.text(x, y, f"{label}  /  {len(values)}", 16, color)
        digits = "   ".join(
            f"{name} {times[field] / 1e6:.0f}"
            for name, field in (("p50", "median"), ("p95", "p95"), ("p99", "p99"))
        )
        f.text(
            x if small else f.right,
            y + 22 if small else y,
            digits + " ms",
            15,
            TEXT,
            "start" if small else "end",
            True,
        )
        a = y + (100 if small else 84)
        f.line(x, a, f.right, a)
        peak = max(counts) * 100 / len(values)
        f.text(f.right, a - 25, f"Peak {peak:.1f}%", 15, SUB, "end")
        for j, c in enumerate(counts):
            h = 100 * c / len(values)
            if c:
                f.rect(x + j * width, a - h, width - 2, h, color)
        if i:
            for j in (0, 4, 8, 12, 16, 20):
                f.text(
                    x + j * width,
                    a + 23,
                    f"{j * 25}" + ("+" if j == 20 else ""),
                    15,
                    SUB,
                    "start" if j == 0 else "end" if j == 20 else "middle",
                    True,
                )
    f.text(
        x,
        421 if small else 394,
        "Host time in ms. Last bin includes the tail."
        if small
        else "Host time in ms. The last bin includes all attempts at or above 500 ms. Queue time is separate.",
        15,
        SUB,
    )
    return f.finish()


def stage_zero(small):
    """Keep the adverse pooled threshold visible alongside the corrected run."""
    from .v05.report import FILE, FIRST, verify_artifact

    old, new = (json.loads(p.read_bytes()) for p in (FIRST, FILE))
    verify_artifact(old, initial=True)
    verify_artifact(new)
    initial, final = old["paired_summary"], new["paired_summary"]
    metrics = (
        ("Fewer misses on pin rotation", "miss_reduction", 0.5),
        ("Fewer misses across all timelines", "multi_turn_reduction", 0.5),
        ("Less unused space on large logs", "waste_reduction", 0.8),
    )
    f = Figure(
        small,
        530 if small else 476,
        "Jev v0.5 mechanical gates",
        "First and corrected v0.5 runs versus v0.4. The first pooled result missed the 50% threshold. "
        "All inputs used synthetic equal scores. Bars start at zero. Markers show thresholds.",
    )
    f.svg.insert(
        -1,
        """<style>@media(prefers-color-scheme:light){
    rect[fill="#0D0E10"]{fill:#fafbfa} text[fill="#F2F2F3"]{fill:#18211e}
    text[fill="#989CA5"]{fill:#45504e} rect[fill="#2B2D31"]{fill:#dedfdf}
    [fill="#86EFCA"]{fill:#006950} [fill="#E8A87C"]{fill:#9b4000}
    path[stroke="#F2F2F3"]{stroke:#18211e}}</style>""",
    )
    x = f.m
    f.text(x, 31, "STAGE 0A    /    OFFLINE", 15, SUB, mono=True)
    f.text(x, 64, "Where batching helped", 23 if small else 28)
    top = 102
    start = x + (87 if small else 136)
    end = f.right - (74 if small else 96)
    for n, (title, key, threshold) in enumerate(metrics):
        y = top + n * (119 if small else 107)
        f.text(x, y, title, 16 if small else 19)
        for j, (label, data) in enumerate((("First", initial), ("Revised", final))):
            value = data[key]["rotation"] if n == 0 else data[key]
            line = y + 27 + 29 * j
            color = KEPT if value >= threshold else LOST
            f.text(x, line + 5, label, 15, SUB)
            f.rect(start, line - 5, end - start, 10, EDGE)
            f.rect(start, line - 5, (end - start) * value, 10, color)
            f.text(f.right, line + 5, f"{value:.2%}", 15, color, "end", True)
        tick = start + (end - start) * threshold
        f.line(tick, y + 16, tick, y + 66, TEXT, 1.5)
        f.text(tick, y + 85, f"{threshold:.0%} gate", 14, SUB, "middle")
    bottom = top + 3 * (119 if small else 107)
    f.text(x, bottom + 7, "Reduction from v0.4, on a 0 to 100% scale.", 15, SUB)
    f.text(x, bottom + 31, "Tied scores. No task accuracy measured.", 15, SUB)
    return f.finish()


async def generate():
    from research.v05.figures import compare_caps, local_panel, scaling
    from research.v05.tables_public import get
    from research.v06.figures import trace

    v1 = await report(recording())
    data = json.loads((DATA / "local-quality-v2.json").read_bytes())
    grid = json.loads((DATA / "local-boundaries-v4.json").read_bytes())["grid"]
    original = {row["case"]: row for row in v1["cases"]}
    fixtures = {case.name: case for case in cases()}
    rows = [r for r in data["observations"] if r["level"] == "original"]
    log = fixtures["log-gap"]
    enhanced = await compact(
        log.history, log.task, log.budget, scorer=word_overlap, excerpts="query"
    )
    enhanced.verify(log.history, log.task)
    for row in rows:
        observed = original[row["case"]]["policies"]["jev"]
        if row["methods"]["jev-recorded"] != [
            observed["hits"],
            observed["after"],
            observed["stdin_sha256"],
        ]:
            raise ValueError("recording mismatch")
        if row["case"] == log.name and row["methods"]["overlap+query"][2] != enhanced.stdin_sha256:
            raise ValueError("log payload changed")
    preflight = json.loads((DATA / "jev-preflight-v9.json").read_bytes())
    decisions = json.loads((DATA / "jev-v30-analysis.json").read_bytes())
    logs = json.loads((DATA / "jev-v18-analysis.json").read_bytes())
    positions = json.loads((DATA / "jev-v36-analysis.json").read_bytes())
    links = json.loads((DATA / "jev-v38-analysis.json").read_bytes())
    stream = json.loads((DATA / "jev-v44-analysis.json").read_bytes())
    base, pressure = get("lb4096"), get("lb2048")
    qwen = get("qwen-16k")
    ruler = get("ruler-main")
    audited = json.loads((DATA / "v06-geometry.json").read_bytes())
    figures = {}
    for small in (False, True):
        version = "-mobile" if small else ""
        for name, figure in (
            ("v05-mechanics", stage_zero(small)),
            ("v05-longbench", compare_caps(Figure, small, base, pressure)),
            ("v05-qwen-16k", local_panel(Figure, small, qwen, 16)),
            ("v05-ruler", scaling(Figure, small, ruler)),
            ("v06-coverage", trace(Figure, small, audited)),
            ("history", history(small, fixtures["middle"], original["middle"])),
            ("retention", matrix(small, rows)),
            ("log-gap", log_gap(small, log, original["log-gap"]["policies"]["jev"], enhanced)),
            ("quality-v2", quality(small, data["points"])),
            ("boundary", boundary(small, grid)),
            ("joint", joint(small, preflight)),
            ("release", release(small, decisions)),
            ("queries", queries(small, logs)),
            ("alignment", alignment(small, positions)),
            ("linked", linked(small, links)),
            ("scale", growth(small, stream)),
            ("catalog", catalog(small)),
            ("lineage", lineage(small)),
            ("attempts", attempts(small)),
            ("cache-return", cache_return(small)),
        ):
            figures[f"{name}{version}.svg"] = figure
    return figures


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if any tracked SVG is stale")
    args = parser.parse_args()
    for name, svg in asyncio.run(generate()).items():
        output = DATA / name
        if args.check:
            if output.read_bytes() != svg.encode():
                parser.exit(1, f"Rebuild {name} with python -m research.plot\n")
        elif not output.exists() or output.read_bytes() != svg.encode():
            output.write_bytes(svg.encode())
