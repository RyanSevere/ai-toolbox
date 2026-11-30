#!/usr/bin/env python3
################################################################################
# File: test_lane_result.py
# Path: {PROJECT_ROOT}/tests/test_lane_result.py
# Created by: Ryan Severe
# Created: 2026-11-28
# Last Updated: 2026-11-29
# Description: Covers the pre-merge lane check: a pull request into the deploy
#              branch whose head commit declares a lane line reads as green only
#              when that commit's newest lane result is a pass. Every case that
#              is not a pass asserts a refusal and its reason, so a missing
#              script, which also exits non-zero, does not pass for one. Also
#              pins that the report lookup never takes a lane result for a
#              report, and what the workflow and the action declare.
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

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
LANE_ACTION = ROOT / "actions" / "lane-result"
REPORT_ACTION = ROOT / "actions" / "report-gate"
sys.path.insert(0, str(REPORT_ACTION))
sys.path.insert(0, str(ROOT))

import gate_report as gr  # noqa: E402

# Shell is invisible to coverage, so test selection is told what these run.
EXERCISES = ["actions/lane-result/**", "workflows/report-gate.yml"]

OTHER_SHA = "0000000000000000000000000000000000000000"
OLDEST, MIDDLE, NEWEST = "20261128-100000", "20261128-110000", "20261128-120000"


class LaneCase(unittest.TestCase):
    """A repository whose head declares a lane line, with a local bare repository as origin."""

    EXERCISES = ["actions/lane-result/**"]

    def setUp(self):
        self.repo = Path(tempfile.mkdtemp())
        self.remote = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.repo, ignore_errors=True)
        self.addCleanup(shutil.rmtree, self.remote, ignore_errors=True)
        subprocess.run(("git", "init", "-q", "--bare", str(self.remote)), check=True)
        self.git("init", "-q", ".")
        self.git("config", "user.email", "t@t")
        self.git("config", "user.name", "t")
        self.git("remote", "add", "origin", str(self.remote))
        self.write(".githooks/gate-config", "deploy-branch=main\nconfig-dir=.github\n")
        self.write(".github/test-roots", "tests\nrun pre-merge: echo suite\n")
        self.sha = self.commit()

    def env(self) -> dict[str, str]:
        return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}

    def git(self, *args: str, input: str | None = None) -> str:
        # Bytes, not text: a text-mode pipe on Windows turns "\n" into "\r\n", and
        # git mktree then keeps the carriage return in the entry's name.
        done = subprocess.run(("git",) + args, cwd=self.repo, capture_output=True,
                              input=None if input is None else input.encode("utf-8"),
                              env=self.env(), check=False)
        return done.stdout.decode("utf-8").strip()

    def write(self, rel: str, text: str = "x\n") -> None:
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    def commit(self) -> str:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "c")
        return self.git("rev-parse", "HEAD")

    def publish(self, stamp: str, text: str, sha: str | None = None, lane: bool = True) -> str:
        """Publishes a tag that holds one report.json, as a lane result or as a report."""
        sha = sha or self.sha
        tag = f"refs/tags/gate-report/{stamp}/{sha}" + ("-pre-merge" if lane else "")
        blob = self.git("hash-object", "-w", "--stdin", input=text)
        tree = self.git("mktree", input=f"100644 blob {blob}\treport.json\n")
        self.git("update-ref", tag, self.git("commit-tree", tree, "-m", "result"))
        self.git("push", "--quiet", "origin", tag)
        return tag

    def result(self, status: str, stamp: str = MIDDLE, commit: str | None = None) -> str:
        document = {"commit": commit or self.sha, "generated": "2026-11-28T12:00:00Z",
                    "lane": "pre-merge", "status": status, "seconds": 3, "detail": "ok"}
        return self.publish(stamp, json.dumps(document))

    def check(self, base: str = "main", sha: str | None = None, *extra: str):
        script = (LANE_ACTION / "lane_result.py").as_posix()
        result = subprocess.run(
            [sys.executable, script, "--sha", sha or self.sha, "--base", base, *extra],
            cwd=self.repo, capture_output=True, text=True, env=self.env(), timeout=120)
        return result, result.stdout + result.stderr


class Check(LaneCase):
    def test_a_passing_result_for_the_commit_passes(self):
        """Intent: the pre-merge lane ticket, Done when 7. The newest result is a pass
        bound to the head commit, so the pull request reads as green."""
        self.result("pass")
        result, said = self.check()
        self.assertEqual(result.returncode, 0, said)
        self.assertIn("passed", said)

    def test_a_failed_result_refuses(self):
        """Intent: the pre-merge lane ticket, Done when 7. A failed lane reads as failed,
        which is not the same as not run."""
        self.result("fail")
        result, said = self.check()
        self.assertEqual(result.returncode, 1, said)
        self.assertIn("failed", said)

    def test_a_missing_result_reads_as_not_run(self):
        """Intent: the pre-merge lane ticket, Done when 7. No result is never a pass."""
        result, said = self.check()
        self.assertEqual(result.returncode, 1, said)
        self.assertIn("not run", said)

    def test_a_result_for_another_commit_does_not_count(self):
        """Intent: the pre-merge lane ticket, Decided. A result counts for its own commit
        only, so a result for any other commit reads as not run."""
        self.publish(MIDDLE, json.dumps({"commit": OTHER_SHA, "status": "pass"}), sha=OTHER_SHA)
        result, said = self.check()
        self.assertEqual(result.returncode, 1, said)
        self.assertIn("not run", said)

    def test_an_unreadable_result_refuses(self):
        """Intent: the pre-merge lane ticket, Done when 7. A result that is not JSON is
        refused and says it cannot be read, never read as a pass."""
        self.publish(MIDDLE, "{not json")
        result, said = self.check()
        self.assertEqual(result.returncode, 1, said)
        self.assertIn("cannot be read", said)

    def test_a_result_bound_to_another_commit_refuses(self):
        """Intent: the pre-merge lane ticket, Done when 7. A tag under this commit whose
        report names another commit is refused, and says so."""
        self.result("pass", commit=OTHER_SHA)
        result, said = self.check()
        self.assertEqual(result.returncode, 1, said)
        self.assertIn("another commit", said)

    def test_the_newest_result_decides(self):
        """Intent: the pre-merge lane ticket, Edge cases, duplicates and ordering. With two
        results for one commit the newest, last by tag name, decides: a later failure
        overrides an earlier pass, and a later pass overrides an earlier failure."""
        self.result("pass", stamp=OLDEST)
        self.result("fail", stamp=MIDDLE)
        result, said = self.check()
        self.assertEqual(result.returncode, 1, said)
        self.assertIn("failed", said)
        self.result("pass", stamp=NEWEST)
        result, said = self.check()
        self.assertEqual(result.returncode, 0, said)
        self.assertIn("passed", said)

    def test_a_pull_request_into_another_branch_needs_no_result(self):
        """Intent: the pre-merge lane ticket, Done when 8. The check applies to a pull
        request into the deploy branch, given bare or as a full ref. Any other base passes."""
        for base in ("develop", "refs/heads/develop"):
            with self.subTest(base=base):
                result, said = self.check(base=base)
                self.assertEqual(result.returncode, 0, said)
                self.assertIn("not a pull request into the deploy branch", said)

    def test_a_full_ref_for_the_deploy_branch_is_the_deploy_branch(self):
        """Intent: the pre-merge lane ticket, Done when 8. A base given as refs/heads/main is
        the deploy branch, so a head with a lane line and no result is refused."""
        result, said = self.check(base="refs/heads/main")
        self.assertEqual(result.returncode, 1, said)
        self.assertIn("not run", said)

    def test_no_test_roots_file_needs_no_result(self):
        """Intent: the pre-merge lane ticket, Edge cases, empty or missing. A head commit
        with no test-roots file declares no lane line, so it passes and says so."""
        (self.repo / ".github" / "test-roots").unlink()
        result, said = self.check()
        self.assertEqual(result.returncode, 0, said)
        self.assertIn("no pre-merge lane command is declared", said)

    def test_no_lane_line_needs_no_result(self):
        """Intent: the pre-merge lane ticket, Done when 8. A head commit whose test-roots
        holds a plain run line and no lane line needs no result."""
        self.write(".github/test-roots", "tests\nrun: echo suite\n# run pre-merge: echo off\n")
        result, said = self.check()
        self.assertEqual(result.returncode, 0, said)
        self.assertIn("no pre-merge lane command is declared", said)

    def test_a_missing_gate_config_refuses(self):
        """Intent: the pre-merge lane ticket, Edge cases, failed lookup. A check that
        cannot read gate-config refuses, and names the file."""
        (self.repo / ".githooks" / "gate-config").unlink()
        result, said = self.check()
        self.assertEqual(result.returncode, 1, said)
        self.assertIn("gate-config", said)

    def test_a_gate_config_path_is_taken_from_the_argument(self):
        """Intent: the pre-merge lane ticket, The check. --gate-config names the file read,
        and the deploy branch and config folder come from that file."""
        self.write("elsewhere/gate-config", "deploy-branch=trunk\nconfig-dir=.github\n")
        self.result("pass")
        result, said = self.check("main", None, "--gate-config", "elsewhere/gate-config")
        self.assertEqual(result.returncode, 0, said)
        self.assertIn("not a pull request into the deploy branch", said)

    def test_results_that_cannot_be_listed_refuse(self):
        """Intent: the pre-merge lane ticket, Edge cases, failed lookup. A remote that
        cannot be read never reads as a pass or as not run."""
        self.git("remote", "set-url", "origin", str(self.remote / "does-not-exist"))
        result, said = self.check()
        self.assertEqual(result.returncode, 1, said)
        self.assertIn("could not read the lane results", said)


class ReportLookup(LaneCase):
    def test_the_report_lookup_does_not_take_a_lane_result_for_a_report(self):
        """Characterisation: records what the report lookup does today, so it passes before
        any production change. A lane result sits under the reports' own root, beside its
        commit's report, and the lookup's pattern must not match it."""
        pattern = gr.REPORT_REF_PATTERN.format(sha=self.sha)
        self.assertEqual(pattern, f"refs/tags/gate-report/*/{self.sha}")
        lane_tag = self.result("pass")
        self.assertEqual(self.git("ls-remote", "origin", pattern), "")
        self.assertIsNone(gr.git_report_for(self.sha, self.repo))
        # The same stamp on purpose: a report and a lane result for one commit can be
        # published in the same second, so the two names must be able to sit side by side.
        report_tag = self.publish(MIDDLE, json.dumps({"commit": self.sha, "gates": {}}),
                                  lane=False)
        listed = self.git("ls-remote", "origin", pattern).splitlines()
        self.assertEqual([line.split()[1] for line in listed], [report_tag])
        self.assertNotIn(lane_tag, [line.split()[1] for line in listed])


class WorkflowAndAction(unittest.TestCase):
    EXERCISES = ["workflows/report-gate.yml", "actions/lane-result/action.yml"]

    def test_the_workflow_runs_the_check_as_its_own_job_on_pull_requests(self):
        """Intent: the pre-merge lane ticket, Done when 10. The check is a job of its own,
        runs on pull requests only, and checks out the pull request's head commit, so the
        declaration it reads is the one the lane ran from."""
        workflow = yaml.safe_load((ROOT / "workflows" / "report-gate.yml").read_text(encoding="utf-8"))
        self.assertIn("pre-merge", workflow["jobs"])
        job = workflow["jobs"]["pre-merge"]
        self.assertIn("pull_request", job["if"])
        checkouts = [s for s in job["steps"] if str(s.get("uses", "")).startswith("actions/checkout")]
        self.assertEqual(len(checkouts), 1, job["steps"])
        self.assertIn("github.event.pull_request.head.sha", checkouts[0]["with"]["ref"])
        self.assertIn("./.github/actions/lane-result", [s.get("uses") for s in job["steps"]])

    def test_the_action_declares_its_inputs(self):
        """Intent: the pre-merge lane ticket, Touches. The action takes the commit, the
        base branch and the gate-config, which defaults to the rendered file."""
        action = yaml.safe_load((LANE_ACTION / "action.yml").read_text(encoding="utf-8"))
        for name in ("sha", "base", "gate-config"):
            self.assertIn(name, action["inputs"])
        self.assertEqual(action["inputs"]["gate-config"]["default"], ".githooks/gate-config")


if __name__ == "__main__":
    unittest.main()
