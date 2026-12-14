# CI handoff for a busy BUILD queue (Refs #1558)

Advisory field note, 2026-12-14, baseline `7c0e4267`. This is not a new check,
merge receipt or permission. [Agent policy](../../AGENTS.md) and live repository
rules take precedence. One coordinator per target branch; parallel preparation,
serial integration. The bottleneck in [#2399](https://github.com/moeendres-png/commander-playtest-lab/pull/2399)
was not lint or the number of people reviewing.

## Copy one row per pull request into the existing workstream handoff

| PR + scope | Owner / reviewer | Base + head (full SHAs) | Phase | Evidence / open findings | Next action + responsible agent |
|---|---|---|---|---|---|
| #… / paths | … / … | … / … | PREFLIGHT | changed files, dependencies, tests, CI run + attempt, exact review link or UNKNOWN | … |

- **PREFLIGHT:** Check live claims and dependencies before editing. Save checked
  milestones on the owned branch. The next two owners can test and review in
  parallel. Don't refresh every queued branch just because main moved. Report
  collisions to the coordinator. Keep unrelated fixes separate. On quota stop,
  record the last pushed SHA, test evidence, uncommitted gaps and next action;
  resume the owner or explicitly transfer the claim before another agent edits.
- **CANDIDATE:** Only the front owner schedules the final base refresh. Re-read
  the target and head; reconcile drift by normal merge into the owned branch
  when needed. Compare the new diff against its own base. Recheck affected
  behavior and record the fresh review on the *new* head, even for an unchanged
  patch. Keep the final integration window clear of unrelated merges, including
  documentation. No force pushes, no editing another agent's branch.
- **WAIT:** One watcher for the candidate, not one per agent. Route a failed
  job with SHA, run/attempt, first failing test and log link to the owner.
  No blind retries. On a head change discard obsolete signals. Missing,
  cancelled or stale evidence is not green. If blocked, record the reason
  and let the next independent PR take the slot.
- **VERIFY:** Coordinator reads back head, target, resolved threads, review,
  required and applicable check results together. Drift returns to preflight.
  A green job is not merge authority. After integration verify merge commit,
  main SHA and tree, release the claim and update the next row. Do not close
  the umbrella issue for a partial delivery.

Reuse [handoff packets](../../scripts/handoff_packet.py) and the existing
[check map](../CI_WHICH_CHECK_RUNS_WHEN.md). From a trusted checkout with the
two commits available locally, forecast scope and then check the exact head
once (replace shell variables with verified values):

```sh
python scripts/ci_change_scope.py --event pull_request --base "$base" --head "$head"
python scripts/verify_ci_head.py --event pull_request --sha "$head" --branch "$branch"
```

The forecast cannot skip hosted work. Check live job applicability separately.
Ruleset 23547579 requires quality, security and infrastructure, plus thread
resolution. A passing triad alone misses applicable Windows and engine jobs.
The CI workflow already supersedes stale runs within a PR, not completed runs
on prior heads. Push-to-main evidence has a different purpose. Don't combine
it with PR measurements or cancel it.

## Measured: three consecutive green heads of one PR, not a population estimate

Compare each head with its second parent: the same five paths, resulting blob
SHAs and patch text on three different bases. Different trees still need their
own evidence. Each row has five pull-request runs, attempt 1; 16 successful
jobs and one skipped exact-main-admission, not counted as success.

| Base | Head | Successful job-seconds | Windows runtime (s) | Of which Studio smoke (s) | Human-seat real engine (s) |
|---|---|---:|---:|---:|---:|
| ace228e3 | d0ed35cc | 1808 | 417 | 361 | 179 |
| 97568aa9 | dfbfb47a | 1892 | 467 | 388 | 120 |
| 0f380555 | 2a66d8d8 | 2136 | 654 | 578 | 150 |

Windows (hosted windows-latest) finished last each time, median 467 s,
range 417–654 s. The first two heads account for 3,700 successful job-seconds.
This sums overlapping jobs, excludes queue time and is **not** elapsed time,
billing or guaranteed savings. The original failing test is outside this sample.
Avoiding premature refreshes is a hypothesis; never reuse an old result as a
substitute for a new check.

## Reproduce the sample, not a verdict

Python 3.11+ and read-only GitHub CLI access. Run from a trusted directory.
Missing or expired run data means the sample cannot be reproduced. The tuple
shows the longest successful job, not a dependency-graph calculation.

```python
import json
import subprocess
from datetime import datetime

for head, run_ids in [
    (
        "d0ed35ccb8fe165a71c54241a1f228880189e59a",
        [49245484491, 49245484515, 49245484490, 49245484575, 49245484487],
    ),
    (
        "dfbfb47af759938f7c9ba0f9db43ba82c8e29344",
        [49247486489, 49247486473, 49247486467, 49247486591, 49247486627],
    ),
    (
        "2a66d8d81140449a2044f83dcc5f46d43b595206",
        [49250773053, 49250773092, 49250772925, 49250773019, 49250772941],
    ),
]:
    jobs = []
    for run in run_ids:
        path = f"repos/moeendres-png/commander-playtest-lab/actions/runs/{run}/attempts/1/jobs"
        page = json.loads(subprocess.check_output(["gh", "api", path + "?per_page=100"]))
        rows = page["jobs"]
        if not rows or len(rows) != page["total_count"]:
            raise ValueError("incomplete page")
        for job in rows:
            if (job["head_sha"], job["run_id"], job["run_attempt"]) != (head, run, 1):
                raise ValueError("wrong head/run/attempt")
            if job["status"] != "completed":
                raise ValueError("unfinished")
            if (job["name"], job["conclusion"]) == ("exact-main-admission", "skipped"):
                continue
            if job["conclusion"] != "success":
                raise ValueError("different outcome")
            seconds = (
                datetime.fromisoformat(job["completed_at"])
                - datetime.fromisoformat(job["started_at"])
            ).total_seconds()
            if seconds < 0:
                raise ValueError("invalid timestamps")
            jobs.append((job["id"], seconds, job["name"]))
    if len(jobs) != 16 or len({job[0] for job in jobs}) != 16:
        raise ValueError("different sample")
    print(head[:8], len(jobs), sum(j[1] for j in jobs), max((j[1], j[2]) for j in jobs))
```

## Next measurement

Compare the next ten similar BUILD integrations with the previous ten,
separating docs-only and runtime changes. Track green heads per merged PR,
base-only refreshes, successful job-seconds, failures, cancellations,
review-to-merge time and any missed applicable check. Report median and
range by scope; flag incomplete samples. Stop and investigate any evidence
gap. Before considering a Windows split, measure individual smoke phases
in shadow and require identical tests, artifacts and failure behavior on
positive and negative fixtures. No gate change is proposed here.
