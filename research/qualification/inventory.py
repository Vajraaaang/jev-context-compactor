"""Input boundaries and public file metadata only. Never open an assignment."""

import hashlib
import json
import re
from collections import Counter


def require(condition):
    if not condition:
        raise ValueError("unexpected public inventory")


def practice(files, card, cycle, tokens, provider):
    """Stop at the distribution boundary when artifacts and labels travel together."""
    shards = [v for k, v in files.items() if k.startswith("practice-")]
    require(
        len(shards) == 3
        and all(
            re.fullmatch(r"practice-\d{5}-of-00003.jsonl", k)
            for k in files
            if k.startswith("practice-")
        )
    )
    require(
        all(
            token in card
            for token in (
                "2.0.1",
                "3.0.0",
                "48 | 5 | 4,546",
                "turns[]",
                "probes[]",
                "answer",
                "stale",
                "traps",
            )
        )
    )
    require(
        all(
            token in cycle
            for token in (
                '"tags": []',
                "previous_artifact=previous_artifact",
                "render_artifact(artifact)",
                "head_tokens(rendered",
                "artifact_tokens > budget_tokens",
            )
        )
    )
    require("cl100k_base" in tokens and "disallowed_special=()" in tokens)
    require('output_config["effort"]' in provider and "max_retries: int = 3" in provider)
    return dict(
        assigned=48,
        cases_read=0,
        blocked=48,
        input_only_objects=0,
        card_cycles=5,
        card_probes=4546,
        verified_probes=None,
        listed_bytes=sum(r["size"] for r in shards),
        shards=sorted(r["oid"] for r in shards),
        mixed_fields=True,
        eligible=False,
        failures=[
            "no_separate_turns",
            "probe_inventory_unverified",
            "tool_pairing_unverified",
            "transfer_unapproved",
        ],
    )


def inventory(checksums, histories, snapshots):
    expected = {}
    for line in checksums.splitlines():
        digest, path = line.split()
        if not path.startswith(("e1/H3/", "e1/d3snap/")):
            continue
        require(re.fullmatch("[0-9a-f]{64}", digest) and path not in expected)
        expected[path] = digest
    pairs = {}
    for side, files, stem, ext in (
        ("history", histories, "e1/H3/", ".H3.json"),
        ("snapshot", snapshots, "e1/d3snap/", ".tar.gz"),
    ):
        for name, meta in files.items():
            require(
                name.endswith(ext)
                and "/" not in name
                and meta["type"] == "file"
                and meta["size"] > 0
            )
            key = name.removesuffix(ext)
            require(key and "__" in key and re.fullmatch("[0-9a-f]{40}", meta["oid"]))
            pin = expected.pop(stem + name, None)
            lfs = meta.get("lfs", {}).get("oid")
            pairs.setdefault(key, {})[side] = dict(
                bytes=meta["size"],
                blob=meta["oid"],
                published=pin,
                lfs=lfs,
                agrees=lfs == pin if lfs else None,
            )

    def hashed(key):
        return hashlib.sha256(key.encode()).hexdigest()

    return dict(
        rows=[
            dict(
                id=hashed(k),
                repository=hashed(
                    k.split("__", 1)[0] + "__" + k.split("__", 1)[1].rsplit("-", 1)[0]
                ),
                **v,
            )
            for k, v in sorted(pairs.items())
        ],
        orphan_hashes=len(expected),
    )


def repair(checksums, histories, snapshots, runner, common, dockerfile):
    require(
        all(
            x in runner
            for x in (
                "CB_REGENERATE_STATE",
                "copytree(snap",
                "episode(m, D, 8",
                "S = compress(",
                "post_with_retry(req)",
                "shell=True",
            )
        )
    )
    require("def post_with_retry(req, tries=15)" in common)
    require("FROM " in dockerfile)
    data = inventory(checksums, histories, snapshots)
    rows = data["rows"]
    require(len(rows) <= 35)
    return dict(
        **data,
        assigned=35,
        missing=35 - len(rows),
        paired=sum("snapshot" in r and "history" in r for r in rows),
        repositories=sorted(Counter(r["repository"] for r in rows).values()),
        published_hashes=sum(
            r[k]["published"] is not None for r in rows for k in ("history", "snapshot") if k in r
        ),
        lfs_matches=sum(
            r[k]["agrees"] is True for r in rows for k in ("history", "snapshot") if k in r
        ),
        lfs_mismatches=sum(
            r[k]["agrees"] is False for r in rows for k in ("history", "snapshot") if k in r
        ),
        listed_bytes={
            k: sum(r[k]["bytes"] for r in rows if k in r) for k in ("history", "snapshot")
        },
        image_digest="@sha256:" in dockerfile,
        executions=0,
        eligible=False,
        failures=[
            "trace_and_repository_rights_unresolved",
            "base_commit_in_mixed_file",
            "image_and_dependencies_unpinned",
            "requires_network",
            "automatic_retry",
            "no_external_method_slot",
            "endpoint_unqualified",
            "restore_unverified",
        ],
    )


def assess(mode, files):
    if mode == "p1":
        return practice(
            json.loads(files["hf-data.json"]),
            files["README.md"],
            files["cycle.py"],
            files["tokens.py"],
            files["anthropic.py"],
        )
    require(mode == "t1")
    return repair(
        files["SHA256SUMS"],
        json.loads(files["hf-e1_H3.json"]),
        json.loads(files["hf-e1_d3snap.json"]),
        files["e1_runner.py"],
        files["cb_common.py"],
        files["Dockerfile"],
    )
