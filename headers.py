################################################################################
# File: headers.py
# Path: {PROJECT_ROOT}/headers.py
# Created by: Ryan Severe
# Created: 2026-12-13
# Last Updated: 2026-12-13
# Description: The core header check. problems(path, rel) judges one tracked
#              file for its metadata block and the art block after it, and
#              tracked(root) lists the files git tracks. Imported by
#              tests/test_core_headers.py, which runs it over this repository.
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

import re
import subprocess
from pathlib import Path

FIELDS = ("File", "Path", "Created by", "Created", "Last Updated", "Description")

# Judged by no one: files that cannot carry a header comment, or whose header
# goes elsewhere or breaks what they are for.
ROOT_FILES = ("LICENSE", "VERSION")
SUFFIXES = (".json", ".jsonl")
PREFIXES = ("skills/edge-cases/", "skills/product-docs/templates/", "examples/profile/")

RULE = re.compile(r"^#{10,}\s*$")
ART = re.compile(r"^#\s*={10,}")
FIELD = re.compile(r"^#\s*([A-Za-z ]+?):")


def read_judged(path: Path, rel: str) -> list[str] | None:
    """The file's lines, or None where the file is not judged."""
    if rel in ROOT_FILES or rel.endswith(SUFFIXES) or rel.startswith(PREFIXES):
        return None
    raw = path.read_bytes()
    if not raw:
        return None
    try:
        lines = raw.decode("utf-8").splitlines()
    except UnicodeDecodeError:
        return None
    if lines and lines[0].strip() == "---":
        return None
    return lines


def metadata_block(lines: list[str]) -> tuple[list[str], int] | None:
    """The comment lines between the metadata block's two rules, and the index of
    the closing rule; None where the leading comment holds no such block."""
    start = None
    for i, line in enumerate(lines):
        if RULE.match(line):
            start = i
            break
        if line.strip() and not line.startswith(("#", "<!--")):
            return None
    if start is None:
        return None
    for end in range(start + 1, len(lines)):
        if RULE.match(lines[end]):
            return lines[start + 1:end], end
    return None


def metadata_problems(block: list[str], rel: str) -> list[str]:
    present = {m.group(1) for m in (FIELD.match(line) for line in block) if m}
    return [f"{rel}: header lacks the field {name}" for name in FIELDS if name not in present]


def art_problems(lines: list[str], end: int, rel: str) -> list[str]:
    if end + 1 < len(lines) and ART.match(lines[end + 1]):
        return []
    return [f"{rel}: header has no art block after the metadata block"]


def problems(path: Path, rel: str) -> list[str]:
    lines = read_judged(path, rel)
    if lines is None:
        return []
    found = metadata_block(lines)
    if found is None:
        return [f"{rel}: no metadata block"]
    block, end = found
    return metadata_problems(block, rel) + art_problems(lines, end, rel)


def tracked(root: Path) -> list[str]:
    """git ls-files for root; raises where git fails or lists nothing."""
    done = subprocess.run(("git", "ls-files", "-z"), cwd=root, check=True,
                          capture_output=True, timeout=120)
    files = [name for name in done.stdout.decode("utf-8").split("\0") if name]
    if not files:
        raise RuntimeError(f"git lists no tracked files in {root}")
    return files
