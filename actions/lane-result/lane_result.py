#!/usr/bin/env python3
################################################################################
# File: lane_result.py
# Path: {PROJECT_ROOT}/actions/lane-result/lane_result.py
# Created by: Ryan Severe
# Created: 2026-11-29
# Last Updated: 2026-11-29
# Description: Checks that a pull request's head commit has a passing pre-merge
#              lane result. A pull request into the deploy branch whose head
#              commit declares a 'run pre-merge:' line needs the commit's newest
#              lane result, the tag gate-report/<stamp>/<sha>-pre-merge on
#              origin, to be a pass bound to that commit. No result reads as not
#              run, and a lookup that fails reads as a refusal: neither is ever
#              a pass. Any other pull request, and a head commit that declares
#              no lane line, need no result.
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
import json
import subprocess
import sys
from pathlib import Path

DEFAULT_GATE_CONFIG_FILE = ".githooks/gate-config"
GIT_TIMEOUT = 120
RESULT_REF_PATTERN = "refs/tags/gate-report/*/{sha}-pre-merge"
LANE_PREFIX = "run pre-merge:"


class Refusal(Exception):
    """Something the check cannot establish. It is reported and the check exits 1."""


def read_gate_config(path: Path) -> tuple[str, str]:
    """The deploy branch and the config folder rendered into gate-config.

    A file that cannot be read, or lacks either key, refuses: a default would let
    deleting the file change what is checked.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise Refusal(f"gate-config {path} cannot be read ({exc.strerror or exc}), "
                      "so the deploy branch is unknown") from exc
    values: dict[str, str] = {}
    for raw in text.splitlines():
        key, sep, value = raw.strip().partition("=")
        if sep and key in ("deploy-branch", "config-dir") and key not in values:
            values[key] = value.strip()
    for key in ("deploy-branch", "config-dir"):
        if not values.get(key):
            raise Refusal(f"gate-config {path} names no {key}")
    return values["deploy-branch"], values["config-dir"]


def declares_lane_line(path: Path) -> bool:
    """True when test-roots holds a lane line, by the rule the tests gate reads it with:
    a line that, after leading whitespace, starts 'run pre-merge:'. No file declares none."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return False
    except OSError as exc:
        raise Refusal(f"{path} cannot be read ({exc.strerror or exc}), "
                      "so the declared lane is unknown") from exc
    return any(line.lstrip().startswith(LANE_PREFIX) for line in text.splitlines())


def _git(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], capture_output=True, text=True,
                          timeout=GIT_TIMEOUT, check=False)


def newest_result(sha: str) -> tuple[str, str] | None:
    """The newest lane result for the commit on origin as (tag, object), or None. Newest
    is last by tag name, the name beginning with a UTC stamp. A lookup that fails raises."""
    try:
        listed = _git(["ls-remote", "origin", RESULT_REF_PATTERN.format(sha=sha)])
    except (OSError, subprocess.SubprocessError) as exc:
        raise Refusal(f"could not read the lane results ({exc})") from exc
    if listed.returncode != 0:
        raise Refusal("could not read the lane results: "
                      f"{listed.stderr.strip() or 'git ls-remote failed'}")
    found = [(parts[1], parts[0]) for parts in (line.split() for line in listed.stdout.splitlines())
             if len(parts) == 2]
    return max(found) if found else None


def read_result(ref: str, object_id: str) -> object:
    """The parsed report.json of a result tag. An unreadable document raises ValueError."""
    try:
        fetched = _git(["fetch", "--quiet", "origin", ref])
        shown = _git(["show", f"{object_id}:report.json"]) if fetched.returncode == 0 else fetched
    except (OSError, subprocess.SubprocessError) as exc:
        raise Refusal(f"could not read the lane results ({exc})") from exc
    if shown.returncode != 0:
        raise Refusal(f"could not read the lane results: {ref} has no readable report.json "
                      f"({shown.stderr.strip() or 'git failed'})")
    return json.loads(shown.stdout)


def check(sha: str, base: str, gate_config: Path) -> str:
    """The line to print when the pull request needs nothing more or the lane passed.
    Raises Refusal for everything else."""
    deploy, config_dir = read_gate_config(gate_config)
    if base.removeprefix("refs/heads/") != deploy:
        return f"{base} is not a pull request into the deploy branch ({deploy}): no lane result needed."
    if not declares_lane_line(Path(config_dir) / "test-roots"):
        return "no pre-merge lane command is declared, so no lane result is needed."

    newest = newest_result(sha)
    if newest is None:
        raise Refusal(f"the pre-merge lane has not run for {sha}: no result, so it reads as not run. "
                      "Run it with: sh .githooks/lane pre-merge")
    ref, object_id = newest
    try:
        report = read_result(ref, object_id)
    except ValueError as exc:
        raise Refusal(f"the lane result {ref} cannot be read as JSON ({exc})") from exc
    if not isinstance(report, dict):
        raise Refusal(f"the lane result {ref} cannot be read: it is not a JSON object")
    if report.get("commit") != sha:
        raise Refusal(f"the lane result {ref} is bound to another commit "
                      f"({report.get('commit')!r}), not {sha}")
    status = report.get("status")
    if status == "pass":
        return f"the pre-merge lane passed for {sha} ({ref})."
    if status == "fail":
        raise Refusal(f"the pre-merge lane failed for {sha} ({ref}).")
    raise Refusal(f"the lane result {ref} cannot be read: its status is {status!r}, "
                  "not pass or fail")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Require a passing pre-merge lane result.")
    parser.add_argument("--sha", required=True, help="the pull request's head commit")
    parser.add_argument("--base", required=True, help="the pull request's base branch")
    parser.add_argument("--gate-config", default=DEFAULT_GATE_CONFIG_FILE,
                        help="the rendered gate-config")
    args = parser.parse_args(argv)
    try:
        print(check(args.sha, args.base, Path(args.gate_config)))
    except Refusal as exc:
        print(f"REFUSED: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
