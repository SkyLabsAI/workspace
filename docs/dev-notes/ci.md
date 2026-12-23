# CI and pull requests

The CI workflows are in `fmdeps/ci` (`gen/ci.py`, `trigger/action.yml` and
`.github/workflows/main.yml`). Read them first when you have a question about
CI behavior. Scan many run logs only when the code does not answer the
question.

## Same-named branches are one CI unit

- The CI run of a PR checks out the branch with the same name in every
  component repository. Thus, a BRiCk PR and an auto PR with the same branch
  name are one CI unit.
- Keep all branches of a unit rebased on the current base of their
  repositories. A stale partner breaks the CI of the other PRs.
- When you push one branch of a unit, rebase and push each partner that is
  behind its base. A partner that is rebased only locally is tested against
  its old base.
- Add or remove the label `ci-skip` on all PRs of a unit at the same time.

## CI invariants

- A repository under `fmdeps/` that has a branch with the same name but no
  PR makes `workspace-success` fail with "CI invariants violated". This
  happens also when all build jobs pass. Branches under `bluerock/` and
  `vendored/` can have no PR, unless the unit targets a non-default branch.
- The reason shows only in the annotations of the "Choose commits to
  compare" job.
- If a PR of the unit targets a non-default branch (a stack), each
  repository with the same-named branch must have a PR into the same target
  branch. This includes `bluerock/` repositories. If a repository has no
  change in a step, give it an empty commit and a PR.
- The branch choice has one level: the step branch, the base of the trigger
  PR, then the default branch.

## When CI starts

- A push to a PR branch starts CI. The "Trigger" run takes about 10 seconds.
  Then a `main.yml` run in SkyLabsAI/ci shows in
  `gh run list --repo SkyLabsAI/ci --branch <branch>`. `gh pr checks` shows
  the new run later.
- Before you say that CI did not start, list the runs for the branch and
  compare their `headSha` with the pushed head.
- CI reads `ci-skip` only from the event payload of the trigger PR.
  - Removing `ci-skip` does not start CI. Close and reopen one PR of the
    unit, or push.
  - `gh run rerun` uses the old payload. It can start a run that the label
    now forbids, or skip a run after the label is removed.
  - `gh pr create --label ci-skip` adds the label after the PR exists. CI
    can start anyway. After you create the PR, look for a run and cancel it.
- A change of the base branch alone does not start CI. `gen/ci.py` reads PR
  bases when the run starts. After a change of base, rerun the full run.
- Runs are grouped by head branch name, with cancel-in-progress. A PR event
  (opened, reopened, synchronize) on any PR of the unit cancels its running
  run. A push to a branch with no PR makes no event. Thus, prepare all
  branches first, and open new PRs of a unit when no run of that unit is in
  progress.

## Stale test merges

- GitHub does not update `refs/pull/N/merge` when only the base branch
  moves. CI builds that commit. Thus, a rerun also builds against the old
  base.
- Change the base before you push the head. If you change the base after
  the last push, check the parents of `merge_commit_sha`. Close and reopen
  the PR to update the test merge.
- To check if a run tested the current bases, run
  `fmdeps/ci/tools/ci-run-rebased.py <run url>`.

## PRs from forks

- PRs from forks get no CI automatically. This is intentional: CI runs the
  code of the PR on our self-hosted runners. Do not propose
  `pull_request_target` or another automatic trigger for forks.
- A maintainer starts CI by hand. Before that, read the diff for anything
  that runs during the build: dune and Makefile changes, CI files, scripts,
  cram tests.
- Procedure:
  1. Push the PR head to a branch in the SkyLabsAI repository with the same
     name as the head branch. CI looks for the branch there.
  2. Dispatch `main.yml` in SkyLabsAI/ci with the inputs that
     `trigger/action.yml` sends, and a synthesized `pull_request` event.
  3. Make sure that the "Choose commits to compare" job passes. A dispatch
     that returns 204 does not prove that the run is correct.
- Do not reuse the `head_ref` of another run. Runs in the same concurrency
  group cancel each other.

## CI data

- `gh run download <run id> --repo SkyLabsAI/ci -n summary-reports` gives
  `hint-data.csv`, `hint-data_ref.csv` and `hint_data_diff.html`. The PR
  comment shows only performance.
- The performance table in the PR comment uses billions of instructions.
  `perf_summary.csv` has raw instruction counts.

## Commit history

- To split or change commits on a PR branch, reset to the PR's own base
  commit, not to `origin/main`. After a fetch, `git reset origin/main` with
  `git add -A` reverts every PR that merged since the old base. Before you
  push, make sure that `git diff <base> HEAD --stat` lists only the files of
  the PR.
- Keep a human's fixup of an agent commit as a separate commit. Do not
  squash it.
- Use the draft flag to mark work in progress. Do not put `[WIP]` in PR
  titles. A title goes stale when the flag changes.
- Before you change, rebase or stack on a PR, list its unresolved inline
  review threads. `gh pr view --comments` does not show them. Use GraphQL:

  ```sh
  gh api graphql -f query='query{repository(owner:"SkyLabsAI",name:"REPO"){pullRequest(number:N){reviewThreads(first:100){nodes{isResolved path line comments(first:20){nodes{author{login} body}}}}}}}'
  ```
