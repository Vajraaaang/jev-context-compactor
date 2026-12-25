"""Refresh the embedded aggregate inputs of the self-contained reader price explorer."""

import argparse
import json
from base64 import b64encode
from pathlib import Path

from research.provenance import DATA, ROOT
from research.v05.public import ARMS, DIFFICULTY, DOMAINS, LENGTH, ensure
from research.v05.ruler import CATEGORIES, FAMILIES
from research.v05.tables_public import LABELS, get

PAGE = Path(__file__).with_name("economics.html")
TITLES = {
    "lb4096": "LongBench v2 · 4,096",
    "lb2048": "LongBench v2 · 2,048",
    "lookup": "LongBench v2 · one fetch",
    "qwen-16k": "Qwen · 16K window",
    "qwen-32k": "Qwen · 32K extension",
    "qwen-intact-16k": "Intact · Qwen 16K",
    "qwen-intact-32k": "Intact · Qwen 32K",
    "ruler-main": "RULER · main",
    "ruler-extra": "RULER · 256K extension",
}


def point(label, arms, order):
    rows = []
    for k in order:
        r = arms[k]
        rows.append(
            dict(
                key=k,
                arm="Intact" if k == "intact" else LABELS[k],
                n=r["assigned"],
                accepted=r["accepted"],
                missing=r["missing"],
                score=r["quality"],
                fixed=r["score_nano"]["total"] + r["held_nano"]["total"],
                inputs=r["reader_input"]["total"],
                outputs=r.get("reader_local_out", {}).get("total", 0),
                measured=r["total_nano"],
            )
        )
    return dict(label=label, rows=rows)


def qwen_views(arms):
    candidate = "intact" in arms
    order = ("intact", "full", "bm25", "v05") if candidate else ("v05", "full", "bm25")
    scenarios = (
        (
            "Native inputs",
            None,
            "Use measured Qwen input tokens. All methods get one output token.",
        ),
        ("Reader only", "reader", "Use reader decision time on a loaded model."),
        (
            "Include selection",
            "ready",
            "Also count the recorded selector span and packet preparation.",
        ),
        (
            "Include startup",
            "metered",
            "Include selection and allocate an equal share of setup, failed loads, checks and shutdown.",
        ),
        (
            "Continuous allocation",
            "continuous" if candidate else "block",
            "Include all measured overhead and the unoccupied gaps between local sessions.",
        ),
    )
    groups = []
    for title, mode, note in scenarios:
        item = point(title, arms, order)
        item.update(note=note, scenario=mode)
        for r in item["rows"]:
            if mode:
                r["seconds"] = arms[r["key"]]["time" if candidate else "scenarios"][mode] / 1e9
            ensure(r["measured"] == r["fixed"])
        groups.append(item)
    return groups


def payload(folder=DATA):
    tables = []
    for tag, title in TITLES.items():
        if tag.startswith("qwen-intact-"):
            stem = "v06-qwen-" + tag.split("-")[-1]
            path = folder / (stem + "-analysis.json")
            if path.is_file():
                from research.v05.public import file_digest

                d = json.loads(path.read_bytes())
                ensure(d["source"] == file_digest(folder / (stem + ".json")))
                tables.append(dict(key=tag, title=title, price=0, groups=qwen_views(d["arms"])))
            continue
        if not (folder / f"v05-{tag}-analysis.json").is_file():
            continue
        d = get(tag, folder)
        if tag.startswith("qwen-"):
            tables.append(dict(key=tag, title=title, price=0, groups=qwen_views(d["arms"])))
            continue
        groups = [point("All items", d["arms"], ARMS)]
        local = tag.startswith("ruler")
        labels = (
            {
                "l": {str(k): k + "K" for k in d["strata"]["l"]},
                "family": dict(enumerate(CATEGORIES)),
                "d": dict(enumerate(FAMILIES)),
            }
            if local
            else {
                "d": dict(enumerate(DOMAINS)),
                "l": dict(enumerate(f"{s.title()} length" for s in LENGTH)),
                "h": dict(enumerate(s.title() for s in DIFFICULTY)),
            }
        )
        for field, names in labels.items():
            for k, name in names.items():
                if str(k) in d["strata"][field]:
                    groups.append(point(name, d["strata"][field][str(k)]["arms"], ARMS))
        rate = 0 if local else 21
        for group in groups:
            for r in group["rows"]:
                ensure(r["fixed"] + rate * r["inputs"] == r["measured"], "invalid rate or costs")
        tables.append(dict(key=tag, title=title, price=rate / 1000, groups=groups))
    ensure(tables and tables[0]["key"] == "lb4096")
    return tables


def rendered():
    from research.v05.hosted import NAMES, rates

    text = PAGE.read_text(encoding="utf8")

    def substitute(html, key, value):
        a, b = f"/* start {key} */", f"/* end {key} */"
        ensure(html.count(a) == html.count(b) == 1 and html.index(a) < html.index(b))
        return html.split(a)[0] + a + "\n" + value + "\n" + b + html.split(b)[1]

    data = json.dumps(payload(), ensure_ascii=True, allow_nan=False, separators=(",", ":")).replace(
        "<", r"\u003c"
    )
    quotes = [
        dict(label=NAMES[key], input=r["input"] / 1000, output=r["output"] / 1000)
        for key, r in rates().items()
    ]
    text = substitute(
        text, "data", "const reports = " + data + ";\nconst quotes = " + json.dumps(quotes) + ";"
    )
    encoded = []
    for family, name in (("Review", "sans"), ("Figures", "mono")):
        blob = b64encode((ROOT / f"research/fonts/{name}.woff2").read_bytes()).decode()
        encoded.append(
            "@font-face{font-family:"
            + family
            + ";src:url(data:font/woff2;base64,"
            + blob
            + ") format('woff2');font-display:swap}"
        )
    return substitute(text, "fonts", "\n".join(encoded))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    page = rendered()
    if args.check:
        ensure(page == PAGE.read_text(encoding="utf8"), "stale economics explorer")
    else:
        PAGE.write_text(page, encoding="utf8")
