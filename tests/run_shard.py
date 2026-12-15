#!/usr/bin/env python3
################################################################################
# File: run_shard.py
# Path: {PROJECT_ROOT}/tests/run_shard.py
# Created by: Ryan Severe
# Created: 2026-09-28
# Last Updated: 2026-12-15
# Description: Runs one shard of the test suite: every test class under tests/,
#              assigned longest-first to the lightest shard by the times in
#              shard_weights.json, and this process runs shard K. Each class
#              lands in exactly one shard by construction, so a new class can
#              never go unrun the way a list of names would let it; stale
#              weights cost speed, never coverage. --measure rewrites the
#              weights. The tests gate runs the shards in parallel. On a push
#              it also prints one 'new-classes:' line naming the classes the
#              push added outside the selection map; report-only.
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

import importlib.abc
import importlib.util
import json
import os
import re
import shlex
import statistics
import sys
import time
import unittest
from pathlib import Path, PurePath

TESTS = Path(__file__).resolve().parent
WEIGHTS = TESTS / "shard_weights.json"
SPEC = re.compile(r"(\d+)/(\d+)")
USAGE = ("usage: run_shard.py [--tests DIR [--root DIR]] K/N, with 1 <= K <= N  |  --measure  |  "
         "--map\n  --root DIR: the repository folder the map, EXERCISES patterns and changed "
         "paths are relative to; default is the tests folder's parent")


def classes(suite: unittest.TestSuite) -> dict[str, list[unittest.TestCase]]:
    """Every test, grouped by module.Class. Loader errors count as a class of their
    own, so an import failure fails a shard instead of vanishing from all of them."""
    out: dict[str, list[unittest.TestCase]] = {}
    stack = [suite]
    while stack:
        item = stack.pop()
        if isinstance(item, unittest.TestSuite):
            stack.extend(item)
        else:
            out.setdefault(item.id().rsplit(".", 1)[0], []).append(item)
    return out


def assign(names: list[str], total: int, weights: dict[str, float] | None = None) -> list[list[str]]:
    """Longest first, each into the lightest shard. Round-robin by name put the three
    heaviest classes together on 2026-09-28: one shard took 217 s, another 60 s."""
    weights = weights or {}
    known = [weights[n] for n in names if n in weights]
    default = statistics.median(known) if known else 1.0
    cost = {n: weights.get(n, default) for n in names}
    shards: list[list[str]] = [[] for _ in range(total)]
    load = [0.0] * total
    for name in sorted(names, key=lambda n: (-cost[n], n)):
        lightest = min(range(total), key=lambda i: (load[i], i))
        shards[lightest].append(name)
        load[lightest] += cost[name]
    return shards


def load_weights() -> dict[str, float]:
    try:
        return {k: float(v) for k, v in json.loads(WEIGHTS.read_text(encoding="utf-8")).items()}
    except (OSError, ValueError, AttributeError):
        return {}  # no weights only unbalances the shards; every class still runs


def measure(found: dict[str, list[unittest.TestCase]]) -> int:
    """Time every class alone and write the weights. Derived, never hand-typed."""
    times: dict[str, float] = {}
    failed = False
    for name in sorted(found):
        start = time.perf_counter()
        result = unittest.TextTestRunner(verbosity=0, stream=open(os.devnull, "w")).run(unittest.TestSuite(found[name]))
        times[name] = round(time.perf_counter() - start, 2)
        failed = failed or not result.wasSuccessful()
        print(f"{times[name]:8.2f}s  {name}")
    WEIGHTS.write_text(json.dumps(times, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {WEIGHTS.name}: {len(times)} classes, {sum(times.values()):.1f}s total")
    return 1 if failed else 0


def use(folder: Path, root: Path | None = None) -> None:
    """Point the runner and the selector at one test folder: its weights, its map, and
    paths relative to root, which is the folder's parent unless the caller names one. A
    profile runs its own tests/ with the core's runner."""
    global TESTS, WEIGHTS
    TESTS = folder.resolve()
    WEIGHTS = TESTS / "shard_weights.json"
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import select_tests
    select_tests.TESTS = TESTS
    select_tests.ROOT = root.resolve() if root is not None else TESTS.parent
    select_tests.DEPMAP = TESTS / "depmap.json"


def check_root(value: str, folder: Path | None) -> Path | str:
    """The --root folder, or the reason it cannot be used. It must exist and sit in the same
    repository as the tests folder; a bad value is refused, never replaced by the default."""
    root = Path(value).resolve()
    if not root.is_dir():
        return f"--root {value}: not an existing folder"
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import select_tests
    top = select_tests.toplevel(root)
    home = select_tests.toplevel(folder if folder is not None else TESTS)
    if top is None or top != home:
        return f"--root {value}: not inside the repository the tests belong to"
    return root


class _Pinned(importlib.abc.MetaPathFinder):
    """Resolve a top-level module found in the folder under test to that folder's file,
    whatever order sys.path is in. A profile test module that puts the core's tests folder
    first on sys.path would otherwise be replaced by a core module of the same name."""

    def __init__(self, folder: Path):
        self.folder = folder

    def find_spec(self, name, path=None, target=None):
        file = self.folder / f"{name}.py"
        if path is None and "." not in name and file.is_file():
            return importlib.util.spec_from_file_location(name, file)
        return None


def pin(folder: Path) -> None:
    sys.meta_path[:] = [f for f in sys.meta_path if not isinstance(f, _Pinned)]
    sys.meta_path.insert(0, _Pinned(folder))


def main(argv: list[str]) -> int:
    folder = None
    if argv[:1] == ["--tests"] and len(argv) >= 2:
        folder = Path(argv[1])
        argv = argv[2:]
    root: Path | None = None
    raw_root: Path | None = None
    if argv[:1] == ["--root"]:
        if len(argv) < 2:
            print(f"--root needs a folder.\n{USAGE}", file=sys.stderr)
            return 2
        checked = check_root(argv[1], folder)
        if isinstance(checked, str):
            print(f"{checked}\n{USAGE}", file=sys.stderr)
            return 2
        root = checked
        raw_root = Path(argv[1])
        argv = argv[2:]
    if folder is not None or root is not None:
        use(folder if folder is not None else TESTS, root)
        pin(TESTS)
    if argv == ["--measure"]:
        sys.path.insert(0, str(TESTS))
        return measure(classes(unittest.defaultTestLoader.discover(str(TESTS))))
    if argv == ["--map"]:
        sys.path.insert(0, str(TESTS))
        import select_tests
        return select_tests.build_map(classes(unittest.defaultTestLoader.discover(str(TESTS))))
    match = SPEC.fullmatch(argv[0]) if len(argv) == 1 else None
    if not match or not 1 <= int(match[1]) <= int(match[2]):
        print(USAGE, file=sys.stderr)
        return 2
    index, total = int(match[1]), int(match[2])

    sys.path.insert(0, str(TESTS))
    import select_tests
    found = classes(unittest.defaultTestLoader.discover(str(TESTS)))
    # The tests gate exports the push range; anywhere else it is unset and everything runs.
    changed = select_tests.changed_files(os.environ.get("PUSH_LOCAL_SHA", ""),
                                         os.environ.get("PUSH_REMOTE_SHA", ""),
                                         cwd=select_tests.ROOT)
    depmap = select_tests.load_depmap()
    chosen = select_tests.select(list(found), changed, depmap, select_tests.declared(found))
    if index == 1:  # every shard computes the same selection; report it once
        forced = sorted(changed & select_tests.always_all()) if changed else []
        unmapped = [name for name in found if name not in depmap]
        top = select_tests.toplevel(select_tests.ROOT)
        where = PurePath(os.path.relpath(select_tests.ROOT, top)).as_posix() if top else "the root"
        command = map_command(Path(__file__).resolve(), top, folder, raw_root)
        print(selected_line(len(chosen), len(found), changed, forced, unmapped, where, command))
        notice = added_notice(unmapped, os.environ.get("PUSH_LOCAL_SHA", ""),
                              os.environ.get("PUSH_REMOTE_SHA", ""), top, TESTS, command)
        if notice:
            print(notice)
    mine = assign(sorted(chosen), total, load_weights())[index - 1]
    print(f"shard {index}/{total}: {len(mine)} class(es)")

    ok, times = run_classes(found, mine)
    for line in slowest(times):
        print(line)
    return 0 if ok else 1


def run_classes(found: dict[str, list[unittest.TestCase]], names: list[str]) -> tuple[bool, dict[str, float]]:
    """Each class as its own run, so its setUpClass is counted in its own time."""
    ok = True
    times: dict[str, float] = {}
    for name in names:
        start = time.perf_counter()
        result = unittest.TextTestRunner(verbosity=1).run(unittest.TestSuite(found[name]))
        times[name] = time.perf_counter() - start
        ok = ok and result.wasSuccessful()
    return ok, times


def slowest(times: dict[str, float]) -> list[str]:
    """A 'timing:' line for every class run, slowest first. The tests gate carries these into
    the gate report, so the report says what a push ran."""
    ranked = sorted(times.items(), key=lambda kv: -kv[1])
    return [f"timing: {seconds:7.2f} s  {name}" for name, seconds in ranked]


def classes_at(sha: str, top: Path, folder: Path) -> set[str] | None:
    """The module.Class names the test files under folder define at a commit, read from the
    commit's own text without importing it, or None when git cannot say. Every class found by
    name counts, test case or not: a name seen at the commit is never reported as added."""
    import ast
    import fnmatch
    import subprocess

    def git(*args: str) -> subprocess.CompletedProcess[str]:
        # Decoded as UTF-8 with replacement, never the locale's code page: on Windows a byte
        # that page does not define leaves stdout None and fails the shard on a notice.
        return subprocess.run(("git", *args), cwd=top, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=60)

    try:
        rel = folder.resolve().relative_to(top.resolve()).as_posix()
        listed = git("ls-tree", "-r", "--name-only", sha, "--", rel)
        if listed.returncode != 0:
            return None
        found: set[str] = set()
        for path in listed.stdout.splitlines():
            if not fnmatch.fnmatchcase(path.rsplit("/", 1)[-1], "test*.py"):
                continue
            text = git("show", f"{sha}:{path}")
            if text.returncode != 0:
                return None
            module = path[len(rel):].lstrip("/")[:-3].replace("/", ".")
            found.update(f"{module}.{node.name}" for node in ast.walk(ast.parse(text.stdout))
                         if isinstance(node, ast.ClassDef))
        return found
    except (OSError, ValueError, SyntaxError, TypeError, subprocess.SubprocessError):
        return None


DEFAULT_MAP_COMMAND = "tests/run_shard.py --map"


def map_command(runner: Path, top: Path | None, tests: Path | None = None,
                root: Path | None = None) -> str:
    """The command that rebuilds the map for this run: the runner's path relative to the
    repository root (as given when it lies outside it), then --tests and --root when the run
    was given them, then --map. Folders are shell-quoted. The paths are never touched on disk."""
    try:
        shown = runner.relative_to(top).as_posix() if top is not None else runner.as_posix()
    except ValueError:
        shown = runner.as_posix()
    parts = [shown]
    if tests is not None:
        parts += ["--tests", shlex.quote(PurePath(tests).as_posix())]
    if root is not None:
        parts += ["--root", shlex.quote(PurePath(root).as_posix())]
    parts.append("--map")
    return " ".join(parts)


def added_notice(unmapped: list[str], local: str, remote: str, top: Path | None,
                 folder: Path, map_command: str = DEFAULT_MAP_COMMAND) -> str | None:
    """The 'new-classes:' line for the classes this push added outside the map, as against
    those already unmapped before it. None when there is nothing to say: no push, no unmapped
    class, or no added one. A range that cannot be compared says so rather than naming none."""
    if not unmapped or not local:
        return None
    before = classes_at(remote, top, folder) if top and remote.strip("0") else None
    if before is None:
        return ("new-classes: the classes this push added outside the map could not be "
                f"determined, no usable remote commit to compare with; run {map_command}")
    added = sorted(name for name in unmapped if name not in before)
    if not added:
        return None
    shown = ", ".join(added[:10]) + (f" and {len(added) - 10} more" if len(added) > 10 else "")
    return (f"new-classes: this push added {len(added)} class(es) outside the map: {shown}; "
            f"refresh it with {map_command}")


def selected_line(chosen: int, total: int, changed: set[str] | None,
                  forced: list[str] | None = None, unmapped: list[str] | None = None,
                  root: str = ".", map_command: str = DEFAULT_MAP_COMMAND) -> str:
    """The selector's decision, for the gate report: how many ran, on what basis, and which
    classes ran only because the map has never seen them - a stale map shows here. A change
    outside the root, named by its repository-relative folder, runs everything."""
    outside = [path for path in changed or () if path == ".." or path.startswith("../")]
    if changed is None:
        why = "no push range, so all"
    elif outside:
        why = f"{len(outside)} change(s) outside {root}, so all"
    elif forced:
        why = f"selection machinery changed ({', '.join(sorted(forced))}), so all"
    else:
        why = f"{len(changed)} changed file(s)"
    line = f"selected: {chosen} of {total} class(es) - {why}"
    if unmapped:
        names = sorted(unmapped)
        shown = ", ".join(names[:10]) + (f" and {len(names) - 10} more" if len(names) > 10 else "")
        line += (f"; {len(names)} not in the map, run on every push until "
                 f"{map_command}: {shown}")
    return line


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
