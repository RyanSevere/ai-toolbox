#!/usr/bin/env python3
################################################################################
# File: test_gate_report.py
# Path: {PROJECT_ROOT}/tests/test_gate_report.py
# Created by: Ryan Severe
# Created: 2026-11-18
# Last Updated: 2026-12-22
# Description: Covers the exit criteria of the gate report check plus the ways a
#              report can be present and still worthless. Every case asserts
#              that the answer is a refusal rather than a pass, because the
#              defect this gate exists to prevent is a green signal over an
#              unexamined push. A skipped required gate is a finding unless the
#              profile declares an exemption for that gate on that ref. A merge
#              without a report does not cover a failing head.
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

import contextlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
ACTION = ROOT / "actions" / "report-gate"
sys.path.insert(0, str(ACTION))
sys.path.insert(0, str(ROOT))

import gate_report as gr  # noqa: E402
import sync  # noqa: E402

SHA = "b9ee31428cbfa3d0e7c95af3a43a9a778e2085e3"
OTHER_SHA = "0000000000000000000000000000000000000000"
REQUIRED = ["dead-variants", "typecheck"]

# A declared exemption, written the way a profile declares one: a pattern that must match
# the whole ref, and the gates it lets a report skip.
SCHEME_PATTERN = r"(?:scheme/[^/]+/approved|(?:refs/heads/)?scheme/[^/]+/tests)"
SCHEME_SKIP = [(SCHEME_PATTERN, ["tests"])]


def report(commit: str = SHA, **gates) -> dict:
    return {"commit": commit, "gates": gates or {n: {"status": "pass"} for n in REQUIRED}}


class GateList(unittest.TestCase):
    def test_ci_reads_the_list_the_hook_runs(self):
        """Intent: CI's required list is derived from the same data, so the
        validator and the action both default to the list the core renders."""
        self.assertEqual(gr.DEFAULT_GATES_FILE, sync.ENABLED_GATES)
        action = yaml.safe_load((ACTION / "action.yml").read_text(encoding="utf-8"))
        self.assertEqual(action["inputs"]["gates"]["default"], sync.ENABLED_GATES)

    def test_ci_reads_the_gate_config_the_core_renders(self):
        """Intent: the exemptions are read from the file sync renders them into."""
        self.assertEqual(gr.DEFAULT_GATE_CONFIG_FILE, ".githooks/gate-config")
        action = yaml.safe_load((ACTION / "action.yml").read_text(encoding="utf-8"))
        self.assertEqual(action["inputs"]["gate-config"]["default"], gr.DEFAULT_GATE_CONFIG_FILE)

    NO_REPORT = "steps.fetch.outputs.found != 'yes'"

    def steps(self) -> list[dict]:
        action = yaml.safe_load((ACTION / "action.yml").read_text(encoding="utf-8"))
        return action["runs"]["steps"]

    def test_one_step_installs_the_declared_requirements_on_the_no_report_path(self):
        """Intent: the suite-requirements declaration, section C. Exactly one step runs
        requires.sh, and only when no report was found."""
        installs = [s for s in self.steps() if "requires.sh" in s.get("run", "")]
        self.assertEqual(len(installs), 1)
        self.assertEqual(installs[0].get("if"), self.NO_REPORT)

    def test_the_install_step_has_an_id_the_later_steps_can_read(self):
        """Intent: the opt-in ruling, section C. The install step is named requires, so the
        steps after it can read its declared output."""
        installs = [s for s in self.steps() if "requires.sh" in s.get("run", "")]
        self.assertEqual(len(installs), 1)
        self.assertEqual(installs[0].get("id"), "requires")

    def test_one_step_runs_the_tests_gate_on_the_no_report_path(self):
        """Intent: the opt-in ruling, section C. Exactly one step runs rerun.sh for the tests
        gate by name, and only when no report was found AND the install step declared a
        requirements file: both conditions, joined with &&, in either order."""
        runs = [s for s in self.steps() if s.get("env", {}).get("RERUN_GATES") == "tests"]
        self.assertEqual(len(runs), 1)
        self.assertIn("rerun.sh", runs[0]["run"])
        condition = str(runs[0].get("if"))
        parts = sorted(re.sub(r"\s+", "", part) for part in condition.split("&&"))
        self.assertEqual(parts, sorted(["steps.fetch.outputs.found!='yes'",
                                        "steps.requires.outputs.declared=='yes'"]), condition)

    def test_the_install_comes_before_the_tests_gate_and_the_tests_gate_before_the_cover(self):
        """Intent: the suite-requirements declaration, section C. The packages are in
        place before the suite runs, and the verdicts exist before the cover reads them."""
        steps = self.steps()
        where = {
            "install": [i for i, s in enumerate(steps) if "requires.sh" in s.get("run", "")],
            "tests": [i for i, s in enumerate(steps)
                      if s.get("env", {}).get("RERUN_GATES") == "tests"],
            "cover": [i for i, s in enumerate(steps) if "--merge-cover" in s.get("run", "")],
        }
        for name, found in where.items():
            self.assertEqual(len(found), 1, f"{name}: {found}")
        self.assertLess(where["install"][0], where["tests"][0])
        self.assertLess(where["tests"][0], where["cover"][0])

    def test_no_step_continues_on_error(self):
        """Intent: the suite-requirements declaration, section C. A failed install fails
        the action and so refuses the merge. It guards a property that already holds."""
        steps = self.steps()
        self.assertGreater(len(steps), 0)
        self.assertEqual([s for s in steps if "continue-on-error" in s], [])

    def file(self, text: str) -> Path:
        handle = tempfile.NamedTemporaryFile("w", delete=False, encoding="utf-8", newline="\n")
        handle.write(text)
        handle.close()
        path = Path(handle.name)
        self.addCleanup(path.unlink)
        return path

    def test_comments_and_blank_lines_are_ignored(self):
        path = self.file("# which gates must pass\n\ndead-variants\ntypecheck  # inline\n")
        self.assertEqual(gr.load_required_gates(path), REQUIRED)

    def test_missing_file_refuses(self):
        """No declared gates and zero required gates must not look alike."""
        with self.assertRaises(gr.ReportError):
            gr.load_required_gates(Path("does-not-exist"))

    def test_empty_file_refuses(self):
        with self.assertRaises(gr.ReportError):
            gr.load_required_gates(self.file("# nothing but a comment\n"))


def _bash() -> str | None:
    shell = shutil.which("sh")
    if shell:
        beside = Path(shell).parent / ("bash.exe" if sys.platform == "win32" else "bash")
        if beside.exists():
            return str(beside)
    return shutil.which("bash")


BASH = _bash()

# A python3 that logs its arguments, says something, and exits as the test chose.
STUB_COVER = """#!/bin/sh
printf '%s\\n' "$*" >> "$STUB_LOG"
echo "stub says: checked"
if [ "${STUB_STATUS:-0}" != "0" ]; then
  echo "stub says: refused"
  exit "$STUB_STATUS"
fi
exit 0
"""


@unittest.skipUnless(BASH, "needs bash to run the check step's own script")
class NoReportCheckStep(unittest.TestCase):
    """The check step's own script, from action.yml, run with bash and a stub python3."""

    DECLARED = "${{ steps.requires.outputs.declared }}"
    FOUND = "${{ steps.fetch.outputs.found }}"

    def setUp(self):
        action = yaml.safe_load((ACTION / "action.yml").read_text(encoding="utf-8"))
        steps = [s for s in action["runs"]["steps"] if "--merge-cover" in s.get("run", "")]
        self.assertEqual(len(steps), 1)
        self.step = steps[0]
        self.work = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.work, True)
        self.log = self.work / "stub.log"
        with open(self.work / "python3", "w", encoding="utf-8", newline="\n") as handle:
            handle.write(STUB_COVER)
        (self.work / "python3").chmod(0o755)

    def run_step(self, found: str, declared: bool, status: int = 0):
        import os
        env = {}
        for key, value in self.step.get("env", {}).items():
            if str(value) == self.FOUND:
                env[key] = found
            elif str(value) == self.DECLARED:
                env[key] = "yes" if declared else ""
            else:
                env[key] = f"value-of-{key}"
        names = [k for k, v in self.step.get("env", {}).items() if str(v) == self.DECLARED]
        self.assertEqual(len(names), 1, "the declared output reaches the step through env")
        full = {**_clean_env(), **env, "GITHUB_ACTION_PATH": self.work.as_posix(),
                "RUNNER_TEMP": self.work.as_posix(), "STUB_LOG": self.log.as_posix(),
                "STUB_STATUS": str(status)}
        full["PATH"] = os.pathsep.join(
            [str(self.work), str(Path(BASH).parent), full.get("PATH", "")])
        return subprocess.run([BASH, "-c", self.step["run"]], env=full, capture_output=True,
                              text=True, timeout=60)

    def calls(self) -> list[str]:
        return self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []

    def said(self, ran) -> str:
        return ran.stdout + ran.stderr

    def test_the_declared_output_reaches_the_step_through_env_not_the_script_text(self):
        """Intent: the opt-in ruling, section C. The check step receives the install step's
        declared output in its env, never as an expression inside the script text."""
        self.assertNotIn("steps.requires", self.step["run"])
        self.assertIn(self.DECLARED, [str(v) for v in self.step.get("env", {}).values()])

    def test_a_declared_merge_passes_the_verdicts_and_is_not_called_untested(self):
        """Intent: the opt-in ruling, section C. With no report and a declaration, the cover
        is called with --rerun <RUNNER_TEMP>/rerun.txt, and an accepted merge's output does
        not say the merged tree was not tested."""
        ran = self.run_step("no", declared=True)
        self.assertEqual(ran.returncode, 0, self.said(ran))
        calls = self.calls()
        self.assertEqual(len(calls), 1, calls)
        self.assertIn("--merge-cover", calls[0])
        self.assertIn(f"--rerun {self.work.as_posix()}/rerun.txt", calls[0])
        self.assertNotRegex(self.said(ran), r"(?i)not tested")

    def test_an_undeclared_merge_is_called_without_the_verdicts_and_says_it_was_untested(self):
        """Intent: the opt-in ruling, section C. With no report and no declaration, the
        cover is called without --rerun, as released today, and an accepted merge's output
        says the merged tree was not tested."""
        ran = self.run_step("no", declared=False)
        self.assertEqual(ran.returncode, 0, self.said(ran))
        calls = self.calls()
        self.assertEqual(len(calls), 1, calls)
        self.assertIn("--merge-cover", calls[0])
        self.assertNotIn("--rerun", calls[0])
        self.assertRegex(self.said(ran), r"(?i)not tested")

    def test_a_declared_merge_the_cover_refuses_is_refused(self):
        """Intent: the opt-in ruling, section C. A refusal by the cover on a declared merge
        fails the step, with the REFUSED text and the cover's own words."""
        ran = self.run_step("no", declared=True, status=1)
        self.assertNotEqual(ran.returncode, 0, self.said(ran))
        self.assertIn("REFUSED", self.said(ran))
        self.assertIn("stub says: refused", self.said(ran))
        self.assertIn("--rerun", "".join(self.calls()))

    def test_an_undeclared_merge_the_cover_refuses_is_refused(self):
        """Intent: the opt-in ruling, section C. A refusal by the cover on an undeclared
        merge fails the step the same way, and still without --rerun."""
        ran = self.run_step("no", declared=False, status=1)
        self.assertNotEqual(ran.returncode, 0, self.said(ran))
        self.assertIn("REFUSED", self.said(ran))
        self.assertIn("stub says: refused", self.said(ran))
        calls = self.calls()
        self.assertEqual(len(calls), 1, calls)
        self.assertIn("--merge-cover", calls[0])
        self.assertNotIn("--rerun", calls[0])

    def test_with_a_report_the_call_is_the_same_declared_or_not(self):
        """Intent: the opt-in ruling, section C. With a report found, the check validates
        the report, with the verdicts file, and the declared output makes no difference."""
        seen = []
        for declared in (True, False):
            with self.subTest(declared=declared):
                self.log.unlink(missing_ok=True)
                ran = self.run_step("yes", declared=declared)
                self.assertEqual(ran.returncode, 0, self.said(ran))
                calls = self.calls()
                self.assertEqual(len(calls), 1, calls)
                self.assertIn("--report", calls[0])
                self.assertIn("--rerun", calls[0])
                self.assertNotIn("--merge-cover", calls[0])
                seen.append(calls)
        if len(seen) == 2:
            self.assertEqual(seen[0], seen[1])


class Parsing(unittest.TestCase):
    def test_malformed_json_refuses(self):
        with self.assertRaises(gr.ReportError):
            gr.parse_report("{not json")

    def test_a_json_list_refuses(self):
        with self.assertRaises(gr.ReportError):
            gr.parse_report("[]")


class Validation(unittest.TestCase):
    def findings(self, doc: dict, sha: str = SHA) -> list[str]:
        return gr.validate(doc, sha, REQUIRED)[0]

    def test_complete_passing_report_bound_to_the_commit_passes(self):
        self.assertEqual(self.findings(report()), [])

    def test_a_report_with_the_hooks_step_times_passes(self):
        """Regression guard for #251,not a failing test: the check ignores a key it
        does not know, so this passes before the hook writes steps and must after."""
        doc = report()
        doc["seconds"] = 9
        doc["steps"] = {"prune": 1, "freshness": 2, "enabled_lists": 0,
                        "gate_overhead": 1, "remainder": 5}
        self.assertEqual(self.findings(doc), [])

    def test_a_report_without_the_step_key_still_passes(self):
        """Regression guard for #251,not a failing test: a report from a hook that
        writes no steps passes the check."""
        doc = report()
        doc["seconds"] = 9
        self.assertNotIn("steps", doc)
        self.assertEqual(self.findings(doc), [])

    def test_report_for_a_different_commit_is_refused(self):
        findings = self.findings(report(commit=OTHER_SHA))
        self.assertTrue(any(OTHER_SHA in f and SHA in f for f in findings))

    def test_report_naming_no_commit_is_refused(self):
        doc = report()
        del doc["commit"]
        self.assertTrue(any("names no commit" in f for f in self.findings(doc)))

    def test_a_required_gate_missing_from_the_report_is_refused(self):
        doc = report(**{"typecheck": {"status": "pass"}})
        self.assertTrue(any("dead-variants" in f and "absent" in f for f in self.findings(doc)))

    def test_a_failing_gate_is_refused_with_its_detail(self):
        doc = report(**{
            "dead-variants": {"status": "fail", "detail": "two dead variants"},
            "typecheck": {"status": "pass"},
        })
        self.assertTrue(any("two dead variants" in f for f in self.findings(doc)))

    def test_gates_object_missing_entirely_is_refused(self):
        self.assertTrue(any("no gates object" in f for f in self.findings({"commit": SHA})))

    def test_an_extra_gate_is_a_note_not_a_finding(self):
        doc = report(**{
            "dead-variants": {"status": "pass"},
            "typecheck": {"status": "pass"},
            "some-future-gate": {"status": "pass"},
        })
        findings, notes = gr.validate(doc, SHA, REQUIRED)
        self.assertEqual(findings, [])
        self.assertTrue(any("some-future-gate" in n for n in notes))

    def test_a_skipped_gate_is_a_note_naming_it(self):
        """Intent: a disabled gate is named, and CI shows it as skipped rather than as
        drift between the hook and the list."""
        doc = {**report(), "skipped": ["eslint"]}
        findings, notes = gr.validate(doc, SHA, REQUIRED)
        self.assertEqual(findings, [])
        self.assertIn("eslint: skipped, off in profile.lock", notes)

    def test_a_required_gate_reported_as_skipped_is_refused(self):
        """Intent: the hook skips only what the list leaves out, so a required gate in skipped
        is a report that disagrees with the list."""
        doc = {**report(), "skipped": ["typecheck"]}
        self.assertTrue(any("typecheck" in f and "skipped" in f for f in self.findings(doc)))

    def test_flag_changes_are_notes(self):
        """Intent: every flag change is printed in the pre-push report."""
        doc = {**report(), "flag_changes": ["eslint: on -> off"]}
        findings, notes = gr.validate(doc, SHA, REQUIRED)
        self.assertEqual(findings, [])
        self.assertIn("flag changed: eslint: on -> off", notes)

    def test_skipped_that_is_not_a_list_is_refused(self):
        """Intent: unknown is not zero - an unreadable skipped list is not an empty one."""
        self.assertTrue(any("skipped" in f for f in self.findings({**report(), "skipped": "x"})))

    def test_an_empty_gates_object_refuses_every_required_gate(self):
        """An empty report must not read as 'nothing to check'."""
        findings = self.findings({"commit": SHA, "gates": {}})
        self.assertEqual(len(findings), len(REQUIRED))


class EndToEnd(unittest.TestCase):
    def setUp(self):
        self.work = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.work, True)
        self.gates = self.work / "gates"
        self.gates.write_text("\n".join(REQUIRED) + "\n", encoding="utf-8")
        self.config = self.work / "gate-config"
        self.config.write_text("deploy-branch=main\n", encoding="utf-8")

    def run_check(self, *extra: str, config: Path | None = None):
        args = [
            sys.executable, str(Path(gr.__file__)),
            "--sha", SHA,
            "--gates", str(self.gates),
            "--gate-config", str(config or self.config),
            *extra,
        ]
        return subprocess.run(args, capture_output=True, text=True)

    def write_report(self, doc: dict) -> Path:
        path = self.work / "report.json"
        path.write_text(json.dumps(doc), encoding="utf-8")
        return path

    def test_a_push_with_no_report_exits_non_zero(self):
        result = self.run_check("--report", str(self.work / "absent.json"))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("no report at", result.stderr)

    def test_a_complete_report_exits_zero(self):
        result = self.run_check("--report", str(self.write_report(report())))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_a_missing_gate_config_refuses_and_says_so(self):
        """Intent: an unreadable gate-config is never read as 'no exemption declared'."""
        result = self.run_check("--report", str(self.write_report(report())),
                                config=self.work / "absent-config")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("gate-config", result.stderr)

    def test_a_declared_exemption_is_read_from_gate_config(self):
        self.gates.write_text("ruff\ntests\n", encoding="utf-8")
        self.config.write_text(
            f"deploy-branch=main\nreport-skip={SCHEME_PATTERN} tests\n", encoding="utf-8")
        doc = {**report(ruff={"status": "pass"}), "skipped": ["tests"]}
        path = self.write_report(doc)
        ok = self.run_check("--report", str(path), "--ref", "refs/heads/scheme/r1/tests")
        self.assertEqual(ok.returncode, 0, ok.stderr)
        refused = self.run_check("--report", str(path), "--ref", "refs/heads/other")
        self.assertNotEqual(refused.returncode, 0)

    def test_a_skipped_gate_with_nothing_declared_refuses(self):
        self.gates.write_text("ruff\ntests\n", encoding="utf-8")
        doc = {**report(ruff={"status": "pass"}), "skipped": ["tests"]}
        result = self.run_check("--report", str(self.write_report(doc)),
                                "--ref", "refs/heads/scheme/r1/tests")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("skipped", result.stderr)


class GateConfigFile(unittest.TestCase):
    """The exemptions are read from the rendered gate-config, one report-skip= line each."""

    def load(self, text: str):
        path = Path(tempfile.mkdtemp()) / "gate-config"
        self.addCleanup(shutil.rmtree, path.parent, True)
        path.write_text(text, encoding="utf-8")
        return gr.load_gate_config(path)

    def test_no_report_skip_line_declares_nothing(self):
        skips, deploy = self.load("# stamp\ndeploy-branch=main\nconfig-dir=.gates\n")
        self.assertEqual((skips, deploy), ([], "main"))

    def test_a_line_names_a_pattern_and_its_gates(self):
        skips, _ = self.load(f"deploy-branch=main\nreport-skip={SCHEME_PATTERN} tests,lint\n")
        self.assertEqual(skips, [(SCHEME_PATTERN, ["tests", "lint"])])

    def test_a_missing_file_refuses(self):
        with self.assertRaises(gr.ReportError) as caught:
            gr.load_gate_config(Path("does-not-exist"))
        self.assertIn("gate-config", str(caught.exception))

    def test_a_line_that_is_not_pattern_then_gates_refuses(self):
        for line in ("report-skip=onlypattern", "report-skip=", "report-skip=a b c,"):
            with self.subTest(line=line), self.assertRaises(gr.ReportError):
                self.load(f"deploy-branch=main\n{line}\n")

    def test_an_invalid_pattern_refuses(self):
        with self.assertRaises(gr.ReportError):
            self.load("deploy-branch=main\nreport-skip=(unclosed tests\n")

    def test_an_exemption_without_a_deploy_branch_refuses(self):
        """Intent: with no deploy branch the never-exempt rule cannot be applied, so it fails
        closed rather than skipping the rule."""
        with self.assertRaises(gr.ReportError):
            self.load("report-skip=x tests\n")


class DeclaredExemptions(unittest.TestCase):
    """A skipped required gate is a finding unless the profile declared an exemption for it."""

    REQ = ["ruff", "tests"]

    def check(self, skipped: list[str], ref: str | None = None, skip_allowed=None,
              deploy_branch: str = "main", **extra):
        doc = {**report(**{n: {"status": "pass"} for n in self.REQ}), "skipped": skipped}
        doc.update(extra)
        kwargs = {}
        if skip_allowed is not None:
            kwargs["skip_allowed"] = skip_allowed
            kwargs["deploy_branch"] = deploy_branch
        if ref is None:
            return gr.validate(doc, SHA, self.REQ, **kwargs)
        return gr.validate(doc, SHA, self.REQ, ref, **kwargs)

    def refused(self, findings: list[str], gate: str = "tests") -> bool:
        return any(gate in f and "skipped" in f for f in findings)

    def test_with_nothing_declared_every_skipped_required_gate_is_a_finding(self):
        for ref in (None, "main", "scheme/r1/approved", "refs/heads/scheme/r1/tests"):
            for gate in self.REQ:
                with self.subTest(ref=ref, gate=gate):
                    findings, _ = self.check([gate], ref)
                    self.assertTrue(self.refused(findings, gate))

    def test_an_empty_declaration_is_the_same_as_none(self):
        findings, _ = self.check(["tests"], "scheme/r1/approved", skip_allowed=[])
        self.assertTrue(self.refused(findings))

    def test_a_declared_exemption_accepts_the_gate_on_a_matching_ref_as_a_note(self):
        for ref in ("scheme/r1/approved", "scheme/r1/tests", "refs/heads/scheme/r1/tests"):
            with self.subTest(ref=ref):
                findings, notes = self.check(["tests"], ref, skip_allowed=SCHEME_SKIP)
                self.assertEqual(findings, [])
                self.assertTrue(any(f"tests: skipped on ref {ref}" in n for n in notes))

    def test_a_declared_exemption_accepts_only_its_gate(self):
        findings, _ = self.check(["ruff"], "scheme/r1/approved", skip_allowed=SCHEME_SKIP)
        self.assertTrue(self.refused(findings, "ruff"))

    def test_a_ref_that_matches_only_as_a_substring_is_not_exempt(self):
        """Intent: the match is against the whole ref."""
        for ref in ("x/scheme/r1/approved", "scheme/r1/approved/x", "refs/heads/scheme/a/b/tests",
                    "main", "refs/heads/main", "scheme//tests"):
            with self.subTest(ref=ref):
                findings, _ = self.check(["tests"], ref, skip_allowed=SCHEME_SKIP)
                self.assertTrue(self.refused(findings))

    def test_with_no_ref_nothing_is_exempt(self):
        findings, _ = self.check(["tests"], skip_allowed=SCHEME_SKIP)
        self.assertTrue(self.refused(findings))

    def test_the_deploy_branch_is_never_exempt_even_when_a_pattern_matches_it(self):
        """Intent: a pull request into the deploy branch must have run every required gate."""
        greedy = [(".*", ["tests"])]
        for ref in ("main", "refs/heads/main"):
            with self.subTest(ref=ref):
                findings, _ = self.check(["tests"], ref, skip_allowed=greedy)
                self.assertTrue(self.refused(findings))
        findings, _ = self.check(["tests"], "refs/heads/other", skip_allowed=greedy)
        self.assertEqual(findings, [])

    def test_a_skipped_gate_left_out_of_gates_is_exempt_only_where_declared(self):
        """A report may list a skipped gate in `skipped` and leave it out of `gates`; where the
        exemption holds that is not also an absent gate, and elsewhere it is."""
        doc = {**report(ruff={"status": "pass"}), "skipped": ["tests"]}
        findings, notes = gr.validate(doc, SHA, self.REQ, "refs/heads/scheme/r1/tests",
                                      skip_allowed=SCHEME_SKIP, deploy_branch="main")
        self.assertEqual(findings, [])
        self.assertTrue(any("skipped on ref" in n for n in notes))
        findings, _ = gr.validate(doc, SHA, self.REQ, "refs/heads/main",
                                  skip_allowed=SCHEME_SKIP, deploy_branch="main")
        self.assertTrue(any("tests" in f and "absent" in f for f in findings))

    def test_an_absent_gate_not_listed_as_skipped_is_refused_even_on_an_exempt_ref(self):
        """Intent: the exemption is for a gate the report says it skipped, never for a report
        that simply lost the gate."""
        doc = {**report(ruff={"status": "pass"}), "skipped": []}
        findings, _ = gr.validate(doc, SHA, self.REQ, "scheme/r1/approved",
                                  skip_allowed=SCHEME_SKIP, deploy_branch="main")
        self.assertTrue(any("tests" in f and "absent" in f for f in findings))

    def test_a_failing_gate_is_not_made_a_pass_by_an_exemption(self):
        doc = report(ruff={"status": "pass"}, tests={"status": "fail"})
        doc["skipped"] = ["tests"]
        findings, _ = gr.validate(doc, SHA, self.REQ, "scheme/r1/approved",
                                  skip_allowed=SCHEME_SKIP, deploy_branch="main")
        self.assertTrue(any("status 'fail'" in f for f in findings))

    def test_order_and_duplicates_do_not_change_the_verdict(self):
        other = (r"scheme/x/.*", ["ruff"])
        first = SCHEME_SKIP[0]
        for entries in ([first, other], [other, first], [first, first, other]):
            with self.subTest(entries=entries):
                findings, _ = self.check(["tests", "ruff"], "scheme/r1/approved",
                                         skip_allowed=entries)
                self.assertTrue(self.refused(findings, "ruff"))
                self.assertFalse(self.refused(findings, "tests"))
                findings, _ = self.check(["ruff"], "scheme/x/y", skip_allowed=entries)
                self.assertEqual(findings, [])


class Graph:
    """A fake history: commit -> parents, plus which commits have reports and which trees merge."""

    def __init__(self, parents, reports=None, trees=None, merges=None, accepted=()):
        self._parents = parents
        self._reports = reports or {}
        self._trees = trees or {}
        self._merges = merges or {}
        self._accepted = set(accepted)
        self.report_lookups: list[str] = []

    def run(self, sha, required=REQUIRED):
        return gr.merge_cover(
            sha,
            required,
            self.parents,
            self.report_for,
            self.clean_merge_tree,
            self.tree_of,
            self.accepted,
        )

    def accepted(self, sha):
        return sha in self._accepted

    def parents(self, sha):
        return self._parents.get(sha, [])

    def report_for(self, sha):
        self.report_lookups.append(sha)
        return self._reports.get(sha)

    def clean_merge_tree(self, first, second):
        return self._merges.get((first, second))

    def tree_of(self, sha):
        return self._trees.get(sha, "")


def passing(sha):
    return report(commit=sha)


class MergeCover(unittest.TestCase):
    """A web-UI merge commit has no report, and is covered only when it adds nothing."""

    def simple_merge(self, **overrides):
        reports = {"a": passing("a"), "b": passing("b")}
        kwargs = dict(
            parents={"m": ["a", "b"]},
            reports=reports,
            trees={"m": "T"},
            merges={("a", "b"): "T"},
        )
        kwargs.update(overrides)
        return Graph(**kwargs)

    def test_two_covered_parents_and_a_matching_tree_pass(self):
        ok, why = self.simple_merge().run("m")
        self.assertTrue(ok, why)
        self.assertIn("a", why)
        self.assertIn("b", why)

    def test_a_parent_whose_report_fails_is_named(self):
        bad = {"commit": "b", "gates": {"typecheck": {"status": "fail"}, "dead-variants": {"status": "pass"}}}
        graph = self.simple_merge(reports={"a": passing("a"), "b": bad})
        ok, why = graph.run("m")
        self.assertFalse(ok)
        self.assertIn("b:", why)
        self.assertIn("typecheck", why)

    def test_a_first_parent_that_is_itself_an_accepted_merge_passes(self):
        graph = Graph(
            parents={"m2": ["m1", "c"], "m1": ["a", "b"]},
            reports={"a": passing("a"), "b": passing("b"), "c": passing("c")},
            trees={"m1": "T1", "m2": "T2"},
            merges={("a", "b"): "T1", ("m1", "c"): "T2"},
        )
        ok, why = graph.run("m2")
        self.assertTrue(ok, why)

    def test_a_chain_longer_than_the_cap_is_refused_naming_the_cap(self):
        depth = gr.MERGE_COVER_DEPTH_CAP + 5
        parents, trees, merges = {}, {}, {}
        for i in range(depth):
            parents[f"m{i}"] = [f"m{i + 1}", f"s{i}"]
            trees[f"m{i}"] = "T"
            merges[(f"m{i + 1}", f"s{i}")] = "T"
        reports = {f"s{i}": passing(f"s{i}") for i in range(depth)}
        reports[f"m{depth}"] = passing(f"m{depth}")
        ok, why = Graph(parents, reports, trees, merges).run("m0")
        self.assertFalse(ok)
        self.assertIn(str(gr.MERGE_COVER_DEPTH_CAP), why)
        self.assertIn("cap", why)

    def test_a_one_parent_commit_without_a_report_is_refused(self):
        ok, why = Graph(parents={"s": ["a"]}, reports={"a": passing("a")}).run("s")
        self.assertFalse(ok)
        self.assertIn("1 parent", why)

    def test_a_tree_that_differs_from_the_merge_is_refused(self):
        ok, why = self.simple_merge(trees={"m": "OTHER"}).run("m")
        self.assertFalse(ok)
        self.assertIn("differs", why)

    def test_a_conflicting_merge_is_refused(self):
        ok, why = self.simple_merge(merges={}).run("m")
        self.assertFalse(ok)
        self.assertIn("do not merge cleanly", why)

    def test_a_commit_with_its_own_report_passes_without_consulting_parents(self):
        graph = Graph(parents={"m": ["a", "b"]}, reports={"m": passing("m")})
        ok, _ = graph.run("m")
        self.assertTrue(ok)
        self.assertEqual(graph.report_lookups, ["m"])

    def test_an_accepted_first_parent_and_a_reported_second_parent_pass(self):
        graph = self.simple_merge(reports={"b": passing("b")}, accepted={"a"})
        ok, why = graph.run("m")
        self.assertTrue(ok, why)
        self.assertNotIn("a", graph.report_lookups)

    def test_an_accepted_first_parent_does_not_cover_an_unreported_second_parent(self):
        graph = self.simple_merge(reports={}, accepted={"a"})
        ok, why = graph.run("m")
        self.assertFalse(ok)
        self.assertIn("b:", why)

    def test_an_accepted_first_parent_does_not_excuse_a_tree_with_changes_of_its_own(self):
        graph = self.simple_merge(reports={"b": passing("b")}, trees={"m": "OTHER"}, accepted={"a"})
        ok, why = graph.run("m")
        self.assertFalse(ok)
        self.assertIn("differs", why)

    def test_an_accepted_commit_at_depth_one_ends_a_chain_longer_than_the_cap(self):
        depth = gr.MERGE_COVER_DEPTH_CAP + 5
        parents, trees, merges = {}, {}, {}
        for i in range(depth):
            parents[f"m{i}"] = [f"m{i + 1}", f"s{i}"]
            trees[f"m{i}"] = "T"
            merges[(f"m{i + 1}", f"s{i}")] = "T"
        reports = {f"s{i}": passing(f"s{i}") for i in range(depth)}
        ok, why = Graph(parents, reports, trees, merges, accepted={"m1"}).run("m0")
        self.assertTrue(ok, why)

    def test_an_accepted_commit_passes_on_its_own_without_a_report(self):
        ok, why = Graph(parents={}, accepted={"x"}).run("x")
        self.assertTrue(ok, why)
        self.assertIn("already on the branch", why)

    def test_a_commit_with_its_own_failing_report_is_refused_without_merge_logic(self):
        bad = {"commit": "m", "gates": {"typecheck": {"status": "fail"}, "dead-variants": {"status": "pass"}}}
        graph = self.simple_merge(reports={"m": bad, "a": passing("a"), "b": passing("b")})
        ok, why = graph.run("m")
        self.assertFalse(ok)
        self.assertIn("its report fails", why)

    def test_a_covered_commit_whose_report_skips_a_required_gate_is_refused(self):
        """Intent: merge cover grants no exemption, so a parent's skipped required gate stays
        a finding whatever a profile declares for a ref."""
        skipped = {**passing("b"), "skipped": ["typecheck"]}
        graph = self.simple_merge(reports={"a": passing("a"), "b": skipped})
        ok, why = graph.run("m")
        self.assertFalse(ok)
        self.assertIn("skipped", why)


class MergeCoverAgainstRealGit(unittest.TestCase):
    """The same rule over a real repository: real parents, real merge-tree, injected reports."""

    def git(self, *args):
        result = subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.test", "-c", "commit.gpgsign=false", *args],
            cwd=self.repo,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def commit_file(self, name):
        (self.repo / name).write_text(name, encoding="utf-8")
        self.git("add", name)
        self.git("commit", "-m", name)
        return self.git("rev-parse", "HEAD")

    def run_cover(self, sha, reports):
        return gr.merge_cover(
            sha,
            REQUIRED,
            lambda s: gr.git_parents(s, self.repo),
            lambda s: reports.get(s),
            lambda a, b: gr.git_clean_merge_tree(a, b, self.repo),
            lambda s: gr.git_tree_of(s, self.repo),
            lambda s: False,
        )

    def setUp(self):
        self.repo = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.repo, True)
        self.git("init", "-q", "-b", "main")
        self.base = self.commit_file("base.txt")
        self.git("checkout", "-q", "-b", "side")
        self.side = self.commit_file("side.txt")
        self.git("checkout", "-q", "main")
        self.main = self.commit_file("main.txt")
        self.reports = {s: passing(s) for s in (self.main, self.side)}

    def test_a_real_clean_merge_commit_passes_and_an_amended_one_is_refused(self):
        self.git("merge", "--no-ff", "-m", "merge", "side")
        merge = self.git("rev-parse", "HEAD")
        ok, why = self.run_cover(merge, self.reports)
        self.assertTrue(ok, why)

        (self.repo / "extra.txt").write_text("sneaked in", encoding="utf-8")
        self.git("add", "extra.txt")
        self.git("commit", "--amend", "--no-edit")
        amended = self.git("rev-parse", "HEAD")
        ok, why = self.run_cover(amended, self.reports)
        self.assertFalse(ok)
        self.assertIn("differs", why)

    def test_git_is_accepted_follows_ancestry_of_the_prior_tip(self):
        tip = self.git("rev-parse", "main")
        accepted = gr.git_is_accepted(tip, self.repo)
        self.assertTrue(accepted(self.base))
        self.assertTrue(accepted(tip))
        self.assertFalse(accepted(self.side))
        self.assertFalse(accepted("0123456789abcdef0123456789abcdef01234567"))

    def test_git_is_accepted_accepts_nothing_for_a_new_branch(self):
        for before in ("", "0" * 40):
            accepted = gr.git_is_accepted(before, self.repo)
            self.assertFalse(accepted(self.base), before)


class MergeCoverRun(unittest.TestCase):
    """gate_report.py --merge-cover run whole, in a clone of a real origin whose reports are
    published as the hook publishes them."""

    def git(self, cwd: Path, *args: str, data: str | None = None) -> str:
        done = subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.test",
             "-c", "commit.gpgsign=false", *args],
            cwd=cwd, input=data, capture_output=True, text=True, env=_clean_env(), check=True)
        return done.stdout.strip()

    def setUp(self):
        self.work = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.work, True)
        self.origin = self.work / "origin.git"
        self.git(self.work, "init", "-q", "--bare", "-b", "main", str(self.origin))
        for key in ("uploadpack.allowReachableSHA1InWant", "uploadpack.allowAnySHA1InWant"):
            self.git(self.origin, "config", key, "true")
        self.seed = self.work / "seed"
        self.git(self.work, "init", "-q", "-b", "main", str(self.seed))
        self.git(self.seed, "remote", "add", "origin", str(self.origin))
        self.gates = self.work / "gates"
        self.gates.write_text("secret-scan\n", encoding="utf-8")
        self.config = self.work / "gate-config"
        self.config.write_text("deploy-branch=main\n", encoding="utf-8")
        self.base = self.commit("base.txt")

    def commit(self, name: str) -> str:
        (self.seed / name).write_text(name, encoding="utf-8")
        self.git(self.seed, "add", name)
        self.git(self.seed, "commit", "-q", "-m", name)
        return self.git(self.seed, "rev-parse", "HEAD")

    def merge(self, into: str, other: str) -> str:
        """A merge made as the server makes one, on the branch `into`."""
        self.git(self.seed, "checkout", "-q", into)
        self.git(self.seed, "merge", "-q", "--no-ff", "-m", "merge", other)
        return self.git(self.seed, "rev-parse", "HEAD")

    def publish(self, sha: str, status: str) -> None:
        doc = json.dumps({"commit": sha, "gates": {"secret-scan": {"status": status}}})
        blob = self.git(self.seed, "hash-object", "-w", "--stdin", data=doc)
        # No newline: text mode on Windows would make it part of the file name.
        tree = self.git(self.seed, "mktree", data=f"100644 blob {blob}\treport.json")
        commit = self.git(self.seed, "commit-tree", tree, "-m", "report")
        self.git(self.seed, "push", "-q", "origin", f"{commit}:refs/tags/gate-report/t/{sha}")

    def push_all(self) -> None:
        self.git(self.seed, "push", "-q", "origin", "--all")

    def cover(self, sha: str, before: str, depth: int | None = None):
        clone = self.work / f"clone{depth or 'full'}"
        options = [f"--depth={depth}"] if depth else []
        self.git(self.work, "clone", "-q", *options, self.origin.as_uri(), str(clone))
        return subprocess.run(
            [sys.executable, "-B", str(Path(gr.__file__)), "--merge-cover", "--sha", sha,
             "--before", before, "--gates", str(self.gates), "--gate-config", str(self.config)],
            cwd=clone, capture_output=True, text=True, env=_clean_env())

    def merge_onto_a_feature_head(self, status: str) -> tuple[str, str]:
        """(the server-side merge of main into feature, the feature head before it)."""
        self.git(self.seed, "checkout", "-q", "-b", "feature")
        head = self.commit("feature.txt")
        self.git(self.seed, "checkout", "-q", "main")
        self.publish(self.commit("main.txt"), "pass")
        merge = self.merge("feature", "main")
        self.publish(head, status)
        self.push_all()
        return merge, head

    def test_a_merge_onto_a_head_whose_report_fails_is_refused(self):
        """Intent: a server-side merge does not cover a failure the branch already held."""
        merge, head = self.merge_onto_a_feature_head("fail")
        ran = self.cover(merge, head)
        self.assertEqual(ran.returncode, 1, ran.stdout + ran.stderr)
        self.assertIn(f"{head}: its report fails", ran.stderr)

    def accepted_merge(self, depth: int | None):
        """main's tip before the update is itself a server-side merge with no report, over a
        base with no report; main then moves on, so a depth-1 clone's tip hides the base."""
        self.git(self.seed, "checkout", "-q", "-b", "feature")
        head = self.commit("feature.txt")
        self.publish(head, "pass")
        self.git(self.seed, "checkout", "-q", "-b", "side", self.base)
        self.publish(self.commit("side.txt"), "pass")
        server_merge = self.merge("main", "side")
        merge = self.merge("feature", server_merge)
        self.git(self.seed, "checkout", "-q", "main")
        self.commit("later.txt")
        self.push_all()
        return self.cover(merge, head, depth)

    def test_a_merge_of_a_deploy_server_merge_is_accepted_in_a_full_clone(self):
        """Characterisation: two passing parents are still accepted."""
        ran = self.accepted_merge(None)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)

    def test_a_merge_of_a_deploy_server_merge_is_accepted_in_a_shallow_clone(self):
        """Characterisation: two passing parents are still accepted in a shallow checkout,
        where the deploy branch has to be fetched whole."""
        ran = self.accepted_merge(1)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)

    def test_a_gate_config_that_cannot_be_read_refuses(self):
        """Intent: an unread gate-config names no deploy branch, and nothing is assumed."""
        merge, head = self.merge_onto_a_feature_head("pass")
        self.config.unlink()
        ran = self.cover(merge, head)
        self.assertEqual(ran.returncode, 1, ran.stdout + ran.stderr)
        self.assertIn("REFUSED:", ran.stderr)
        self.assertIn("gate-config", ran.stderr)

    def test_no_before_does_not_read_gate_config(self):
        """Characterisation: with no history to accept, gate-config is not needed."""
        merge, head = self.merge_onto_a_feature_head("pass")
        self.config.unlink()
        for before in ("", "0" * 40):
            with self.subTest(before=before):
                ran = self.cover(merge, before, depth=None if before else 50)
                self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)

    def no_report_on_main(self, config: str) -> subprocess.CompletedProcess:
        """A merge whose main parent has no report, so only accepted history would cover it."""
        self.git(self.seed, "checkout", "-q", "-b", "feature")
        head = self.commit("feature.txt")
        self.publish(head, "pass")
        self.push_all()
        merge = self.git(self.seed, "commit-tree", f"{head}^{{tree}}", "-p", head,
                         "-p", self.base, "-m", "merge")
        self.git(self.seed, "push", "-q", "origin", f"{merge}:refs/heads/update")
        self.config.write_text(config, encoding="utf-8")
        return self.cover(merge, head)

    def test_a_deploy_branch_that_cannot_be_fetched_accepts_no_history(self):
        """Intent: a failed lookup never reads as covered, and says which branch."""
        ran = self.no_report_on_main("deploy-branch=absent\n")
        self.assertEqual(ran.returncode, 1, ran.stdout + ran.stderr)
        self.assertIn("could not fetch the deploy branch absent", ran.stderr)

    def test_no_deploy_branch_accepts_no_history(self):
        """Intent: with no deploy branch named, no history is accepted, and it says so."""
        ran = self.no_report_on_main("config-dir=.gates\n")
        self.assertEqual(ran.returncode, 1, ran.stdout + ran.stderr)
        self.assertIn("no deploy-branch", ran.stderr)


class AcceptedHistoryDeployName(unittest.TestCase):
    """The deploy branch is put into a refspec, so it is validated before git sees it."""

    def test_a_malformed_deploy_branch_accepts_no_history_and_fetches_nothing(self):
        """Intent: a value that is not a branch name never reaches a fetch."""
        for bad in ("", "-main", "a..b", "ma in", "main:refs/heads/x", "main*", "a" * 101):
            with self.subTest(deploy=bad), \
                    unittest.mock.patch.object(gr, "_git") as ran, \
                    contextlib.redirect_stderr(io.StringIO()) as err:
                accepted = gr.accepted_history(SHA, bad)
                self.assertFalse(accepted(SHA))
                ran.assert_not_called()
                self.assertIn("not a usable branch name", err.getvalue())


class RerunVerdicts(unittest.TestCase):
    """A gate the profile lists in report-rerun= is judged again in CI, and a CI fail beats a
    report pass."""

    def findings(self, rerun, doc=None) -> list[str]:
        return gr.validate(doc or report(), SHA, REQUIRED, rerun=rerun)[0]

    def test_a_ci_fail_against_a_report_pass_names_the_mismatch(self):
        found = self.findings({"typecheck": "fail"})
        self.assertEqual(len(found), 1)
        self.assertIn("typecheck", found[0])
        self.assertIn("disagree", found[0])

    def test_a_ci_pass_changes_nothing(self):
        self.assertEqual(self.findings({"typecheck": "pass", "dead-variants": "pass"}), [])

    def test_no_list_behaves_as_before(self):
        self.assertEqual(self.findings(None), [])
        self.assertEqual(self.findings({}), [])
        bad = {"commit": SHA, "gates": {"dead-variants": {"status": "pass"}}}
        self.assertEqual(self.findings(None, bad), gr.validate(bad, SHA, REQUIRED)[0])

    def test_a_ci_pass_never_stands_in_for_a_missing_report_entry(self):
        bad = {"commit": SHA, "gates": {"dead-variants": {"status": "pass"}}}
        found = self.findings({"typecheck": "pass"}, bad)
        self.assertTrue(any("typecheck" in f and "absent" in f for f in found))

    def test_a_ci_fail_where_the_report_also_failed_is_still_a_finding(self):
        bad = report(**{"dead-variants": {"status": "pass"}, "typecheck": {"status": "fail"}})
        found = self.findings({"typecheck": "fail"}, bad)
        self.assertTrue(any("CI" in f and "typecheck" in f for f in found))

    def test_a_listed_gate_with_no_verdict_is_a_finding(self):
        found = self.findings({"typecheck": "missing"})
        self.assertTrue(any("typecheck" in f and "no CI re-run verdict" in f for f in found))


class MergeTested(unittest.TestCase):
    """A merge commit with no report of its own needs a passing tests verdict for its own
    tree, read from the re-run verdicts."""

    def test_a_passing_tests_verdict_is_accepted(self):
        """Intent: the operator's ruling that a merge commit needs a passing test run on
        its own tree."""
        self.assertEqual(gr.merge_tested({"tests": "pass"})[0], True)

    def test_a_failing_tests_verdict_is_refused_and_says_it_failed(self):
        """Intent: the operator's ruling that a run that fails refuses the commit."""
        ok, why = gr.merge_tested({"tests": "fail"})
        self.assertFalse(ok)
        self.assertIn("failed", why)

    def test_no_verdict_is_refused_and_says_there_is_none(self):
        """Intent: the operator's ruling that a run that could not happen refuses the
        commit, and a missing or unreadable verdict is never a pass."""
        for verdicts in (None, {}, {"tests": "missing"}):
            with self.subTest(verdicts=verdicts):
                ok, why = gr.merge_tested(verdicts)
                self.assertFalse(ok)
                self.assertIn("no tests verdict", why)

    def test_an_unknown_status_is_refused(self):
        """Intent: the ticket's Edge cases, an unknown status string is refused."""
        self.assertFalse(gr.merge_tested({"tests": "skipped"})[0])


class RerunFiles(unittest.TestCase):
    def path(self, text: str) -> Path:
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        path = folder / "file"
        path.write_text(text, encoding="utf-8")
        return path

    def test_report_rerun_lines_are_read_once_each_in_order(self):
        path = self.path("deploy-branch=main\nreport-rerun=b\nreport-rerun=a\nreport-rerun=b\n")
        self.assertEqual(gr.load_rerun_gates(path), ["b", "a"])

    def test_no_line_lists_nothing(self):
        self.assertEqual(gr.load_rerun_gates(self.path("deploy-branch=main\n")), [])

    def test_a_malformed_line_refuses(self):
        for line in ("report-rerun=", "report-rerun=two words", "report-rerun=../x"):
            with self.subTest(line=line), self.assertRaises(gr.ReportError):
                gr.load_rerun_gates(self.path(f"{line}\n"))

    def test_verdicts_are_read_and_an_unlisted_or_absent_one_is_missing(self):
        path = self.path("secret-scan pass\nidentity fail\n")
        self.assertEqual(gr.load_rerun_verdicts(path, ["secret-scan", "identity", "x"]),
                         {"secret-scan": "pass", "identity": "fail", "x": "missing"})
        self.assertEqual(gr.load_rerun_verdicts(Path("absent"), ["x"]), {"x": "missing"})


def _clean_env() -> dict:
    import os
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


@unittest.skipUnless(shutil.which("sh") and shutil.which("git"), "needs sh and git")
class RerunAgainstARealCore(unittest.TestCase):
    """rerun.sh fetches githooks/ at the core tag from a local bare repository, never GitHub,
    and runs each listed gate on the pushed commit."""

    SOURCE = "acme/core"
    TAG = "v9.9.9"

    def git(self, cwd: Path, *args: str) -> str:
        done = subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.test",
             "-c", "commit.gpgsign=false", *args],
            cwd=cwd, capture_output=True, text=True, env=_clean_env(), check=True)
        return done.stdout.strip()

    def setUp(self):
        self.work = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.work, True)
        # A core: a copy of this repository's githooks/, committed and tagged.
        seed = self.work / "seed"
        shutil.copytree(ROOT / "githooks", seed / "githooks",
                        ignore=shutil.ignore_patterns("__pycache__"))
        self.git(self.work, "init", "-q", str(seed))
        self.git(seed, "add", "-A")
        self.git(seed, "commit", "-q", "-m", "core")
        self.git(seed, "tag", self.TAG)
        self.bases = self.work / "bases"
        bare = self.bases / "acme" / "core.git"
        bare.parent.mkdir(parents=True)
        self.git(self.work, "clone", "-q", "--bare", str(seed), str(bare))
        # The pushed repository: a clean commit, then a second one a test fills in.
        self.repo = self.work / "repo"
        self.git(self.work, "init", "-q", str(self.repo))
        (self.repo / "a.txt").write_text("hello\n", encoding="utf-8")
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "-m", "one")
        self.before = self.git(self.repo, "rev-parse", "HEAD")
        self.temp = self.work / "temp"
        self.temp.mkdir()

    def push(self, text: str) -> str:
        (self.repo / "b.txt").write_text(text, encoding="utf-8")
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "-m", "two")
        return self.git(self.repo, "rev-parse", "HEAD")

    def config(self, *lines: str, tag: str | None = None) -> Path:
        path = self.work / "gate-config"
        body = [f"core-source={self.SOURCE}", f"core-tag={tag or self.TAG}", "deploy-branch=main",
                *lines]
        path.write_text("\n".join(body) + "\n", encoding="utf-8")
        return path

    def rerun(self, sha: str, config: Path, **extra_env: str):
        env = {**_clean_env(), "SHA": sha, "BEFORE": self.before, "GATE_CONFIG": str(config),
               "RUNNER_TEMP": str(self.temp), "CORE_URL_BASE": self.bases.as_uri(), **extra_env}
        env.pop("PUSH_REMOTE_REF", None)
        return subprocess.run(["sh", str(ACTION / "rerun.sh")], cwd=self.repo, env=env,
                              capture_output=True, text=True)

    def check(self, sha: str, config: Path, doc: dict):
        gates = self.work / "gates"
        gates.write_text("secret-scan\n", encoding="utf-8")
        path = self.work / "report.json"
        path.write_text(json.dumps(doc), encoding="utf-8")
        return subprocess.run(
            [sys.executable, str(Path(gr.__file__)), "--sha", sha, "--gates", str(gates),
             "--gate-config", str(config), "--report", str(path),
             "--rerun", str(self.temp / "rerun.txt")],
            capture_output=True, text=True)

    def passing_report(self, sha: str) -> dict:
        return {"commit": sha, "gates": {"secret-scan": {"status": "pass"}}}

    def test_a_credential_the_report_missed_fails_the_check_naming_the_mismatch(self):
        sha = self.push("-----BEGIN " + "RSA PRIVATE KEY" + "-----\n")
        config = self.config("report-rerun=secret-scan")
        ran = self.rerun(sha, config)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
        self.assertIn("secret-scan", ran.stdout)
        checked = self.check(sha, config, self.passing_report(sha))
        self.assertNotEqual(checked.returncode, 0)
        self.assertIn("disagree", checked.stderr)
        self.assertIn("secret-scan", checked.stderr)

    def test_a_clean_commit_passes_the_rerun_and_the_check(self):
        sha = self.push("nothing to see\n")
        config = self.config("report-rerun=secret-scan", "report-rerun=secret-scan")
        ran = self.rerun(sha, config)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
        self.assertEqual(ran.stdout.count("secret-scan"), 1, "a gate listed twice runs once")
        checked = self.check(sha, config, self.passing_report(sha))
        self.assertEqual(checked.returncode, 0, checked.stderr)

    KEY_LINE = "-----BEGIN " + "RSA PRIVATE KEY" + "-----\n"

    def deploy_config(self) -> str:
        """gate-config written in the pushed repository, where the gates read it, committed
        and tracked as origin/main. Returns that commit."""
        path = self.repo / ".githooks" / "gate-config"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("deploy-branch=main\n", encoding="utf-8")
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "-m", "config")
        sha = self.git(self.repo, "rev-parse", "HEAD")
        self.git(self.repo, "update-ref", "refs/remotes/origin/main", sha)
        return sha

    def test_a_rerun_finds_what_an_earlier_push_of_the_branch_added(self):
        """Intent: the CI re-run, with no PUSH_REMOTE_REF, does not lose a failure to a
        later push of a feature branch."""
        self.deploy_config()
        self.before = self.push(self.KEY_LINE)
        (self.repo / "c.txt").write_text("clean\n", encoding="utf-8")
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "-m", "three")
        sha = self.git(self.repo, "rev-parse", "HEAD")
        ran = self.rerun(sha, self.config("report-rerun=secret-scan"))
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
        self.assertIn("rerun secret-scan: FAIL", ran.stdout)

    def test_a_rerun_on_the_deploy_branch_checks_the_range_as_pushed(self):
        """Characterisation: the deploy ref already at the pushed commit does not empty the
        range of a push to the deploy branch."""
        self.before = self.deploy_config()
        sha = self.push(self.KEY_LINE)
        self.git(self.repo, "update-ref", "refs/remotes/origin/main", sha)
        ran = self.rerun(sha, self.config("report-rerun=secret-scan"))
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
        self.assertIn("rerun secret-scan: FAIL", ran.stdout)

    def test_a_tag_missing_from_the_core_fails_the_step(self):
        sha = self.push("nothing to see\n")
        ran = self.rerun(sha, self.config("report-rerun=secret-scan", tag="v0.0.1"))
        self.assertNotEqual(ran.returncode, 0)
        self.assertIn("v0.0.1", ran.stdout + ran.stderr)

    def test_a_missing_core_repository_fails_the_step(self):
        sha = self.push("nothing to see\n")
        config = self.work / "gate-config"
        config.write_text("core-source=acme/absent\ncore-tag=v9.9.9\ndeploy-branch=main\n"
                          "report-rerun=secret-scan\n", encoding="utf-8")
        self.assertNotEqual(self.rerun(sha, config).returncode, 0)

    def test_no_list_runs_nothing_and_needs_no_fetch(self):
        sha = self.push("nothing to see\n")
        config = self.work / "gate-config"
        config.write_text("deploy-branch=main\n", encoding="utf-8")
        ran = self.rerun(sha, config)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
        self.assertFalse((self.temp / "rerun.txt").exists())

    def test_a_list_with_no_core_source_fails_the_step(self):
        sha = self.push("nothing to see\n")
        config = self.work / "gate-config"
        config.write_text("deploy-branch=main\nreport-rerun=secret-scan\n", encoding="utf-8")
        self.assertNotEqual(self.rerun(sha, config).returncode, 0)

    def test_a_listed_gate_the_core_does_not_have_fails_the_step(self):
        sha = self.push("nothing to see\n")
        ran = self.rerun(sha, self.config("report-rerun=no-such-gate"))
        self.assertNotEqual(ran.returncode, 0)
        self.assertIn("no-such-gate", ran.stdout + ran.stderr)

    def test_a_gate_named_in_the_environment_runs_with_no_report_rerun_line(self):
        """Intent: the operator's ruling that the report check runs a named gate itself on
        the no-report path, so it needs no report-rerun= line in the profile."""
        sha = self.push("nothing to see\n")
        ran = self.rerun(sha, self.config(), RERUN_GATES="secret-scan")
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
        verdicts = self.temp / "rerun.txt"
        self.assertTrue(verdicts.exists(), ran.stdout + ran.stderr)
        self.assertEqual(verdicts.read_text(encoding="utf-8").splitlines(), ["secret-scan pass"])

    def test_a_gate_named_in_the_environment_that_the_core_lacks_fails_the_step(self):
        """Intent: a run that could not happen refuses, as for a listed gate."""
        sha = self.push("nothing to see\n")
        ran = self.rerun(sha, self.config(), RERUN_GATES="no-such-gate")
        self.assertNotEqual(ran.returncode, 0)
        self.assertIn("no-such-gate", ran.stdout + ran.stderr)


# The stand-in for python3 on PATH. It logs every call. On `-m venv <dir>` it makes <dir>/bin with
# python, python3 and pip, each a copy of the venv tool below, and makes no real environment.
STUB_PYTHON3 = """#!/bin/sh
printf 'python3 %s\\n' "$*" >> "$STUB_LOG"
if [ "$1" = "-m" ] && [ "$2" = "venv" ]; then
  if [ "${STUB_VENV_STATUS:-0}" != "0" ]; then
    echo "stub venv failure" >&2
    exit "$STUB_VENV_STATUS"
  fi
  for dir; do :; done
  printf 'VENV-DIR %s\\n' "$dir" >> "$STUB_LOG"
  mkdir -p "$dir/bin" || exit 1
  for tool in python python3 pip; do
    cp "$STUB_DIR/venv-tool" "$dir/bin/$tool" && chmod +x "$dir/bin/$tool" || exit 1
  done
fi
exit 0
"""

# What runs inside the stub venv, whichever of the three names the script uses. It logs the call,
# keeps a copy of the file after -r, and exits with the status the test chose.
STUB_VENV_TOOL = """#!/bin/sh
printf 'venv-%s %s\\n' "$(basename "$0")" "$*" >> "$STUB_LOG"
prev=""
for arg in "$@"; do
  if [ "$prev" = "-r" ]; then
    cp "$arg" "$STUB_DIR/seen-requirements"
    sibling="$(dirname "$arg")/base.txt"
    if [ -f "$sibling" ]; then cp "$sibling" "$STUB_DIR/seen-sibling"; fi
  fi
  prev="$arg"
done
if [ "${STUB_PIP_STATUS:-0}" != "0" ]; then
  echo "ERROR: stub pip failure" >&2
  exit "$STUB_PIP_STATUS"
fi
exit 0
"""

# A pip found on PATH outside any venv: reaching it is the fault the tests look for.
STUB_OUTER_PIP = """#!/bin/sh
printf 'outer-pip %s\\n' "$*" >> "$STUB_LOG"
exit 0
"""

FAKE_READER = """decl_requires() { echo fake-reqs.txt; }
decl_is_directive() { return 1; }
"""


@unittest.skipUnless(shutil.which("sh") and shutil.which("git"), "needs sh and git")
class RequiresInstall(unittest.TestCase):
    """requires.sh installs the requirements a profile declares into a venv, from the commit.
    A stub python3 stands first on PATH: no network, and no real pip."""

    def git(self, *args: str) -> str:
        done = subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.test",
             "-c", "commit.gpgsign=false", *args],
            cwd=self.repo, capture_output=True, text=True, env=_clean_env(), check=True)
        return done.stdout.strip()

    def put(self, name: str, text: str) -> None:
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)

    def commit(self, files: dict[str, str]) -> str:
        for name, text in files.items():
            self.put(name, text)
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "change")
        return self.git("rev-parse", "HEAD")

    def declare(self, *lines: str, files: dict[str, str] | None = None) -> str:
        text = "".join(f"{line}\n" for line in ("tests", *lines))
        return self.commit({".github/test-roots": text, **(files or {})})

    def setUp(self):
        self.work = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.work, True)
        self.repo = self.work / "repo"
        self.repo.mkdir()
        self.git("init", "-q")
        self.temp = self.work / "temp"
        self.temp.mkdir()
        self.stubs = self.work / "stubs"
        self.stubs.mkdir()
        for name, text in (("python3", STUB_PYTHON3), ("venv-tool", STUB_VENV_TOOL),
                           ("pip", STUB_OUTER_PIP), ("pip3", STUB_OUTER_PIP)):
            with open(self.stubs / name, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
            (self.stubs / name).chmod(0o755)
        self.log = self.work / "stub.log"
        self.github_path = self.work / "github-path"
        self.github_path.write_text("existing\n", encoding="utf-8")
        self.github_output = self.work / "github-output"
        self.github_output.write_text("first\n", encoding="utf-8")
        # A profile: a gate-config and the reader beside it, the way sync renders them.
        reader = (ROOT / "githooks" / "lib" / "test_decl.sh").read_text(encoding="utf-8")
        self.commit({".githooks/gate-config": "config-dir=.github\ndeploy-branch=main\n",
                     ".githooks/lib/test_decl.sh": reader})

    def install(self, sha: str, config: str = ".githooks/gate-config", **extra: str):
        import os
        shell = shutil.which("sh")
        env = {**_clean_env(), "SHA": sha, "GATE_CONFIG": config,
               "RUNNER_TEMP": self.temp.as_posix(), "GITHUB_PATH": self.github_path.as_posix(),
               "GITHUB_OUTPUT": self.github_output.as_posix(),
               "STUB_LOG": self.log.as_posix(), "STUB_DIR": self.stubs.as_posix(), **extra}
        env["PATH"] = os.pathsep.join(
            [str(self.stubs), str(Path(shell).parent), env.get("PATH", "")])
        return subprocess.run([shell, str(ACTION / "requires.sh")], cwd=self.repo, env=env,
                              capture_output=True, text=True, timeout=60)

    def calls(self) -> list[str]:
        if not self.log.exists():
            return []
        return self.log.read_text(encoding="utf-8").splitlines()

    def venv_dirs(self) -> list[str]:
        return [line[len("VENV-DIR "):] for line in self.calls() if line.startswith("VENV-DIR ")]

    def pip_runs(self) -> list[str]:
        """Calls of a venv tool, by whichever name, that install from a file."""
        return [line for line in self.calls()
                if line.startswith("venv-") and " install " in line and " -r " in line]

    def seen(self) -> str | None:
        path = self.stubs / "seen-requirements"
        return path.read_text(encoding="utf-8") if path.exists() else None

    def said(self, ran) -> str:
        return ran.stdout + ran.stderr

    def assert_github_path_untouched(self):
        self.assertEqual(self.github_path.read_text(encoding="utf-8"), "existing\n")

    def assert_nothing_installed(self, ran):
        """Exit 0 shows requires.sh exists and ran: a missing script does not exit 0."""
        self.assertEqual(ran.returncode, 0, self.said(ran))
        self.assertEqual(self.calls(), [])
        self.assert_github_path_untouched()

    def test_a_declared_file_gets_a_venv_made_by_python3_under_the_runner_temp(self):
        """Intent: the suite-requirements declaration, section B. python3 -m venv makes the
        environment in a directory under RUNNER_TEMP."""
        sha = self.declare("requires: deps/req.txt", files={"deps/req.txt": "alpha==1\n"})
        ran = self.install(sha)
        self.assertEqual(ran.returncode, 0, self.said(ran))
        self.assertTrue([c for c in self.calls() if c.startswith("python3 -m venv ")],
                        "python3 -m venv was not run")
        dirs = self.venv_dirs()
        self.assertEqual(len(dirs), 1, self.calls())
        self.assertTrue(dirs[0].startswith(self.temp.as_posix() + "/"), dirs[0])

    def test_pip_runs_inside_the_venv_on_the_declared_file(self):
        """Intent: the suite-requirements declaration, section B. The venv's own python (or
        python3, or pip) installs from the declared file, whose content is the commit's."""
        sha = self.declare("requires: deps/req.txt", files={"deps/req.txt": "alpha==1\n"})
        ran = self.install(sha)
        self.assertEqual(ran.returncode, 0, self.said(ran))
        self.assertEqual(len(self.pip_runs()), 1, self.calls())
        self.assertEqual(self.seen(), "alpha==1\n")

    def test_nothing_is_installed_outside_the_venv(self):
        """Intent: the suite-requirements declaration, section B. No pip on PATH is run, and
        the outer python3 is used for the venv only."""
        sha = self.declare("requires: deps/req.txt", files={"deps/req.txt": "alpha==1\n"})
        ran = self.install(sha)
        self.assertEqual(ran.returncode, 0, self.said(ran))
        self.assertEqual(len(self.pip_runs()), 1, "the install did not happen at all")
        self.assertEqual([c for c in self.calls() if c.startswith("outer-pip")], [])
        outer = [c for c in self.calls() if c.startswith("python3 ")]
        self.assertTrue(all(c.startswith("python3 -m venv ") for c in outer), outer)

    def test_the_venv_bin_directory_is_appended_to_github_path(self):
        """Intent: the suite-requirements declaration, section B. <dir>/bin goes onto the
        file GITHUB_PATH names, after what it already held."""
        sha = self.declare("requires: deps/req.txt", files={"deps/req.txt": "alpha==1\n"})
        ran = self.install(sha)
        self.assertEqual(ran.returncode, 0, self.said(ran))
        dirs = self.venv_dirs()
        self.assertEqual(len(dirs), 1, self.calls())
        lines = self.github_path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines, ["existing", dirs[0] + "/bin"])

    def test_an_empty_requirements_file_is_still_passed_to_pip_and_succeeds(self):
        """Intent: the suite-requirements declaration, section B. A declared file with
        nothing in it is a valid declaration: pip is still run on it."""
        sha = self.declare("requires: deps/req.txt", files={"deps/req.txt": ""})
        ran = self.install(sha)
        self.assertEqual(ran.returncode, 0, self.said(ran))
        self.assertEqual(len(self.pip_runs()), 1, self.calls())
        self.assertEqual(self.seen(), "")

    def test_the_declaration_is_read_from_the_commit_not_the_checkout(self):
        """Intent: the suite-requirements declaration, section B. On a pull request the
        checkout can be another commit: a checkout whose declaration names no file does not
        stop the commit's declaration being honoured."""
        sha = self.declare("requires: deps/req.txt", files={"deps/req.txt": "alpha==1\n"})
        self.put(".github/test-roots", "tests\n")
        ran = self.install(sha)
        self.assertEqual(ran.returncode, 0, self.said(ran))
        self.assertEqual(self.seen(), "alpha==1\n")

    def test_the_requirements_file_is_read_from_the_commit_not_the_checkout(self):
        """Intent: the suite-requirements declaration, section B. The file installed is the
        commit's, not what a different checkout holds at that path."""
        sha = self.declare("requires: deps/req.txt", files={"deps/req.txt": "alpha==1\n"})
        self.put("deps/req.txt", "beta==2\n")
        ran = self.install(sha)
        self.assertEqual(ran.returncode, 0, self.said(ran))
        self.assertEqual(self.seen(), "alpha==1\n")

    def test_the_file_given_to_pip_sits_among_its_commit_neighbours(self):
        """Intent: the suite-requirements declaration, section B. A requirements file may
        include a sibling with -r or -c, which pip resolves beside the including file, so
        that sibling is the commit's, not what a different checkout holds."""
        sha = self.declare("requires: deps/req.txt",
                           files={"deps/req.txt": "-r base.txt\n", "deps/base.txt": "alpha==1\n"})
        self.put("deps/base.txt", "beta==2\n")
        ran = self.install(sha)
        self.assertEqual(ran.returncode, 0, self.said(ran))
        self.assertEqual(len(self.pip_runs()), 1, self.calls())
        sibling = self.stubs / "seen-sibling"
        self.assertTrue(sibling.exists(), "no base.txt beside the file pip was given")
        self.assertEqual(sibling.read_text(encoding="utf-8"), "alpha==1\n")

    def test_the_reader_is_the_one_beside_the_gate_config(self):
        """Intent: the suite-requirements declaration, section B. The reader is sourced from
        lib/test_decl.sh next to GATE_CONFIG, so a profile's own copy is the one used."""
        sha = self.commit({"profile/gate-config": "config-dir=cfg\n",
                           "profile/lib/test_decl.sh": FAKE_READER,
                           "cfg/test-roots": "tests\n",
                           "fake-reqs.txt": "fake\n"})
        ran = self.install(sha, config="profile/gate-config")
        self.assertEqual(ran.returncode, 0, self.said(ran))
        self.assertEqual(self.seen(), "fake\n")

    def test_no_declaration_file_installs_nothing(self):
        """Intent: the suite-requirements declaration, section B. A commit with no test-roots
        file gives no venv and no pip, GITHUB_PATH is left as it was, and the status is 0,
        which a script that is missing could not give."""
        ran = self.install(self.git("rev-parse", "HEAD"))
        self.assert_nothing_installed(ran)

    def test_a_declaration_with_no_requires_line_installs_nothing(self):
        """Intent: the suite-requirements declaration, section B. A declaration that has no
        requires: line, only a commented one, installs nothing and succeeds."""
        sha = self.declare("run: echo x", "# requires: deps/req.txt",
                           files={"deps/req.txt": "alpha==1\n"})
        ran = self.install(sha)
        self.assert_nothing_installed(ran)

    def test_a_refusal_by_the_reader_stops_the_install(self):
        """Intent: the suite-requirements declaration, section B. When the reader refuses,
        the script fails with the reader's REFUSED text, makes no venv and adds nothing to
        GITHUB_PATH."""
        cases = {
            "two lines": ["requires: a.txt", "requires: b.txt"],
            "empty value": ["requires:"],
            "absolute": ["requires: /x"],
            "dotdot": ["requires: ../x"],
        }
        for name, lines in cases.items():
            with self.subTest(case=name):
                sha = self.declare(*lines, files={"a.txt": "a\n", "b.txt": "b\n"})
                ran = self.install(sha)
                self.assertNotEqual(ran.returncode, 0, self.said(ran))
                self.assertIn("REFUSED", self.said(ran))
                self.assertEqual(self.calls(), [])
                self.assert_github_path_untouched()

    def test_a_declared_file_that_is_not_in_the_commit_is_refused_naming_it(self):
        """Intent: the suite-requirements declaration, section B. A file present only in the
        checkout is not in the commit: the script fails, names the path, and installs
        nothing."""
        sha = self.declare("requires: deps/missing.txt")
        self.put("deps/missing.txt", "alpha==1\n")
        ran = self.install(sha)
        self.assertNotEqual(ran.returncode, 0, self.said(ran))
        self.assertIn("deps/missing.txt", self.said(ran))
        self.assertEqual(self.pip_runs(), [])
        self.assert_github_path_untouched()

    def test_a_failed_venv_creation_fails_the_script(self):
        """Intent: the suite-requirements declaration, section B. If python3 -m venv fails,
        the script fails, pip is never run and GITHUB_PATH is left as it was."""
        sha = self.declare("requires: deps/req.txt", files={"deps/req.txt": "alpha==1\n"})
        ran = self.install(sha, STUB_VENV_STATUS="3")
        self.assertNotEqual(ran.returncode, 0, self.said(ran))
        self.assertTrue([c for c in self.calls() if c.startswith("python3 -m venv ")],
                        "the venv was never attempted")
        self.assertEqual(self.pip_runs(), [])
        self.assert_github_path_untouched()

    def test_a_failed_pip_fails_the_script_with_pips_text(self):
        """Intent: the suite-requirements declaration, section B. If pip fails, the script
        fails, pip's own error text is in the output and GITHUB_PATH is left as it was."""
        sha = self.declare("requires: deps/req.txt", files={"deps/req.txt": "alpha==1\n"})
        ran = self.install(sha, STUB_PIP_STATUS="4")
        self.assertNotEqual(ran.returncode, 0, self.said(ran))
        self.assertEqual(len(self.pip_runs()), 1, self.calls())
        self.assertIn("ERROR: stub pip failure", self.said(ran))
        self.assert_github_path_untouched()

    def output_lines(self) -> list[str]:
        return self.github_output.read_text(encoding="utf-8").splitlines()

    def test_an_installed_declaration_is_announced_in_the_step_output(self):
        """Intent: the opt-in ruling, section B. When a file is declared and installed,
        declared=yes is appended to GITHUB_OUTPUT, after what it already held."""
        sha = self.declare("requires: deps/req.txt", files={"deps/req.txt": "alpha==1\n"})
        ran = self.install(sha)
        self.assertEqual(ran.returncode, 0, self.said(ran))
        self.assertEqual(len(self.pip_runs()), 1, self.calls())
        self.assertEqual(self.output_lines(), ["first", "declared=yes"])

    def test_an_empty_declared_file_is_still_announced(self):
        """Intent: the opt-in ruling, section B. A declared file with nothing in it is a
        declaration: the merge test is on, so declared=yes is written."""
        sha = self.declare("requires: deps/req.txt", files={"deps/req.txt": ""})
        ran = self.install(sha)
        self.assertEqual(ran.returncode, 0, self.said(ran))
        self.assertEqual(self.output_lines(), ["first", "declared=yes"])

    def test_no_declaration_file_writes_no_declared_output(self):
        """Intent: the opt-in ruling, section B. With no test-roots file the step succeeds
        and does not write declared=yes. Status 0 shows the script ran."""
        ran = self.install(self.git("rev-parse", "HEAD"))
        self.assertEqual(ran.returncode, 0, self.said(ran))
        self.assertEqual(self.output_lines(), ["first"])

    def test_no_requires_line_writes_no_declared_output(self):
        """Intent: the opt-in ruling, section B. A declaration with no requires: line
        succeeds and does not write declared=yes: the merge test stays off."""
        sha = self.declare("run: echo x", "# requires: deps/req.txt",
                           files={"deps/req.txt": "alpha==1\n"})
        ran = self.install(sha)
        self.assertEqual(ran.returncode, 0, self.said(ran))
        self.assertEqual(self.output_lines(), ["first"])

    def test_a_failure_fails_the_script_and_writes_no_declared_output(self):
        """Intent: the opt-in ruling, section B. Whatever fails, the reader's refusal, a
        file not in the commit, a failed venv or a failed pip, the status is non-zero and
        declared=yes is not written. Each case also shows the failure it is, so a missing
        script, which is also non-zero, does not pass."""
        good = {"deps/req.txt": "alpha==1\n"}
        cases = {
            "reader refuses": (["requires: a.txt", "requires: b.txt"], {}, "REFUSED"),
            "file not in commit": (["requires: deps/missing.txt"], {}, "deps/missing.txt"),
            "venv fails": (["requires: deps/req.txt"], {"STUB_VENV_STATUS": "3"}, None),
            "pip fails": (["requires: deps/req.txt"], {"STUB_PIP_STATUS": "4"},
                          "ERROR: stub pip failure"),
        }
        for name, (lines, env, text) in cases.items():
            with self.subTest(case=name):
                sha = self.declare(*lines, files=good)
                ran = self.install(sha, **env)
                self.assertNotEqual(ran.returncode, 0, self.said(ran))
                if text:
                    self.assertIn(text, self.said(ran))
                else:
                    self.assertTrue([c for c in self.calls() if c.startswith("python3 -m venv ")],
                                    "the venv was never attempted")
                self.assertEqual(self.output_lines(), ["first"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
