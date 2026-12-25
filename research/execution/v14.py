"""One synthetic interface observation. No agent selection, no V8 data."""

from jev_compactor import Block
from jev_compactor.protocol import dumps
from research.legacy import plan

from ..provenance import DATA
from .journal import Study, binding, check, sha


def make():
    history = [
        Block(f"station{i}", text)
        for i, text in enumerate(
            (
                "Survey team parked the truck in bay four.",
                "North anemometer is frozen. Wind readings after dawn are unreliable.",
                "A site inspection found the lower field gauge dry.",
                "Wind reports from the ridge use a calibrated spare instrument.",
                "Maintenance is scheduled for the south fence next week.",
                "Noon thermometer at the lake reads 11 degrees Celsius.",
                "The upstream bridge camera is offline until the electrician returns.",
                "Record all equipment faults on the station log.",
            )
        )
    ]
    task = "Which wind measurements should the field team treat with caution?"
    p = plan(history, task, 250)
    (req,) = p.requests
    check(req.count == 8)
    return req


def metadata(req):
    return dict(
        study="jev-contract-v14",
        protocol=sha((DATA / "jev-v14-plan.json").read_bytes()),
        request=list(binding(req)),
        body_bytes=len(req.body),
    )


def prepare():
    req = make()
    raw = (DATA / "jev-v14-manifest.json").read_bytes()
    check(raw == (dumps(metadata(req)) + "\n").encode())
    spec = Study("jev-contract-v14", sha(raw), 3_000_000, 1, 1, 120)

    async def execute(send):
        check(await send.diagnose(req) is None)

    return spec, (req,), execute


if __name__ == "__main__":
    print(dumps(metadata(make())))
