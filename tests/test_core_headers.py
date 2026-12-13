################################################################################
# File: test_core_headers.py
# Path: {PROJECT_ROOT}/tests/test_core_headers.py
# Created by: Ryan Severe
# Created: 2026-12-13
# Last Updated: 2026-12-13
# Description: The core header check, against synthetic files in a temporary
#              directory, and against this repository's own tracked files.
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


import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import headers  # noqa: E402

FIELDS = ("File", "Path", "Created by", "Created", "Last Updated", "Description")
RULE = "#" * 80
ART = "# " + "=" * 75


def header_text(skip: str = "", art: str | None = ART, shebang: bool = False,
                body: bool = True) -> str:
    """A complete header in the core's style; `skip` drops one field, `art` None drops the art,
    `body` False leaves off the shell statement after it."""
    lines = ["#!/bin/sh"] if shebang else []
    lines.append(RULE)
    lines += [f"# {name}: value" for name in FIELDS if name != skip]
    lines.append(RULE)
    if art is not None:
        lines += [art, "#", "# any art at all", "#", art]
    if body:
        lines += ["", "", "echo hello", ""]
    return "\n".join(lines)


def force_remove(path: Path) -> None:
    def clear(func, target, _exc):
        os.chmod(target, stat.S_IWRITE)
        func(target)

    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=clear)
    else:
        shutil.rmtree(path, onerror=clear)


class Judge(unittest.TestCase):
    """One synthetic file at a time, judged by headers.problems."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(force_remove, self.tmp)

    def judge(self, rel: str, content: str | bytes) -> list[str]:
        path = self.tmp / "sample"
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_bytes(content.encode("utf-8"))
        return headers.problems(path, rel)

    def test_complete_header_passes(self):
        """Intent: the file-header rule, rules/spec-file-headers.md - a file with the
        six fields and an art block after them has no problems."""
        self.assertEqual(self.judge("tools/run.sh", header_text()), [])

    def test_no_header_names_the_file_once(self):
        """Intent: the core header check spec - a file with no metadata block gives one
        message, which names the file."""
        found = self.judge("tools/run.sh", "echo hello\n")
        self.assertEqual(len(found), 1, found)
        self.assertIn("tools/run.sh", found[0])

    def test_missing_field_names_file_and_field(self):
        """Intent: the core header check spec - a metadata block missing one field is
        refused, and the message names the file and the missing field."""
        for field in FIELDS:
            with self.subTest(field=field):
                found = self.judge("tools/run.sh", header_text(skip=field))
                self.assertTrue(found, f"no problem reported without {field}")
                self.assertTrue(all("tools/run.sh" in m for m in found), found)
                self.assertTrue(any(f"{field}" in m for m in found), found)

    def test_missing_art_block_is_refused(self):
        """Intent: the core header check spec - a metadata block with no art block after
        it is refused, and the message contains the word art."""
        found = self.judge("tools/run.sh", header_text(art=None))
        self.assertTrue(found)
        self.assertTrue(all("tools/run.sh" in m for m in found), found)
        self.assertTrue(any("art" in m.lower() for m in found), found)

    def test_art_delimiter_needs_ten_equals(self):
        """Intent: the core header check spec - the art block is a comment line holding a
        run of at least ten =; nine is not a delimiter, ten is."""
        short = self.judge("tools/run.sh", header_text(art="# " + "=" * 9))
        self.assertTrue(any("art" in m.lower() for m in short), short)
        self.assertEqual(self.judge("tools/run.sh", header_text(art="# " + "=" * 10)), [])

    def test_art_before_the_metadata_block_does_not_count(self):
        """Intent: the core header check spec - the art block is recognised after the
        metadata block's last field, so a delimiter line above the block is not one."""
        text = header_text(art=None)
        before = ART + "\n" + text
        found = self.judge("tools/run.sh", before)
        self.assertTrue(any("art" in m.lower() for m in found), found)

    def test_shebang_on_line_one_is_allowed(self):
        """Intent: the file-header rule, rules/spec-file-headers.md - a shebang comes
        first and the header starts on line 2."""
        self.assertEqual(self.judge("tools/run.sh", header_text(shebang=True)), [])

    def test_markdown_header_in_an_html_comment_passes(self):
        """Intent: the core's markdown files carry the same block inside an HTML comment
        (see githooks/README.md) - such a header has no problems."""
        text = "<!--\n" + header_text(body=False) + "\n-->\n\n# Title\n\nText\n"
        self.assertEqual(self.judge("docs/guide.md", text), [])

    def test_markdown_without_a_header_names_the_file(self):
        """Intent: the core's markdown files carry the same block inside an HTML comment
        (see githooks/README.md) - a heading is not a header comment, so a file with only
        a heading gives one message naming the file."""
        found = self.judge("docs/guide.md", "# Title\n\nText\n")
        self.assertEqual(len(found), 1, found)
        self.assertIn("docs/guide.md", found[0])

    def test_not_judged(self):
        """Intent: the core header check spec - these files are not judged, so the result
        is an empty list: LICENSE and VERSION at the root, JSON and JSONL, an empty file,
        a file that is not valid UTF-8, and a file that opens with frontmatter."""
        cases = {
            "root LICENSE": ("LICENSE", "Some licence text\n"),
            "root VERSION": ("VERSION", "1.2.3\n"),
            "json": ("data/sample.json", '{"a": 1}\n'),
            "jsonl": ("tests/fixtures/sample.jsonl", '{"a": 1}\n'),
            "empty": ("tools/run.sh", ""),
            "not utf-8": ("tools/run.sh", b"\xff\xfe\x00\x80 not text"),
            "frontmatter": ("rules/sample.md", "---\nid: sample\n---\n\n# Sample\n"),
        }
        for name, (rel, content) in cases.items():
            with self.subTest(case=name):
                self.assertEqual(self.judge(rel, content), [])

    def test_license_below_the_root_is_judged(self):
        """Intent: the file-header rule, rules/spec-file-headers.md - the exemption is
        for LICENSE and VERSION at the repository root, not at any depth."""
        found = self.judge("docs/VERSION", "1.2.3\n")
        self.assertTrue(found)
        self.assertIn("docs/VERSION", found[0])


class Tracked(unittest.TestCase):
    """headers.tracked, against a real temporary repository.

    Process: the unit under test is the call to git ls-files, so it cannot be checked
    in-process.
    """

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(force_remove, self.tmp)
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        patcher = mock.patch.dict(os.environ, env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def git(self, *args: str) -> None:
        subprocess.run(("git", *args), cwd=self.tmp, check=True, capture_output=True,
                       timeout=120)

    def test_lists_the_tracked_files(self):
        """Intent: the core header check spec - tracked returns git ls-files for the root."""
        self.git("init", "--quiet")
        (self.tmp / "a.sh").write_text("echo a\n", encoding="utf-8")
        (self.tmp / "untracked.sh").write_text("echo b\n", encoding="utf-8")
        self.git("add", "a.sh")
        self.assertEqual(headers.tracked(self.tmp), ["a.sh"])

    def test_not_a_repository_raises(self):
        """Intent: the core header check spec - if git fails, tracked raises; it does not
        return an empty list."""
        with self.assertRaises(Exception):  # noqa: B017
            headers.tracked(self.tmp)

    def test_no_tracked_files_raises(self):
        """Intent: the core header check spec - if git returns no files, tracked raises;
        the check never passes on an empty list."""
        self.git("init", "--quiet")
        with self.assertRaises(Exception):  # noqa: B017
            headers.tracked(self.tmp)


class Repository(unittest.TestCase):
    def test_every_tracked_file_has_its_header(self):
        """Intent: the core header check spec - this repository's own tracked files pass
        the check, and a failure lists the files."""
        bad = []
        for rel in headers.tracked(ROOT):
            path = ROOT / rel
            if not path.is_file():
                continue
            bad += headers.problems(path, rel)
        self.assertEqual(bad, [], "files failing the header check:\n" + "\n".join(bad))


if __name__ == "__main__":
    unittest.main()
