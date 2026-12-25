"""Source-backed visual audit of a known development miss, with no benchmark prose."""

from research.v05.discordance import ANCHORS
from research.v05.figures import APRICOT, GRAY, LIGHT, MINT, TRACK
from research.v05.public import ensure


def trace(figure, small, data):
    panels = data["clue"]
    kinds = ("v05", "intact", "fine")
    widths = {"2": 5691, "12": 6115, "51": 5984}
    labels = ("Entry rule", "Event", "Second account")
    f = figure(
        small,
        683,
        "LongBench 466 · source coverage",
        "Three original passages in source byte coordinates. Each track shows retained bytes "
        "for v0.5, Intact and Fine. Both v0.5 and Intact lost the event. "
        "Fine retained a separate explanation of how the event happened.",
    )
    f.svg.insert(-1, LIGHT)
    m = f.m
    f.text(m, 29, "LONGBENCH V2    /    466", 15, GRAY, mono=True)
    f.text(m, 65, "Which clues survived?", 24 if small else 30)
    f.rect(m, 88, 16, 10, MINT)
    f.text(m + 24, 98, "Retained", 15)
    f.rect(m + 121, 88, 16, 10, APRICOT)
    f.text(m + 145, 98, "Clue location", 15)
    low = m + 69
    high = f.right - (52 if small else 75)
    for j, idx in enumerate((1, 0, 2)):
        group, a, b = ANCHORS[466][idx]
        k = str(group)
        size = widths[k]
        top = 126 + 163 * j
        f.line(m, top, f.right, top)
        f.text(m, top + 25, f"{labels[j]} · read {k}", 16)
        f.text(f.right, top + 25, f"{size:,} bytes", 15, GRAY, "end")

        def x(offset, size=size):
            ensure(0 <= offset <= size)
            return low + (high - low) * offset / size

        f.rect(x(a), top + 39, x(b) - x(a), 6, APRICOT)
        for pos, (method, label) in enumerate(zip(kinds, ("v0.5", "Intact", "Fine"), strict=True)):
            mid = top + 64 + 32 * pos
            f.text(m, mid + 5, label, 15)
            f.rect(low, mid - 6, high - low, 12, TRACK)
            for left, right in panels[method]["kept"].get(k, []):
                f.rect(x(left), mid - 6, x(right) - x(left), 12, MINT)
            for offset in (a, b):
                f.rect(x(offset) - 0.8, mid - 11, 1.6, 22, APRICOT)
            seen = panels[method]["coverage"][idx]
            f.text(
                f.right, mid + 5, "Yes" if seen else "No", 15, MINT if seen else GRAY, "end", True
            )
    f.line(m, 616, f.right, 616)
    f.text(m, 641, "Each bar spans one original passage.", 15, GRAY)
    f.text(m, 664, "A hit requires the entire marked range.", 15, GRAY)
    return f.finish()
