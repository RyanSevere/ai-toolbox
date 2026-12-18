#!/usr/bin/env python3
################################################################################
# File: test_rollout_retry.py
# Path: {PROJECT_ROOT}/tests/test_rollout_retry.py
# Created by: Ryan Severe
# Created: 2026-12-18
# Last Updated: 2026-12-18
# Description: A rollout push that loses a race to another contributor is rebased
#              and pushed again once, then goes to a branch for a pull request.
#              A gate refusal, a rendered path among the new commits, or a
#              checkout the rollout did not leave alone stops the target. Local
#              bare repositories only, no network, no waits.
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



from __future__ import annotations

import argparse
import contextlib
import inspect
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import sync  # noqa: E402

TIMEOUT = 60
RENDERED = {"rules/a.md", "rules/b.md"}
SOURCE = "src"
IDENTITY = ("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
            "-c", "commit.gpgsign=false")


def posix(path: Path) -> str:
    """A path the hook's shell reads the same on Windows and Linux."""
    return str(path).replace("\\", "/")


def run_git(cwd: Path, *args: str) -> str:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    result = subprocess.run(["git", *IDENTITY, *args], cwd=cwd, capture_output=True,
                            text=True, env=env, timeout=60)
    if result.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {result.stderr}")
    return result.stdout.strip()


class RaceFixture(unittest.TestCase):
    """A bare remote, a work clone with one unpushed rules commit, and a second clone
    that plays the other contributor. A pre-push hook in the work clone counts its runs
    and, on the runs a test names, pushes a new commit from the second clone while the
    work clone's push is still waiting, so the race is real."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.remote = self.tmp / "remote.git"
        self.repo = self.tmp / "work"
        self.other = self.tmp / "other"
        self.counter = self.tmp / "hook-runs.txt"
        run_git(self.tmp, "init", "--bare", "-b", "main", str(self.remote))
        run_git(self.tmp, "init", "-b", "main", str(self.repo))
        run_git(self.repo, "remote", "add", "origin", posix(self.remote))
        # The code under test runs git in this clone; it must not depend on a global identity.
        run_git(self.repo, "config", "user.name", "Test")
        run_git(self.repo, "config", "user.email", "test@example.invalid")
        run_git(self.repo, "config", "commit.gpgsign", "false")
        (self.repo / "rules").mkdir()
        (self.repo / "rules" / "a.md").write_text("base\n", encoding="utf-8")
        (self.repo / "a.txt").write_text("base\n", encoding="utf-8")
        run_git(self.repo, "add", "-A")
        run_git(self.repo, "commit", "-m", "first")
        run_git(self.repo, "push", "-u", "origin", "main")
        run_git(self.tmp, "clone", posix(self.remote), str(self.other))
        (self.repo / "rules" / "a.md").write_text("rendered\n", encoding="utf-8")
        run_git(self.repo, "commit", "-am", "Sync rules: core", "-m", "From src@abc1234.")
        self.head = run_git(self.repo, "rev-parse", "HEAD")

    def move(self, path: str) -> str:
        """Hook text: the other contributor pushes a commit that touches `path`."""
        return (f'mkdir -p "$O/$(dirname "{path}")"\n'
                f'echo "$n" >> "$O/{path}"\n'
                'git -C "$O" add -A\n'
                f'git -C "$O" {" ".join(IDENTITY)} commit -q -m "other change $n"\n'
                'git -C "$O" push -q origin main\n')

    def install_hook(self, runs: dict[int, str]) -> None:
        """A pre-push hook that appends a line to the counter, then runs the text given
        for this run number, then lets the push through unless that text exits."""
        cases = "".join(f'{n})\n{text}\n;;\n' for n, text in runs.items())
        script = ("#!/bin/sh\n"
                  "unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_PREFIX\n"
                  f'O="{posix(self.other)}"\n'
                  f'echo x >> "{posix(self.counter)}"\n'
                  f'n=$(wc -l < "{posix(self.counter)}" | tr -d " ")\n'
                  f'case "$n" in\n{cases}esac\n'
                  "exit 0\n")
        hook = self.repo / ".git" / "hooks" / "pre-push"
        hook.write_text(script, encoding="utf-8", newline="\n")
        hook.chmod(0o755)

    def hook_runs(self) -> int:
        if not self.counter.exists():
            return 0
        return len(self.counter.read_text(encoding="utf-8").splitlines())

    def retry(self) -> str:
        return sync.push_with_retry(self.repo, TIMEOUT, "main", lambda: set(RENDERED), SOURCE)

    def remote_branches(self) -> list[str]:
        out = run_git(self.remote, "for-each-ref", "--format=%(refname)", "refs/heads/sync-rules-*")
        return out.splitlines()

    def head_now(self) -> str:
        return run_git(self.repo, "rev-parse", "HEAD")


class PushRetry(RaceFixture):
    # Process: each test needs a real remote that moves while a real pre-push hook
    # runs; git's own rejection text and ref state are the thing under test, so a
    # stub in-process would check nothing.

    def test_a_lost_race_is_rebased_and_pushed_again(self) -> None:
        """Intent: the rollout retry spec, Change item 4 - a push rejected because the
        remote moved during the gates, with no rendered path among the new commits, is
        rebased onto the new upstream and pushed again."""
        self.install_hook({1: self.move("app/1.txt")})
        result = self.retry()
        self.assertTrue(result.startswith("pushed"), result)
        history = run_git(self.remote, "log", "refs/heads/main", "--format=%s")
        self.assertIn("other change 1", history)
        self.assertIn("Sync rules: core", history)
        self.assertEqual(self.hook_runs(), 2)

    def test_a_gate_refusal_is_not_retried(self) -> None:
        """Intent: the rollout retry spec, Change item 1 - a gate refusal prints no
        rejected line and is never retried; the target fails and nothing moves."""
        self.install_hook({1: "exit 1\n"})
        with self.assertRaises(sync.SyncError) as ctx:
            self.retry()
        self.assertNotIsInstance(ctx.exception, sync.NeedsPullRequest)
        self.assertNotIn("rejected", str(ctx.exception))
        self.assertEqual(self.hook_runs(), 1)
        self.assertEqual(self.head_now(), self.head)

    def test_a_gate_refusal_is_not_retried_even_when_the_remote_moved(self) -> None:
        """Intent: the rollout retry spec, Change item 1 - the refusal decides, not the
        moved remote: a gate that refuses after the remote moved is still not retried."""
        self.install_hook({1: self.move("app/1.txt") + "exit 1\n"})
        with self.assertRaises(sync.SyncError) as ctx:
            self.retry()
        self.assertNotIsInstance(ctx.exception, sync.NeedsPullRequest)
        self.assertNotIn("rejected", str(ctx.exception))
        self.assertEqual(self.hook_runs(), 1)
        self.assertEqual(self.head_now(), self.head)

    def test_a_rendered_path_among_the_new_commits_stops_the_target(self) -> None:
        """Intent: the rollout retry spec, Change item 3 - new upstream commits that
        touch a rendered path stop the target, name the path, and leave the rules
        commit unrebased. No branch is pushed either."""
        self.install_hook({1: self.move("rules/b.md")})
        with self.assertRaises(sync.SyncError) as ctx:
            self.retry()
        self.assertNotIsInstance(ctx.exception, sync.NeedsPullRequest)
        self.assertIn("rules/b.md", str(ctx.exception))
        self.assertEqual(self.hook_runs(), 1)
        self.assertEqual(self.head_now(), self.head)
        self.assertEqual(self.remote_branches(), [])

    def test_a_second_lost_race_pushes_a_branch(self) -> None:
        """Intent: the rollout retry spec, Change item 5 - after a second lost race the
        rules commit goes to a remote branch named for its short sha, and the target is
        reported as needing a pull request, not as pushed."""
        self.install_hook({1: self.move("app/1.txt"), 2: self.move("app/2.txt")})
        with self.assertRaises(sync.NeedsPullRequest) as ctx:
            self.retry()
        short = run_git(self.repo, "rev-parse", "--short", "HEAD")
        branches = self.remote_branches()
        self.assertEqual(len(branches), 1, branches)
        self.assertIn(short, branches[0])
        self.assertIn(branches[0].removeprefix("refs/heads/"), str(ctx.exception))
        self.assertIn("pull request", str(ctx.exception))
        self.assertEqual(run_git(self.remote, "rev-parse", branches[0]), self.head_now())
        self.assertNotIn("Sync rules: core",
                         run_git(self.remote, "log", "refs/heads/main", "--format=%s"))

    def test_a_rendered_path_in_the_second_race_pushes_no_branch(self) -> None:
        """Intent: the rollout retry spec, Change item 5 - the rendered-path check also
        applies after the second lost race: no branch, the target fails naming the path."""
        self.install_hook({1: self.move("app/1.txt"), 2: self.move("rules/b.md")})
        with self.assertRaises(sync.SyncError) as ctx:
            self.retry()
        self.assertNotIsInstance(ctx.exception, sync.NeedsPullRequest)
        self.assertIn("rules/b.md", str(ctx.exception))
        self.assertEqual(self.remote_branches(), [])

    def test_a_commit_the_rollout_did_not_make_stops_the_retry(self) -> None:
        """Intent: the rollout retry spec, Change item 2 - every commit ahead of the
        upstream must be the rollout's own, else stop and report with nothing touched."""
        (self.repo / "local.txt").write_text("mine\n", encoding="utf-8")
        run_git(self.repo, "add", "local.txt")
        run_git(self.repo, "commit", "-m", "Local work")
        head = self.head_now()
        self.install_hook({1: self.move("app/1.txt")})
        with self.assertRaises(sync.SyncError) as ctx:
            self.retry()
        self.assertIn("did not make", str(ctx.exception))
        self.assertEqual(self.head_now(), head)
        self.assertEqual(self.hook_runs(), 1)

    def test_tracked_changes_made_during_the_gates_stop_the_retry(self) -> None:
        """Intent: the rollout retry spec, Change item 2 - a checkout with tracked
        changes (here, left by the gates) is not rebased over; the change is kept."""
        edit = f'echo gate-edit >> "{posix(self.repo)}/a.txt"\n'
        self.install_hook({1: edit + self.move("app/1.txt")})
        with self.assertRaises(sync.SyncError) as ctx:
            self.retry()
        self.assertIn("dirty", str(ctx.exception))
        self.assertEqual(self.head_now(), self.head)
        self.assertIn("gate-edit", (self.repo / "a.txt").read_text(encoding="utf-8"))
        self.assertEqual(self.hook_runs(), 1)

    def test_a_rebase_conflict_is_aborted(self) -> None:
        """Intent: the rollout retry spec, Change item 4 - a rebase conflict is aborted,
        leaving the commit as it was, and the target is reported as failed. The rules
        commit here also changes .gitignore, which the rollout commits but does not render,
        and the other contributor changes the same line."""
        run_git(self.repo, "reset", "-q", "--hard", "HEAD~1")
        (self.repo / ".gitignore").write_text("base\n", encoding="utf-8")
        run_git(self.repo, "add", ".gitignore")
        run_git(self.repo, "commit", "-m", "ignore file")
        run_git(self.repo, "push", "-q", "origin", "main")
        run_git(self.other, "pull", "-q")
        (self.repo / "rules" / "a.md").write_text("rendered\n", encoding="utf-8")
        (self.repo / ".gitignore").write_text("mine\n", encoding="utf-8")
        run_git(self.repo, "commit", "-am", "Sync rules: core", "-m", "From src@abc1234.")
        head = self.head_now()
        self.install_hook({1: (
            'echo theirs > "$O/.gitignore"\n'
            'git -C "$O" add -A\n'
            f'git -C "$O" {" ".join(IDENTITY)} commit -q -m "other change $n"\n'
            'git -C "$O" push -q origin main\n')})
        with self.assertRaises(sync.SyncError) as ctx:
            self.retry()
        self.assertNotIsInstance(ctx.exception, sync.NeedsPullRequest)
        self.assertIn("conflict", str(ctx.exception))
        self.assertEqual(self.head_now(), head)
        self.assertFalse((self.repo / ".git" / "rebase-merge").exists())
        self.assertFalse((self.repo / ".git" / "rebase-apply").exists())
        self.assertEqual(run_git(self.repo, "rev-parse", "--abbrev-ref", "HEAD"), "main")
        self.assertEqual(self.hook_runs(), 1)
        self.assertEqual(self.remote_branches(), [])

    def test_a_checkout_moved_to_another_branch_during_the_gates_stops_the_retry(self) -> None:
        """Intent: the rollout retry spec, Change item 2 - the checkout must still be on
        the target's branch; one the gates moved elsewhere is not rebased, and the
        branch it left is untouched."""
        switch = f'git -C "{posix(self.repo)}" checkout -q -b elsewhere\n'
        self.install_hook({1: switch + self.move("app/1.txt")})
        with self.assertRaises(sync.SyncError) as ctx:
            self.retry()
        self.assertIn("elsewhere", str(ctx.exception))
        self.assertEqual(run_git(self.repo, "rev-parse", "refs/heads/main"), self.head)
        self.assertEqual(self.hook_runs(), 1)

    def test_a_renamed_rendered_path_stops_the_target(self) -> None:
        """Intent: the rollout retry spec, Change item 3 - a rendered path that the new
        upstream commits rename away counts as touched, under its old name: the target
        stops and names it, even though a rebase would follow the rename and succeed."""
        run_git(self.repo, "reset", "-q", "--hard", "HEAD~1")
        lines = "".join(f"line {i}\n" for i in range(1, 11))
        (self.repo / "rules" / "a.md").write_text(lines, encoding="utf-8")
        run_git(self.repo, "commit", "-am", "longer base")
        run_git(self.repo, "push", "-q", "origin", "main")
        run_git(self.other, "pull", "-q")
        (self.repo / "rules" / "a.md").write_text(lines.replace("line 5", "line five"),
                                                  encoding="utf-8")
        run_git(self.repo, "commit", "-am", "Sync rules: core", "-m", "From src@abc1234.")
        head = self.head_now()
        self.install_hook({1: (
            'git -C "$O" mv rules/a.md rules/moved.md\n'
            f'git -C "$O" {" ".join(IDENTITY)} commit -q -m "rename $n"\n'
            'git -C "$O" push -q origin main\n')})
        with self.assertRaises(sync.SyncError) as ctx:
            self.retry()
        self.assertNotIsInstance(ctx.exception, sync.NeedsPullRequest)
        self.assertIn("rules/a.md", str(ctx.exception))
        self.assertEqual(self.head_now(), head)
        self.assertEqual(self.hook_runs(), 1)
        self.assertNotIn("Sync rules: core",
                         run_git(self.remote, "log", "refs/heads/main", "--format=%s"))
        self.assertEqual(self.remote_branches(), [])

    def test_a_gate_refusal_after_the_rebase_says_the_race_was_lost_first(self) -> None:
        """Intent: the rollout retry spec, Change item 1 - a gate that refuses the
        second push is still a refusal, not retried, and the failure says the first push
        lost a race so the report does not read as a plain refusal."""
        self.install_hook({1: self.move("app/1.txt"), 2: "exit 1\n"})
        with self.assertRaises(sync.SyncError) as ctx:
            self.retry()
        self.assertNotIsInstance(ctx.exception, sync.NeedsPullRequest)
        self.assertIn("lost the race once", str(ctx.exception))
        self.assertEqual(self.hook_runs(), 2)
        self.assertEqual(self.remote_branches(), [])

    def test_a_failed_branch_push_is_a_failure(self) -> None:
        """Intent: the rollout retry spec, Change item 5 - if the branch push fails the
        target is FAILED, not reported as needing a pull request."""
        self.install_hook({1: self.move("app/1.txt"), 2: self.move("app/2.txt"),
                           3: "exit 1\n"})
        with self.assertRaises(sync.SyncError) as ctx:
            self.retry()
        self.assertNotIsInstance(ctx.exception, sync.NeedsPullRequest)
        self.assertEqual(self.remote_branches(), [])


class RetryReporting(unittest.TestCase):
    """The rollout's report of a push that needs a pull request. Runs `sync.rollout` in
    process with every neighbour stubbed and `push_with_retry` replaced, so no repository,
    process or wait is involved."""

    def rolled(self, outcomes: dict, configs: dict | None = None, plans: dict | None = None,
               spy=None) -> tuple[int, str]:
        """Run the push phase; each target's push returns its outcome or raises it.
        `configs` and `plans` are per target name; `spy` sees every call's arguments."""
        def fake_push(*args, **kwargs) -> str:
            if spy is not None:
                spy(*args, **kwargs)
            repo = args[0] if args else kwargs["repo"]
            outcome = outcomes[repo.name]
            if isinstance(outcome, Exception):
                raise outcome
            return outcome

        manifest = {"source": {"repo": SOURCE}, "targets": {name: (configs or {}).get(name, {}) for name in outcomes}}
        args = argparse.Namespace(rollout="x", target=None, self_only=False, write=False,
                                  check=False, no_fetch=False, parallel=None, push=True,
                                  break_lock=False, ff_behind=False, profile=None,
                                  root=Path("roots"))
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as stack:
            patch = lambda name, **kw: stack.enter_context(  # noqa: E731
                mock.patch.object(sync, name, **kw))
            patch("resolve_profile", return_value=Path(tmp))
            patch("source_sha", return_value="a" * 40)
            patch("run", return_value="0")
            patch("build_plan", side_effect=lambda target, *a, **k: (plans or {}).get(target, {}))
            patch("profile_module")
            patch("rollout_parallel", return_value=2)
            patch("read_lock", return_value=None)
            patch("write_lock")
            patch("heartbeat")
            patch("rollout_target", return_value="committed abc1234 (1 file(s))")
            patch("dispatch_drift")
            patch("push_with_retry", side_effect=fake_push)
            stack.enter_context(mock.patch.object(sync.shutil, "which", return_value="shellcheck"))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = sync.rollout(args, manifest, {})
        return code, out.getvalue()

    def test_a_target_that_needs_a_pull_request_is_not_ok(self) -> None:
        """Intent: the rollout retry spec, Change item 6 - a target that needs a pull
        request is neither ok nor failed: the output names its branch, the closing line
        counts it, and the exit code is 1."""
        code, out = self.rolled({
            "alpha": "pushed",
            "bravo": sync.NeedsPullRequest("sync-rules-abc1234 holds the commit; open a pull request"),
        })
        self.assertIn("sync-rules-abc1234", out)
        self.assertEqual(out.splitlines()[-1],
                         "ROLLOUT COMPLETE: 1 ok, 0 failed, 1 need a pull request")
        self.assertEqual(code, 1, out)

    def test_the_closing_line_is_unchanged_without_one(self) -> None:
        """Intent: the rollout retry spec, Change item 6 - with no target needing a pull
        request the closing line keeps its present text, and the exit code is 0."""
        code, out = self.rolled({"alpha": "pushed", "bravo": "pushed"})
        self.assertEqual(out.splitlines()[-1], "ROLLOUT COMPLETE: 2 ok, 0 failed")
        self.assertEqual(code, 0, out)

    def test_each_push_is_given_its_own_branch_rendered_paths_and_source(self) -> None:
        """Intent: the rollout retry spec, Touches - the push phase hands each target's
        retry that target's own repository, timeout, branch, rendered paths and the
        manifest's source, so one target's settings never leak into its neighbour's."""
        seen: dict[str, dict] = {}
        signature = inspect.signature(lambda repo, timeout, branch, rendered, source: None)

        def spy(*args, **kwargs) -> None:
            bound = signature.bind(*args, **kwargs).arguments
            seen[bound["repo"].name] = {
                "timeout": bound["timeout"], "branch": bound["branch"],
                "rendered": set(bound["rendered"]()), "source": bound["source"]}

        code, out = self.rolled(
            {"alpha": "pushed", "bravo": "pushed"},
            configs={"alpha": {"branch": "dev", "push_timeout": 3600}},
            plans={"alpha": {"rules/x.md": "x"}, "bravo": {"rules/y.md": "y", "rules/z.md": "z"}},
            spy=spy)
        self.assertEqual(code, 0, out)
        self.assertEqual(seen, {
            "alpha": {"timeout": 3600, "branch": "dev", "rendered": {"rules/x.md"},
                      "source": SOURCE},
            "bravo": {"timeout": sync.PUSH_TIMEOUT, "branch": "main",
                      "rendered": {"rules/y.md", "rules/z.md"}, "source": SOURCE}})


if __name__ == "__main__":
    unittest.main()
