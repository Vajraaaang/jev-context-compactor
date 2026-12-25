"""Independent pre-registered response precision checks, with no actual ranking decision."""

from jev_compactor import Block
from jev_compactor.protocol import dumps
from research.legacy import plan

from ..provenance import DATA
from .journal import Study, binding, check, sha

TOPICS = (
    "kiln",
    "projection room",
    "rotary press",
    "freezer",
    "baler",
    "power meter",
    "rain gauge",
    "antenna",
)
TASKS = (
    "Which failure can explain why the test stopped?",
    "Has the supervisor released the hold?",
    "Find evidence against replacing the unit today.",
    "Reconstruct the order of checks and any conflicting observations.",
)


def requests():
    for i, topic in enumerate(TOPICS):
        rows = [
            f"{topic} {i} reports intermittent signal loss at 11:52.",
            f"The {topic} at station {i + 1} is out of service.",
            "An operator called the vendor but did not obtain a quote.",
            "Inventory is up to date. There is one spare.",
            "The supervisor asked for a second independent check before releasing it.",
            f"No fault detected when the {topic} was tested manually at noon.",
            "Paperwork from last quarter listed a different assigned reviewer.",
            "Shift notes record two completed trials after the change of supply.",
        ]
        for variant, task in enumerate(TASKS):
            offset = (i + variant) % 8
            source = [Block(f"step{k}", s) for k, s in enumerate(rows[offset:] + rows[:offset])]
            p = plan(source, f"Review the {topic} at station {i}. {task}", 270)
            (req,) = p.requests
            check(req.count == 8)
            yield req


def metadata(reqs):
    return dict(
        study="jev-precision-v15",
        protocol=sha((DATA / "jev-v15-plan.json").read_bytes()),
        requests=[list(binding(r)) for r in reqs],
    )


def acceptable(data):
    return (
        data["model_match"]
        and data["usage_valid"]
        and data["keys_match"]
        and data["fields_match"]
        and data["count"] == len(data["cells"]) == 8
        and all(
            all(c.get(k) for k in ("present", "kind", "legend", "fields", "probability_keys"))
            and c["score"] is not None
            and 0 <= c["score"] <= 3
            and c["confidence"] is not None
            and 0 <= c["confidence"] <= 1
            and len(c.get("probabilities", ())) == 4
            and all(0 <= x <= 1 for x in c["probabilities"])
            and abs(c["mass_error"]) <= 0.021
            and abs(c["mean_error"]) <= 0.05
            for c in data["cells"]
        )
    )


def prepare():
    reqs = tuple(requests())
    manifest = (DATA / "jev-v15-manifest.json").read_bytes()
    check(len(reqs) == 32 and manifest == (dumps(metadata(reqs)) + "\n").encode())
    spec = Study("jev-precision-v15", sha(manifest), 10_000_000, len(reqs), 1, 600)

    async def execute(send):
        for req in reqs:
            check(
                acceptable(await send.diagnose(req, observe=True)), "diagnostic outside V15 limits"
            )

    return spec, reqs, execute


if __name__ == "__main__":
    print(dumps(metadata(tuple(requests()))))
