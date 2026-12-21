<!--
################################################################################
# File: README.md
# Path: {PROJECT_ROOT}/README.md
# Created by: Ryan Severe
# Created: 2026-11-08
# Last Updated: 2026-12-21
# Description: The front page of the ai-toolbox repository - what it is for,
#              how to start a profile, how to ask for a change, a map of the
#              repository, and how to install and test it. The design material
#              lives in docs/DESIGN.md.
################################################################################
# ===========================================================================
#
#
#            "~,
#                *m,
#                   *9m;
#                       *%pg
#                          "YRWu
#                              *9$&w
#                                  *R$&w
#   ;j]@@W;                   *w,      79&&w;
#   :|*%MT"                     7&&w,      ?78BWw
# . ,|*       -p     ~            *R$$$gw,     '*MU@m,
#            =W/?*%NMWgw             *T&$F ,@w;     "*4[%m,
#              7R$$$$$$$$g          yg$$Gg$@@Hh!j ,w     "*w|j=,
#       ..     ]K@ww[T$Fff            >*MB&&@@Hh ]hk{!!~^     "*v'
#          '|;, *M@@&&$P                 $$&@HHH\  ` ;w,,   ,~""
#            "|jj]]%@F"                  ]$@@H, ;*M%P)a$$C  c
#           . :|j[M"                     ]@@HHr TfR4&$NE*,/~<'
#             `!||j]@@@A`                ]@@Hh~ *TT"" "* ^ r  '~
#                *ojKM"                  l@Hh~  "*|"'   /        `
#                                        @HHkC ,;!"
#                                       ]HHhr/|!"'
#                                       #Hhr!||"
#                             ,@r       hkr!||'
#                                      [k{|!"
#                                     (r!!"        r
#                                     !!"        r
#                                      ";      /
#                                             '
#                                            '
# ===========================================================================
-->

# ai-toolbox

A generic core for managing the rules, skills and git gates that AI coding
tools read. You write the rules once, in one place. The core renders them into
the files each tool loads, in every repository you point it at, and stamps each
file with the commit it came from.

It is for anyone who keeps `AGENTS.md`, `.github/` for GitHub Copilot or
`.cursor/` for Cursor by hand in several repositories. Those copies drift: one
repository gets a fix the others never see, and nothing says which is current.
Here there is one source. A drift check (`sync.py --check`) re-renders it and
compares the result with what is committed, so a stale or hand-edited file is
reported rather than discovered later.

The core is public and generic. Everything specific to you lives in a private
profile repository that vendors a pinned copy of the core.

## Quickstart

To start a profile, follow
[the new-profile runbook](docs/runbooks/RUNBOOK-NEW-PROFILE.md).

`examples/profile` is a starting point to copy, not a profile that renders as it
stands. A render needs the push gates locked first, and only the profile's owner
can lock them, by typing `yes` at a console. So the example ships with no lock, and
the runbook covers locking a copy of it before the first render.

## Updating a profile

Inside a profile, run `python core/toolboxctl.py check` to see whether a newer
release exists, then `python core/toolboxctl.py update` to preview it and keep
it after you type yes. The other subcommands are in [the design notes](docs/DESIGN.md).

## Rules by pull

A profile can let each repository pull its rules itself, instead of pushing them
to every repository in one rollout. The profile marks a release by tagging a
commit; each repository renders the newest tag when asked.

**Setting up.** In `profile.yaml`, set `rollout.release_tag` to a glob that names
the release tags, for example `rules-*`. Set `rules.profile-path` once per
machine, to the profile checkout:

```
git config --global rules.profile-path <path to the profile>
```

**Tagging a release.** `python core/sync.py --print-source-sha` prints the full
40-character sha of the commit a render stamps. It writes nothing. Tag that
commit. `--pull` picks the newest tag by creation date, and the push check
(below) picks it by name, so tag names must sort by date: start them with the
date, as in `rules-2026-11-15`. The profile checkout needs the tags fetched.

**Pulling.** In the repository to update, run `python <profile>/core/sync.py --pull`.

- The repository is found by its `origin` URL: its last path segment, without
  `.git`, must equal exactly one target's `remote` (default: the target's name).
  The folder must be named for that target.
- The newest release is checked out in a temporary worktree of the profile, so
  the profile's own working tree is never touched, and rendered by that
  release's own `sync.py`.
- The result is one commit on the current branch, `Sync rules: <tag>`. Nothing
  is pushed. A repository already at the release prints `already current` and
  commits nothing.
- It refuses on uncommitted changes, a detached HEAD, an unset or wrong
  `rules.profile-path`, a missing `rollout.release_tag`, no tag matching it, or
  no single matching target.

**Gate-config keys.** A profile that sets `rollout.release_tag` also renders two
lines into every repository's `.githooks/gate-config`: `profile-remote=<url>`,
the profile repository's own `origin` URL at render time, and
`release-tag=<glob>`. A profile without the setting renders neither, and a
profile with it but no `origin` refuses to render.

**Freshness at push.** Opt-in: only a gate-config with a `release-tag` line is
checked, so a repository whose profile does not use release tags is never held.
The pre-push hook reads the newest release tag from `profile-remote` with
`git ls-remote` (20 second limit), and compares it with the sha in the stamp on
line 1 of the gate-config.

| Outcome | On the deploy branch | On any other branch |
|---|---|---|
| Current | silent | silent |
| Behind, or the stamp matches no release | refuses, naming the `--pull` command | one warning line |
| Cannot tell (no network, no `profile-remote`, an unreadable stamp, no tag, a timeout) | refuses: "cannot tell whether the rules are current" | one warning line |

A stamp with no sha (the profile's own repository) skips the check. Unknown is
never read as current. Nothing is cached.

**Urgent releases.** `python core/sync.py --rollout <subject> --push --parallel N`
pushes `N` repositories at once for that run, instead of `rollout.parallel`. It
neither probes nor stores anything. How a profile marks a release urgent is the
profile's own procedure.

## Asking for a core change

A profile never edits its `core/`; a change is made here and released. Open an
issue with the [core-request template](.github/ISSUE_TEMPLATE/core-request.md).
This repository is public, so the issue must name nothing of your own.

## Repository map

"Rendered" means `sync.py` reads the folder and renders from it.

| Path | What it holds | Rendered |
|---|---|---|
| `actions/` | Workflow actions, such as the gate report. | Yes |
| `agents/` | Agent role definitions. | Yes |
| `capabilities/` | Capability files: the setup questions a profile answers. | Yes |
| `context/` | Prompt and context files, such as `/prime`. | Yes |
| `docs/` | Design notes and runbooks. | No |
| `examples/` | The example profile to copy. | No |
| `exchange/` | The exchange tool and its script. | Yes |
| `githooks/` | Generic push gates and the one-way gates. | Yes |
| `hooks/` | Agent hooks. | Yes |
| `patterns/` | Canonical code that gets copied between repositories. | No |
| `responses/` | Response-shape checks, one module per tool. | Yes |
| `rules/` | The rules, with their tier in front matter. | Yes |
| `skills/` | Skills. | Yes |
| `tests/` | The test suite and its runner. | Only the runner and selector, as `.githooks/lib/run_shard.py` and `.githooks/lib/select_tests.py` |
| `workflows/` | GitHub Actions workflow files. | Yes |
| `activity.py` | Tells a service what a workstream is working on, when `AGENT_ACTIVITY_URL` and `AGENT_ACTIVITY_TOKEN` are set; does nothing where they are not. | Yes, as `.github/scripts/activity.py` |
| `cleanup.py` | Removes what a finished workstream owns in `scratch/`. | Yes, as `.github/scripts/cleanup.py` |
| `consent.py` | Writes gate flags after a typed yes. | No |
| `gate_lists.py` | Builds the one-way gates' pattern files from a profile. | No |
| `prime.py` | Collects repository facts for `/prime`. | Yes, as `.github/scripts/prime.py` |
| `setup_profile.py` | Creates or updates a profile from the example. | No |
| `sync.py` | The renderer and drift check. | Is the renderer |
| `toolboxctl.py` | A profile's entry point: version, check, update. | No |
| `vendor.py` | Fetches and pins the core into a profile. | No |

## Install and test

You need git, Python 3.11 or newer, and PyYAML:

```
python -m pip install -r requirements.txt
python tests/run_shard.py 1/1
python -m ruff check .
```

`tests/run_shard.py` runs shard `K` of `N` of the suite; `1/1` is all of it.
Ruff is the linter CI runs.

### Selecting a consuming repository's tests

A render writes the test selector into every consuming repository as
`.githooks/lib/run_shard.py` and `.githooks/lib/select_tests.py`. A repository
whose `.github/test-roots` runs a `python -m unittest discover` suite opts in
from its `run:` line, with `<dir>` the folder that holds its tests:

```
run: python .githooks/lib/run_shard.py --tests <dir> 1/1
```

The tests gate hands the push range to that line, so a push runs only the
test classes its changed files can affect, and the gate report shows the
`selected:` line. The map and the weights live in `<dir>`:

```
python .githooks/lib/run_shard.py --tests <dir> --map
python .githooks/lib/run_shard.py --tests <dir> --measure
```

`--map` writes `<dir>/depmap.json` and needs `coverage` installed; `--measure`
writes `<dir>/shard_weights.json`. A class that is missing from the map runs on
every push until the map is rebuilt.

### Untracked folders a suite needs

The tests gate runs a push's commands in a temporary checkout of the pushed
commit, so an edit saved to the working tree mid-run cannot change the result.
A clean checkout has no untracked files, so a suite that needs one, such as a
`node_modules` folder, declares it with a `link:` line in `.github/test-roots`:

```
run: npm test --prefix api
link: api/node_modules
```

The path is relative to the repository root and names an untracked folder in
the working tree. Before any command runs, the gate links it into the temporary
checkout, as a directory junction on Windows under Git Bash and a symlink
elsewhere; nothing is copied, and removing the checkout leaves the folder
alone. A path that is missing, absolute, contains `..` or is tracked in the
pushed commit is refused before anything runs.

A merge made on the server has no gate report. A `requires:` line in
`.github/test-roots` turns on a test of the merged tree: the report check
installs what the line names on a bare runner, then runs the tests gate on the
merge. The line names one pip requirements file:

```
run: python -m unittest
requires: tests/requirements.txt
```

The path is relative to the repository root and is read from the merge commit,
as is the file. Only `pip install -r` on that file is run, inside a fresh
virtual environment that the tests then use. A second `requires:` line, an
absolute path or a `..` part is refused. A suite that needs no packages opts in
by naming an empty requirements file. With no `requires:` line the merge is
accepted on its parents' reports alone, and the check says the merged tree was
not tested. A suite that cannot run on a bare Linux runner should leave the
line out.

### A suite that runs once per pull request

A suite too slow to run on every push, such as an end-to-end suite that nearly
any change can break, goes in the pre-merge lane. Declare it with a
`run pre-merge:` line in `.github/test-roots`, beside the plain `run:` lines:

```
run: npm test --prefix api
run pre-merge: npm run e2e
```

A push to a branch other than the deploy branch runs the plain line and leaves
the lane line, and the gate's output names it as `left for the pre-merge lane:`
followed by the command. A push to the deploy branch runs every line. A `run`
line with any other word before its colon is refused before anything runs.

Run the lane for a commit from the repository's root, with the commit and the
remote both optional (`HEAD` and `origin`):

```
sh .githooks/lane pre-merge [<commit>] [<remote>]
```

It runs only the lane's lines, in a temporary checkout of that commit, and
publishes the result to the remote as the tag
`gate-report/<UTC stamp>/<commit>-pre-merge`. The tag holds a `report.json`
with the commit, the time, `status` (`pass` or `fail`), the seconds the run
took and the gate's output. A failed run is published too, so the check can tell
a failure from a lane that has not run. A commit that declares no lane line
publishes nothing, and says so.

A pull request into the deploy branch needs a passing lane result for its head
commit, when that commit declares a lane line. The report workflow's
`pre-merge` job reads it, and a missing result reads as not run, never as a
pass. A result counts for its own commit only, so a new head commit needs the
lane run again. The job does not read again by itself once the lane passes: re-run
the failed job.

## Contributing

Work happens on `dev`. A release is a change to the `VERSION` file in a pull
request from `dev` to `main`; on merge, a workflow on `main` tags `vX.Y.Z`
(`.github/workflows/release.yml`). That tag is what a profile's `toolboxctl.py`
reads, so a release is the only way a change reaches a profile.

## Licence

MIT. See `LICENSE`.

## Design

How it works, and why: [docs/DESIGN.md](docs/DESIGN.md). Decisions are in
[DECISIONS.md](DECISIONS.md).
