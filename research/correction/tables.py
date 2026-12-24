"""Measured rows for the architecture decision, from preserved aggregates only."""

from ..followup_tables import ms, number, result


def rows():
    labels = {
        "A": "Current",
        "T": "Targeted",
        "W": "Clean rewrite",
        "T+": "Targeted + compact",
        "W+": "Rewrite + compact",
    }
    yield (
        "architecture64",
        [
            (
                labels[k],
                ms(v["timing"]["p95_ns"]),
                ms(v["timing"]["cold_ns"]),
                f"{v['peak_rss'] / 2**20:.2f}",
                number(v["small"]["score_local"]),
                v["switch"],
            )
            for k, v in result(64)["systems"].items()
        ],
    )
    methods = result(65)["methods"]
    names = {
        "floor": "Mandatory floor",
        "raw_tie": "Unpinned ties",
        "pinned_tie": "Pinned ties",
        "full": "Uncapped full",
        "recency": "Greedy recency",
        "suffix": "Strict suffix",
        "mask": "Observation mask",
        "bm25": "BM25",
        "tfidf": "TF-IDF",
        "char3": "Trigrams",
        "pinned_bm25": "Pinned BM25",
    }
    yield (
        "audit65",
        [
            (
                v,
                *(
                    number(methods[k][key])
                    for key in ("complete", "after", "requests", "score_local")
                ),
            )
            for k, v in names.items()
        ],
    )
    mixed = result(67)
    yield (
        "fill67",
        [
            (
                label,
                *(
                    number(values[key])
                    for key in ("switch", "misses", "questions", "wire", "score_local")
                ),
                ms(values["time_ns"]),
                f"{mixed['peak'][k] / 2**20:.2f}",
            )
            for k, label in [
                ("native", "Current"),
                ("balanced", "Even halves"),
                ("fill", "Spare space"),
            ]
            for values in (mixed["arms"][k]["totals"],)
        ],
    )
