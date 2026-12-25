# What survives a repository handoff?

This conditional study tests whether a reader can identify a file that needs a change. It is separate from [autonomous issue resolution](V05-AGENTS.md). Use it only if the signed coding calibration misses either release threshold. The [public protocol](V05-PUBLIC.md) and [Intact plan](V06-PLAN.md) govern the two comparisons.

## Sampling before grading

Read only the public issue statement, repository and base commit from the pinned [SWE-bench-Live release](https://github.com/microsoft/SWE-bench-Live/tree/879542a4018d7972cda0f0043b1a55d87d7474f1). Exclude every calibration repository. Take the first available issue per fresh repository in release order before filling additional slots. Allow at most three issues per repository, 12 rounds and 300 assignments. Require a pinned, read-only base archive, recognized open-source license, permissible issue, enough source content and an instruction that fits. Retain the eligibility and failure counts. Service failures during scoring and reading stay in the denominator.

The [history builder](v05/localization.py) uses the visible issue to simulate the same exploration for every arm. It ranks candidate modules by explicit path, definition, name and identifier matches. Reserve space for tests where available. Show the same alphabetical menu of up to twelve paths. Record a project listing, matching source lines and a round-robin sequence of byte-bound reads centered on first matches. Each history contains 25,000–180,000 observed bytes. These are real file contents. There is no test execution or invented failure log. This initial search limits what even a perfect packer could deliver and makes the control a test of compaction after exploration.

## Matched packets

Use the frozen v0.5 and v0.4 plans, whole-exchange BM25, strict contiguous suffix and observation masking in the original seeded order. Give each the same 4,096 local units including schema and the same 22,500-byte Choice bound. A separate [Intact projection](v06/localization.py) must match every v0.5 scoring body and ordered source parent. It may request only a previously unseen final Choice when an intact packet fits. Preserve exact shared answers. Require every decision to close before joining any reference patch. Reader probabilities of at least 0.90 define the high-confidence subset.

## What earns credit

- **Choice accuracy** counts a single menu selection matching any file in the gold patch. A missing, refused or out-of-menu answer earns zero. A reader can guess correctly from the issue or paths alone. Count correct answers for which no bytes of the chosen file were retained.
- **File recall** counts a touched file once if at least one original byte from a verified read survives. A path in a list, search hit or tool call earns no credit.
- **Hunk recall** requires every original byte of a unified patch hunk, including context lines. For a pure insertion require the immediately preceding original line or the first line at the start of a file. Count any overlap separately. New files, missing source and out-of-menu changes stay in their respective denominators. A rename uses its preimage path. Compare against the same measures with all original reads retained.
- **Acceptance and economics** use correct Choice decisions for this diagnostic alone. Never use file or hunk matches as solved issues. Charge each deployment its complete scorer and reader usage even when another arm paid for an identical decision first. Count the campaign bill once.

The [offline reducer](v05/localization_stats.py) resamples whole repositories 10,000 times, retains paired items and reports each leave-one-repository-out estimate. Apply Bonferroni adjustment across the three original controls and separately across all five Intact comparisons. Show adverse bounds for missing decisions and the effect of each removed repository. File and hunk differences are ratios of pooled counts in each draw. The same accuracy, cost, integrity and prior-version requirements apply as in the public protocol.
