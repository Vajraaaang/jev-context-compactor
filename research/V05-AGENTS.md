# Autonomous coding calibration

**Autonomous completion is unverified.** The [partial numerical record](../evidence/v05-agent-observations.json) covers the first eight assigned SWE-bench-Live slots. Seven actor runs produced no changed files. Six had completed verification and one verifier timed out. The eighth image required 34.25 GiB of free space under the pull guard when 26.63 GiB were available. The last two SWE and all five Terminal-Bench assignments have no observations. The branch decision requires the full calibration, so no paired autonomous result or localization score follows from these data.

<!-- begin partial-calibration -->

| SWE release index | Commands executed | Blocked | Compactions | Held-out outcome |
| --- | ---: | ---: | ---: | --- |
| 0 | 0 | 18 | 0 | Verifier timed out |
| 1 | 8 | 10 | 13 | 0 of 2 required failures fixed |
| 2 | 18 | 0 | 14 | 0 of 4 required failures fixed |
| 3 | 0 | 18 | 0 | 0 of 1 required failures fixed |
| 4 | 0 | 18 | 0 | 0 of 1 required failures fixed |
| 6 | 0 | 18 | 0 | 0 of 1 required failures fixed |
| 13 | 0 | 18 | 0 | 0 of 2 required failures fixed |
| 14 | — | — | — | Image unavailable under the disk guard |

<!-- end partial-calibration -->

Five actors repeatedly requested disallowed Git history. The guard also blocked ten attempts to exclude the test directory from a search on release index 1. Only two runs reached compaction. These observations primarily expose limits of the interaction between this reader and the command guard. They cannot isolate the effect of context selection.

This stage asks whether the single local reader can solve enough tasks to support a paired coding study. The [public protocol](V05-PUBLIC.md) requires at least **two of ten SWE-bench-Live issues and one of five Terminal-Bench 2.0 tasks**. Each suite has its own floor. A successful build, a boot check, correct localization or a high score in a different suite earns no completion credit.

## Frozen design

The operator pinned the calibration queue before grading. Use release ordinals 0, 1, 2, 3, 4, 6, 13, 14, 18 and 20 for [SWE-bench-Live](https://github.com/microsoft/SWE-bench-Live/tree/879542a4018d7972cda0f0043b1a55d87d7474f1) and 0, 1, 7, 9 and 10 for [Terminal-Bench 2.0](https://github.com/harbor-framework/terminal-bench-2/tree/69671fbaac6d67a7ef0dfec016cc38a64ef7a77c). The former represent ten distinct repositories. The latter are text-only tasks selected for isolated offline execution. Both are small development calibrations. The [numerical reducer](v05/agent_calibration.py) checks the queue identity, task order, scoring records and missing-outcome bounds.

The baseline uses strict contiguous suffix retention, the same 4,096 local units including schema, 8,192 native model tokens, temperature zero and one MLX generation at a time. There are at most 18 actions and 1,536 output tokens per action. The time budget for an SWE rollout is 1,200 seconds. Terminal tasks use the limits from their pinned definitions. The actor can run a command, ask for one verified range from an omitted observation or finish. An invalid action consumes a turn. The actor receives no gold patch, hint, grader, hidden test list or reference answer.

Start an independent task container from its pinned image, with no network, no host mounts, dropped capabilities and explicit process, CPU and memory limits. Verify the repository base and the initial diff. The ordinal 3 image has five changed test fixtures at startup. Restore only those five in the disposable overlay, require a clean diff and exclude pre-existing untracked files from collection. Never commit or apply an actor patch to the working copy of this project.

## What counts

Collect the actor's working-tree diff for SWE or its application files for Terminal. Compare file contents to the clean starting state. The verifier runs in a new container under a separate process after the actor is gone. The full submissions and grader logs remain outside Git.

- The SWE adapter uses the pinned upstream Linux evaluation functions with an isolated container runner. It applies the official held-out test patch and the actor's patch, runs the release commands and uses the upstream pytest parser and resolution rule. A nonempty model-authored change and a successfully applied patch are required for credit. Missing test evidence remains visible.
- The Terminal adapter restores ordinary submitted files under the task working directory. It checks the test-tree digests against the release archive. Its offline dependency bootstrap supplies the pinned Python verifier beforehand, then uses the release test command, reward and test report. Only a positive reward with evidence of passing tests and a model-authored change can count.
- Count every assigned task, including infrastructure failures, timeouts, planning failures and unchanged files. Missing outcomes receive zero in the main result. The upper bound also counts every missing outcome as a success. Do not retry a decision or replace a failed task.

Only measured acceptances determine the branch. Missing either threshold sends subsequent eligible work to the separate localization and pressure studies. There is no inference charge outside Jev. A local-only baseline carries no Jev charge. Time and memory are separate costs.
