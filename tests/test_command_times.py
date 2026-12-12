#!/usr/bin/env python3
################################################################################
# File: test_command_times.py
# Path: {PROJECT_ROOT}/tests/test_command_times.py
# Created by: Ryan Severe
# Created: 2026-12-12
# Last Updated: 2026-12-12
# Description: Proves githooks/lib/command_times.py puts the declared test
#              commands in start order, slowest first, from the newest local
#              push report tag. Synthetic report JSON in a temporary git
#              repository; nothing here reads a real report.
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
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HELPER = ROOT / "githooks" / "lib" / "command_times.py"

EXERCISES = ["githooks/lib/command_times.py"]


def detail(*entries: str) -> str:
    """A tests gate detail as the hook stores it: the gate's lines joined by spaces.
    Each entry is a command and its result text, e.g. ('a', 'pass (3 s)')."""
    return "ran command(s) " + " ".join(f"run: {cmd}   {result}" for cmd, result in
                                        (e.split("|", 1) for e in entries))


class Helper(unittest.TestCase):
    def setUp(self):
        self.repo = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.repo, ignore_errors=True)
        self.git("init", "-q", ".")
        self.git("config", "user.email", "t@t")
        self.git("config", "user.name", "t")
        self.tag_count = 0

    def git(self, *args: str, stdin: str | None = None) -> str:
        # Bytes in and out: text mode would turn the newline mktree reads into CR LF.
        done = subprocess.run(("git",) + args, cwd=self.repo, capture_output=True,
                              input=None if stdin is None else stdin.encode("utf-8"), check=False)
        return done.stdout.decode("utf-8").strip()

    def tag(self, name: str, report_text: str) -> None:
        """Stores report_text as the report.json of a tag, the way the hook does."""
        self.tag_count += 1
        (self.repo / "r.json").write_text(report_text, encoding="utf-8", newline="\n")
        blob = self.git("hash-object", "-w", "r.json")
        tree = self.git("mktree", stdin=f"100644 blob {blob}\treport.json\n")
        obj = self.git("commit-tree", tree, "-m", "report")
        self.git("update-ref", f"refs/tags/{name}", obj)

    def report(self, test_detail: str | None, name: str = "gate-report/20261201-100000/" + "a" * 40) -> None:
        gates = {} if test_detail is None else {
            "tests": {"status": "pass", "seconds": 1, "detail": test_detail}}
        self.tag(name, json.dumps({"gates": gates}, indent=2))

    def order(self, commands: list[str]) -> tuple[int, list[int], str]:
        done = subprocess.run([sys.executable, str(HELPER)], cwd=self.repo, capture_output=True,
                              text=True, input="\n".join(commands) + "\n", check=False)
        return done.returncode, [int(n) for n in done.stdout.split()], done.stderr

    def assert_order(self, commands: list[str], expected: list[int]) -> None:
        code, got, err = self.order(commands)
        self.assertEqual(code, 0, err)
        self.assertEqual(got, expected)

    def assert_no_order(self, commands: list[str]) -> None:
        code, got, _ = self.order(commands)
        self.assertNotEqual(code, 0)
        self.assertEqual(got, [], "a failed read prints no order")

    # --- ordering ---

    def test_slowest_first_and_indices_are_declared_positions_from_1(self):
        self.report(detail("a|pass (2 s)", "b|pass (9 s)", "c|pass (5 s)"))
        self.assert_order(["a", "b", "c"], [2, 3, 1])

    def test_a_failed_command_still_gives_its_time(self):
        self.report(detail("a|pass (2 s)", "b|FAILED (exit 1, 30 s). Last 40 lines:     boom"))
        self.assert_order(["a", "b"], [2, 1])

    def test_untimed_commands_follow_timed_ones_in_declared_order(self):
        self.report(detail("a|pass (2 s)", "c|pass (7 s)"))
        self.assert_order(["new1", "a", "new2", "c", "new3"], [4, 2, 1, 3, 5])

    def test_equal_times_keep_declared_order(self):
        self.report(detail("a|pass (4 s)", "b|pass (4 s)", "c|pass (4 s)", "d|pass (6 s)"))
        self.assert_order(["a", "b", "c", "d"], [4, 1, 2, 3])

    def test_zero_seconds_is_a_real_time_and_sorts_last_among_the_timed(self):
        self.report(detail("a|pass (0 s)", "b|pass (3 s)"))
        self.assert_order(["new", "a", "b"], [3, 2, 1])

    def test_a_duplicate_command_line_takes_its_texts_time_and_keeps_declared_order(self):
        self.report(detail("a|pass (1 s)", "b|pass (8 s)"))
        self.assert_order(["a", "b", "a", "b"], [2, 4, 1, 3])

    def test_a_command_that_is_the_start_of_another_is_not_confused_with_it(self):
        self.report(detail("make|pass (1 s)", "make check|pass (9 s)"))
        self.assert_order(["make", "make check"], [2, 1])

    def test_every_declared_index_is_printed_once(self):
        self.report(detail("a|pass (3 s)"))
        code, got, _ = self.order(["x", "a", "y", "a"])
        self.assertEqual(code, 0)
        self.assertEqual(sorted(got), [1, 2, 3, 4])

    # --- which report ---

    def test_a_lane_report_is_ignored(self):
        self.report(detail("a|pass (1 s)", "b|pass (9 s)"))
        self.report(detail("a|pass (9 s)", "b|pass (1 s)"),
                    name="gate-report/20261205-100000/" + "b" * 40 + "-pre-merge")
        self.assert_order(["a", "b"], [2, 1])

    def test_only_a_lane_report_means_no_times(self):
        self.report(detail("a|pass (1 s)"),
                    name="gate-report/20261205-100000/" + "b" * 40 + "-pre-merge")
        self.assert_no_order(["a", "b"])

    def test_the_newest_report_by_date_wins_whatever_its_commit(self):
        self.report(detail("a|pass (1 s)", "b|pass (9 s)"),
                    name="gate-report/20261201-100000/" + "f" * 40)
        self.report(detail("a|pass (9 s)", "b|pass (1 s)"),
                    name="gate-report/20261203-090000/" + "0" * 40)
        self.assert_order(["a", "b"], [1, 2])

    # --- nothing to order by: non-zero, no output ---

    def test_no_report_tag(self):
        self.assert_no_order(["a", "b"])

    def test_unparsable_json(self):
        self.tag("gate-report/20261201-100000/" + "a" * 40, '{"gates": {')
        self.assert_no_order(["a", "b"])

    def test_json_of_the_wrong_shape(self):
        self.tag("gate-report/20261201-100000/" + "a" * 40, '["gates"]')
        self.assert_no_order(["a", "b"])

    def test_a_report_with_no_tests_gate(self):
        self.report(None)
        self.assert_no_order(["a", "b"])

    def test_a_detail_of_the_wrong_type(self):
        self.tag("gate-report/20261201-100000/" + "a" * 40,
                 json.dumps({"gates": {"tests": {"status": "pass", "detail": 5}}}))
        self.assert_no_order(["a", "b"])

    def test_a_run_line_with_no_readable_time_gives_no_time_never_zero(self):
        self.report("run: a   pass (? s) run: b   pass (4 s)")
        # b is timed; a has no time, so it follows b rather than sorting as 0 would
        # against a timed 0 s command.
        self.assert_order(["a", "b"], [2, 1])

    def test_no_command_with_a_readable_time(self):
        self.report("run: a   pass (? s) run: b   FAILED (exit 1, ? s)")
        self.assert_no_order(["a", "b"])

    def test_no_command_matches_the_report(self):
        self.report(detail("other|pass (4 s)"))
        self.assert_no_order(["a", "b"])

    def test_nothing_on_stdin(self):
        self.report(detail("a|pass (4 s)"))
        code, got, _ = self.order([])
        self.assertNotEqual(code, 0)
        self.assertEqual(got, [])

    def test_the_helper_writes_nothing_to_the_repository(self):
        self.report(detail("a|pass (4 s)"))
        before = self.git("for-each-ref")
        self.order(["a", "b"])
        self.assertEqual(self.git("for-each-ref"), before)


if __name__ == "__main__":
    unittest.main()
