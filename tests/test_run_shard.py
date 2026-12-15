#!/usr/bin/env python3
################################################################################
# File: test_run_shard.py
# Path: {PROJECT_ROOT}/tests/test_run_shard.py
# Created by: Ryan Severe
# Created: 2026-09-28
# Last Updated: 2026-12-15
# Description: Proves the sharded suite runs every test class exactly once: the
#              shards partition the classes. A class no shard runs would look
#              like coverage and run nowhere. Each profile proves its own
#              test-roots declares every shard.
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

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_shard  # noqa: E402

EXERCISES = ["tests/shard_weights.json"]  # read as data


class Assignment(unittest.TestCase):
    def test_every_class_lands_in_exactly_one_shard(self):
        names = [f"mod{i % 3}.Class{i}" for i in range(23)]
        for total in (1, 2, 5, 8, 30):
            with self.subTest(total=total):
                shards = run_shard.assign(names, total)
                flat = [n for shard in shards for n in shard]
                self.assertEqual(sorted(flat), sorted(names))
                self.assertEqual(len(flat), len(set(flat)))

    def test_a_new_class_is_assigned_without_being_named(self):
        before = run_shard.assign(["a.A", "b.B"], 4)
        after = run_shard.assign(["a.A", "b.B", "c.New"], 4)
        self.assertIn("c.New", [n for shard in after for n in shard])
        self.assertEqual(sum(map(len, after)), sum(map(len, before)) + 1)

    def test_heavy_classes_are_spread_not_stacked(self):
        """2026-09-28: by name, SelfRenderGate, Tests and TestsGateParallel shared a shard."""
        weights = {"h.One": 100, "h.Two": 90, "h.Three": 80, **{f"l.L{i}": 1 for i in range(9)}}
        shards = run_shard.assign(list(weights), 3, weights)
        heavy = [sum(1 for n in shard if n.startswith("h.")) for shard in shards]
        self.assertEqual(heavy, [1, 1, 1])

    def test_unweighted_classes_are_still_assigned(self):
        weights = {"a.A": 50}
        shards = run_shard.assign(["a.A", "b.New", "c.New"], 2, weights)
        self.assertEqual(sorted(n for s in shards for n in s), ["a.A", "b.New", "c.New"])


class DeclaredShards(unittest.TestCase):
    def test_bad_spec_is_refused(self):
        for bad in ([], ["0/4"], ["5/4"], ["x"], ["1/4", "2/4"], ["--tests"]):
            with self.subTest(bad=bad):
                self.assertEqual(run_shard.main(bad), 2)


class SlowestClasses(unittest.TestCase):
    """Every push records which classes cost the time, for test selection to learn from."""

    def test_a_shard_names_its_slowest_class_first_with_its_seconds(self):
        """Intent: a shard of two classes, one sleeping, names the sleeping
        class first with its seconds."""
        import time

        def make(name: str, pause: float) -> type:
            # Built here, not at module level, so discovery never runs them as real tests.
            return type(name, (unittest.TestCase,), {"test_it": lambda self: time.sleep(pause)})

        loader = unittest.defaultTestLoader
        found = {"fix.Slow": list(loader.loadTestsFromTestCase(make("Slow", 0.3))),
                 "fix.Quick": list(loader.loadTestsFromTestCase(make("Quick", 0.0)))}

        ok, times = run_shard.run_classes(found, ["fix.Quick", "fix.Slow"])
        lines = run_shard.slowest(times)

        self.assertTrue(ok)
        self.assertRegex(lines[0], r"^timing: +0\.[3-9]\d s  fix\.Slow$")
        self.assertIn("fix.Quick", lines[1])

    def test_every_class_that_ran_is_reported_slowest_first(self):
        """Intent: the report lists every class a push
        ran, so a skipped class can be told from one that passed. Replaces an earlier
        five-slowest cap, which left a fast class absent whether it ran or not."""
        lines = run_shard.slowest({f"m.C{i}": float(i) for i in range(9)})
        self.assertEqual(len(lines), 9)
        self.assertIn("m.C8", lines[0])
        self.assertIn("m.C0", lines[-1])


class SelectedLine(unittest.TestCase):
    """Intent: the report says how many classes ran
    and why, because 'nothing changed' and 'the range was unknown' mean different things."""

    def test_a_narrowed_push_names_its_count_and_changed_files(self):
        self.assertEqual(run_shard.selected_line(12, 113, {"a", "b", "c"}),
                         "selected: 12 of 113 class(es) - 3 changed file(s)")

    def test_no_push_range_says_so(self):
        self.assertEqual(run_shard.selected_line(113, 113, None),
                         "selected: 113 of 113 class(es) - no push range, so all")

    def test_a_change_to_the_selector_itself_is_named_as_the_reason(self):
        """Intent: '71 changed file(s)' did not say the full run
        was forced by the selector changing, which is a different reason from a wide diff."""
        line = run_shard.selected_line(116, 116, {"tests/run_shard.py", "README.md"},
                                       forced=["tests/run_shard.py"])
        self.assertEqual(line, "selected: 116 of 116 class(es) - selection machinery changed "
                               "(tests/run_shard.py), so all")

    def test_classes_missing_from_the_map_are_named(self):
        """Intent: a class added after the last --map run runs on
        every push. Safe, but it erodes the saving silently, so the report names it."""
        line = run_shard.selected_line(7, 116, {"a", "b"}, unmapped=["m.New"])
        self.assertEqual(line, "selected: 7 of 116 class(es) - 2 changed file(s); 1 not in the "
                               "map, run on every push until tests/run_shard.py --map: m.New")

    def test_a_long_unmapped_list_is_capped(self):
        line = run_shard.selected_line(30, 30, None, unmapped=[f"m.C{i:02d}" for i in range(30)])
        self.assertIn("30 not in the map", line)
        self.assertIn("m.C09", line)
        self.assertNotIn("m.C10", line)
        self.assertTrue(line.endswith("and 20 more"), line)


class RootOption(unittest.TestCase):
    """`--root DIR` follows `--tests DIR`: the repository-relative folder the map, EXERCISES
    patterns and changed paths are relative to."""

    @classmethod
    def setUpClass(cls):
        import os
        import subprocess
        import tempfile

        cls._tmp = tempfile.TemporaryDirectory()
        cls.repo = Path(cls._tmp.name) / "repo"
        cls.outside = Path(cls._tmp.name) / "elsewhere"
        cls.outside.mkdir()
        cls.tests = cls.repo / "scripts" / "tests"
        cls.tests.mkdir(parents=True)
        (cls.tests / "test_a.py").write_text(
            "import unittest\n\n\nclass Alpha(unittest.TestCase):\n"
            "    def test_it(self):\n        pass\n", encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        for args in (("init", "--quiet", "-b", "main"), ("add", "-A"),
                     ("-c", "user.name=t", "-c", "user.email=t@example.invalid",
                      "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "base")):
            subprocess.run(("git", *args), cwd=cls.repo, env=env, check=True,
                           capture_output=True, timeout=60)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def run_it(self, *args: str):
        import subprocess

        shard = Path(run_shard.__file__).resolve()
        return subprocess.run((sys.executable, "-B", str(shard), "--tests", str(self.tests), *args),
                              cwd=self.repo, capture_output=True, text=True, timeout=120)

    def test_root_is_parsed_after_tests_and_the_suite_runs(self):
        """Intent: Decided - "`run_shard.py` takes `--root DIR` right after `--tests DIR`"."""
        done = self.run_it("--root", ".", "1/1")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("shard 1/1: 1 class(es)", done.stdout)

    def test_root_with_no_value_is_a_usage_error(self):
        """Intent: Edge cases - "`--root` with no value is a usage error, exit 2"; the usage
        line names the option."""
        done = self.run_it("--root")
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertIn("--root", done.stderr)

    def test_a_root_that_does_not_exist_is_a_usage_error_not_a_fallback(self):
        """Intent: Edge cases - "a `--root` that does not exist ... is a usage error, exit 2,
        never a silent fallback to the default"."""
        done = self.run_it("--root", "no/such/folder", "1/1")
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertIn("--root", done.stderr)
        self.assertNotIn("selected:", done.stdout)

    def test_a_root_outside_the_repository_is_a_usage_error(self):
        """Intent: Edge cases - "a `--root` that ... is outside the repository is a usage
        error, exit 2"."""
        for outside in ("..", str(self.outside)):
            with self.subTest(root=outside):
                done = self.run_it("--root", outside, "1/1")
                self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
                self.assertIn("--root", done.stderr)
                self.assertNotIn("selected:", done.stdout)


class AddedClassNotice(unittest.TestCase):
    """A push that adds a test class the map has never seen is named, apart from the classes
    that were already unmapped before it. The repository has one mapped class, one older
    unmapped class, and a base commit the pushes below are measured from."""

    def setUp(self):
        import os
        import tempfile

        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = Path(self._tmp.name) / "repo"
        self.tests = self.repo / "tests"
        self.tests.mkdir(parents=True)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.add_class("test_mapped.py", "Mapped")
        self.add_class("test_older.py", "Older")
        (self.tests / "depmap.json").write_text('{"test_mapped.Mapped": []}\n', encoding="utf-8")
        self.base = self.commit("base")

    def git(self, *args: str) -> str:
        import subprocess

        return subprocess.run(("git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                               "-c", "commit.gpgsign=false", *args), cwd=self.repo, env=self.env,
                              check=True, capture_output=True, text=True, timeout=60).stdout.strip()

    def commit(self, message: str) -> str:
        if not (self.repo / ".git").exists():
            self.git("init", "--quiet", "-b", "main")
        self.git("add", "-A")
        self.git("commit", "--quiet", "-m", message)
        return self.git("rev-parse", "HEAD")

    def add_class(self, module: str, name: str) -> None:
        (self.tests / module).write_text(
            f"import unittest\n\n\nclass {name}(unittest.TestCase):\n"
            "    def test_it(self):\n        pass\n", encoding="utf-8")

    def push_output(self) -> list[str]:
        """The suite's output lines for a push of HEAD from the base commit."""
        import subprocess

        env = {**self.env, "PUSH_LOCAL_SHA": self.git("rev-parse", "HEAD"),
               "PUSH_REMOTE_SHA": self.base}
        shard = Path(run_shard.__file__).resolve()
        done = subprocess.run((sys.executable, "-B", str(shard), "--tests", str(self.tests), "1/1"),
                              cwd=self.repo, env=env, capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done.stdout.splitlines()

    def test_a_push_that_adds_an_unmapped_class_names_it_and_the_refresh_command(self):
        """Intent: ai-toolbox#268 Done when 1 - a push that adds a test class absent from the
        map names that class and the command to refresh the map. A line naming Fresh and not the
        older unmapped class, other than a 'timing:' line, is the notice for this push; the
        existing 'selected:' line lists both, so it does not count."""
        self.add_class("test_fresh.py", "Fresh")
        self.commit("adds a class")
        notice = [ln for ln in self.push_output()
                  if "test_fresh.Fresh" in ln and "test_older.Older" not in ln
                  and not ln.startswith("timing:")]
        self.assertTrue(notice, "no line names the added class apart from the older one")
        import shlex

        # The refresh command is the run's own: the runner, the --tests folder it was given,
        # then --map, so it rebuilds this suite's map when run as printed.
        tail = f"run_shard.py --tests {shlex.quote(self.tests.as_posix())} --map"
        self.assertTrue(any("refresh it with" in ln and ln.rstrip().endswith(tail)
                            for ln in notice), notice)

    def test_a_test_file_outside_utf8_and_the_windows_code_page_does_not_fail_the_shard(self):
        """Intent: the notice is report-only, so reading a test file's text at a commit must
        never fail the shard. Byte 0x9d is invalid UTF-8 and undefined in cp1252, so the git
        output cannot be decoded by either locale default. A latin-1 coding cookie keeps the
        file importable. The file is in the remote commit, whose classes the notice reads.
        The shard exits 0 and still names the added class."""
        (self.tests / "test_latin.py").write_bytes(
            b"# -*- coding: latin-1 -*-\n# \x9d\nimport unittest\n\n\n"
            b"class Latin(unittest.TestCase):\n    def test_it(self):\n        pass\n")
        self.base = self.commit("a file outside utf-8 and cp1252, on the remote")
        self.add_class("test_fresh.py", "Fresh")
        self.commit("adds a class beside a file outside utf-8")
        notice = [ln for ln in self.push_output()
                  if "test_fresh.Fresh" in ln and "test_older.Older" not in ln
                  and not ln.startswith("timing:")]
        self.assertTrue(notice, "no line names the added class")

    def test_a_push_that_adds_no_class_prints_no_new_class_notice(self):
        """Intent: ai-toolbox#268 Done when 2 - a push that adds no class, with older unmapped
        classes present, prints no new-class notice. Only the existing 'selected:' line may
        mention the older class or the refresh command. This passes before the change, since
        it guards against a notice printed on every push."""
        (self.tests / "notes.txt").write_text("not a test\n", encoding="utf-8")
        self.commit("adds no class")
        lines = [ln for ln in self.push_output() if not ln.startswith(("selected:", "timing:"))]
        self.assertFalse([ln for ln in lines if "--map" in ln or "test_older" in ln], lines)


class MapCommand(unittest.TestCase):
    """The hint to rebuild the map is the command for the run that printed it, so it works
    where the runner is rendered elsewhere and pointed at a suite with --tests and --root.
    Assumed signatures: run_shard.map_command(runner, top, tests, root) -> str, and a
    keyword map_command (a string, default "tests/run_shard.py --map") on selected_line and
    added_notice. The paths are never touched on disk."""

    TOP = Path("/repo")
    RUNNER = TOP / "hooks" / "lib" / "run_shard.py"
    CMD = "hooks/lib/run_shard.py --tests suite/tests --root suite --map"

    def test_the_command_names_the_runner_and_the_values_the_run_used(self):
        """Intent: Done when 1 and Edge cases - the command is the runner's path relative to
        the repository root, the --tests and --root values, then --map; with neither flag it
        is the core's own; --tests without --root prints --tests only; a folder name with a
        space is quoted; a runner outside the root keeps its path as given, never empty."""
        top, tests = self.TOP, Path("suite") / "tests"
        cases = [
            ("both", self.RUNNER, top, tests, Path("suite"), self.CMD),
            ("neither", top / "tests" / "run_shard.py", top, None, None,
             "tests/run_shard.py --map"),
            ("tests only", self.RUNNER, top, tests, None,
             "hooks/lib/run_shard.py --tests suite/tests --map"),
            ("space", self.RUNNER, top, Path("my suite") / "tests", Path("my suite"),
             "hooks/lib/run_shard.py --tests 'my suite/tests' --root 'my suite' --map"),
            ("runner outside the root", Path("/elsewhere/run_shard.py"), top, None, None,
             Path("/elsewhere/run_shard.py").as_posix() + " --map"),
            ("no repository root", Path("hooks/run_shard.py"), None, None, None,
             "hooks/run_shard.py --map"),
        ]
        for label, runner, root_dir, tests_dir, root, expected in cases:
            with self.subTest(case=label):
                self.assertEqual(run_shard.map_command(runner, root_dir, tests_dir, root), expected)

    def test_the_selected_line_hint_names_the_command_it_is_given(self):
        """Intent: Done when 1 - the selected line's hint names the run's own command, not
        the core's literal path."""
        line = run_shard.selected_line(7, 116, {"a", "b"}, unmapped=["m.New"],
                                       map_command=self.CMD)
        self.assertEqual(line, "selected: 7 of 116 class(es) - 2 changed file(s); 1 not in the "
                               f"map, run on every push until {self.CMD}: m.New")

    def test_both_new_class_lines_name_that_same_command(self):
        """Intent: Done when 2 - the 'cannot compare' line and the 'refresh it with' line
        name the same command as the selected line."""
        from unittest import mock

        cannot = run_shard.added_notice(["m.New"], "abc", "", None, Path("suite/tests"),
                                        map_command=self.CMD)
        with mock.patch.object(run_shard, "classes_at", return_value={"m.Old"}):
            refresh = run_shard.added_notice(["m.New"], "abc", "def", self.TOP,
                                             Path("suite/tests"), map_command=self.CMD)
        for label, notice in (("cannot compare", cannot), ("refresh", refresh)):
            with self.subTest(line=label):
                self.assertIsNotNone(notice)
                self.assertTrue(notice.endswith(self.CMD), notice)
                self.assertNotIn(" tests/run_shard.py --map", notice)


class ProfileModuleShadowing(unittest.TestCase):
    """ai-toolbox#92: a profile test module named like a core one must still be the one run."""

    def test_a_profile_module_named_like_a_core_module_is_not_replaced(self):
        """Intent: a profile whose earlier module puts the core's tests folder first on
        sys.path (to reach a core helper) still has its own test_gates run, not the core's."""
        import subprocess
        import tempfile

        core_tests = Path(run_shard.__file__).resolve().parent
        self.assertTrue((core_tests / "test_gates.py").is_file())
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "tests"
            folder.mkdir()
            (folder / "test_a_helper.py").write_text(
                "import sys\n"
                f"sys.path.insert(0, {str(core_tests)!r})\n", encoding="utf-8")
            (folder / "test_gates.py").write_text(
                "import unittest\n\n\n"
                "class ProfileOwn(unittest.TestCase):\n"
                "    def test_it(self):\n"
                "        pass\n", encoding="utf-8")
            done = subprocess.run([sys.executable, "-B", str(core_tests / "run_shard.py"),
                                   "--tests", str(folder), "1/1"],
                                  capture_output=True, text=True, cwd=tmp)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("test_gates.ProfileOwn", done.stdout)


if __name__ == "__main__":
    unittest.main()
