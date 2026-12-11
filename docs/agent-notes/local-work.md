# Local work in the workspace

## Searching

- `fmdeps/.gitignore`, `vendored/.gitignore` and `bluerock/.gitignore` list
  each component repository. Search tools that obey `.gitignore` (ripgrep,
  some `grep` wrappers) find nothing in component repositories when they
  start at the workspace root. The result looks like "this name does not
  exist".
- Use `/bin/grep -rn`, or give a path inside the component repository.

## Worktrees

- `dev/worktrees/add.sh` makes component branches from the remote-tracking
  refs of the main checkout. These refs are only as new as the last fetch in
  the main checkout.
- After you make a worktree, and each time you rebase a PR, run `make pull`
  at the root of the worktree. It runs `git pull --rebase` in the workspace
  and in each component. Do not rebase only the component of the PR.
- Reason: stale components cause errors that look like semantic bugs, Rocq
  anomalies or incompatible dependency changes. Paired PRs merge close
  together. Thus, a stale BRiCk with a new auto often fails. Also, CI never
  tests such a combination, and dune finds fewer results in its cache.
- Before `make pull`, stop your builds and commit your changes.
- `make pull` needs a branch in each component, with the default branch as
  its upstream. The default branch is not always `main` (for example
  `skylabs-master`).
  - Do not detach `HEAD`.
  - Set this upstream also for a PR branch: `git branch -u origin/main`.
    Otherwise, `git pull --rebase` rebases the PR onto its own remote copy.
  - Push the PR branch with an explicit name and lease:
    `git push --force-with-lease=<branch>:<old commit> origin <branch>`.
- After `make pull`, run `make peek`. No component must be behind its
  upstream. Do this before you report that `main` is broken.

## Git

- `rebase.autoStash` is on in the component repositories. A rebase with
  uncommitted changes then uses the stash stack, which all worktrees of the
  repository share. Commit the changes first, or use `--no-autostash`.

## Testing

- A local test is not necessary before a push. You can push and let CI
  test, or build only the changed file.
- If you do a full local check, it must include `runtest`. A build does not
  compare `.expected` files. Use the commands in `AGENTS.md`.
- `runtest` alone does not compile test `.v` files that have no
  `.expected` file. Build them too.
- A hit in the dune shared cache is a valid test result. It means that the
  source, all dependencies and the Rocq binary are the same as in an earlier
  passing build. Do not disable the cache to force a compile. In a new
  worktree, that rebuilds the full closure of dependencies.
- If one rule needs a fresh execution (for example a stale Cram result),
  temporarily add `(universe)` to its `deps`. Do not commit this change.

## Stopped builds

- When dune prints `Killed` for `rocq.exe compile`, or when you stop a
  build, the `rocqworker` child process can continue. It can use a lot of
  memory.
- After a stopped or killed build, run `pgrep -a rocqworker` and stop the
  processes that belong to your build.
- Do not say "out of memory" only because dune printed `Killed`.

## Dune

- Under `(include_subdirs ...)`, `(data_only_dirs x)` in a subdirectory
  does not exclude its `.v` files from the theory. Use
  `(dirs :standard \ x)` in the parent directory.

## Benchmarks

- Compare Rocq timings in the same environment (the same container). Runs
  in different containers showed a systematic difference of about 5%.
- Machine load adds noise. Run the variants in alternation, and report the
  minimum and the median.
