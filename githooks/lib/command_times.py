#!/usr/bin/env python3
################################################################################
# File: command_times.py
# Path: {PROJECT_ROOT}/githooks/lib/command_times.py
# Created by: Ryan Severe
# Created: 2026-12-12
# Last Updated: 2026-12-12
# Description: Called by the tests gate when it runs commands in parallel. Reads
#              the declared test commands on stdin, one per line, and prints
#              each one's position (counting from 1) in the order to start
#              them: slowest first by the times in the newest local push report,
#              commands with no time after every timed one, ties and untimed
#              commands in declared order. Reads local tags only, writes
#              nothing, and exits non-zero, printing nothing, when there is no
#              usable report or no command with a time: the caller then keeps
#              declared order.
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
import re
import subprocess
import sys

TIMEOUT = 30
TAG_ROOT = "refs/tags/gate-report/"
# The hook stores the tests gate's output with newlines turned to spaces, so a command's
# result follows its 'run:' text after whitespace: 'pass (<n> s)' or 'FAILED (exit <rc>, <n> s)'.
RESULT = r"\s+(?:pass \((\d+) s\)|FAILED \(exit \d+, (\d+) s\))"


class NoTimes(Exception):
    """There is nothing to order by. The caller keeps declared order."""


def git(*args: str) -> str:
    try:
        done = subprocess.run(("git",) + args, capture_output=True, timeout=TIMEOUT, check=False)
    except (OSError, subprocess.SubprocessError) as error:
        raise NoTimes(f"git could not run: {error}") from error
    if done.returncode != 0:
        raise NoTimes(f"git {args[0]} failed")
    return done.stdout.decode("utf-8", errors="replace")


def newest_push_report() -> str:
    """The tag of the newest push report, by the date in its name. A tag ending
    '-pre-merge' is a lane result and is never a push report."""
    best = None
    for name in git("for-each-ref", "--format=%(refname)", TAG_ROOT).split():
        parts = name.split("/")
        if len(parts) != 5 or name.endswith("-pre-merge"):
            continue
        key = (parts[3], name)
        if best is None or key > best:
            best = key
    if best is None:
        raise NoTimes("no local push report")
    return best[1]


def tests_detail(tag: str) -> str:
    try:
        report = json.loads(git("show", f"{tag}:report.json"))
        detail = report["gates"]["tests"]["detail"]
    except (ValueError, KeyError, TypeError) as error:
        raise NoTimes(f"report unreadable or has no tests gate: {error!r}") from error
    if not isinstance(detail, str):
        raise NoTimes("the tests gate's detail is not text")
    return detail


def seconds_of(detail: str, command: str) -> int | None:
    """The command's time in the report, or None. An exact match on its text, so a command
    that begins another's text is not mistaken for it."""
    found = re.search(r"(?:^|\s)run: " + re.escape(command) + RESULT, detail)
    if found is None:
        return None
    return int(found.group(1) or found.group(2))


def start_order(commands: list[str], detail: str) -> list[int]:
    times = [seconds_of(detail, command) for command in commands]
    timed = [i for i, secs in enumerate(times) if secs is not None]
    if not timed:
        raise NoTimes("no declared command has a time in the report")
    untimed = [i for i, secs in enumerate(times) if secs is None]
    timed.sort(key=lambda i: -times[i])  # stable: equal times keep declared order
    return [i + 1 for i in timed + untimed]


def main() -> int:
    text = sys.stdin.buffer.read().decode("utf-8", errors="replace")
    commands = [line.rstrip("\r") for line in text.split("\n")]
    if commands and commands[-1] == "":
        commands.pop()
    try:
        if not any(commands):
            raise NoTimes("no commands given")
        order = start_order(commands, tests_detail(newest_push_report()))
    except NoTimes as error:
        print(f"command_times: {error}", file=sys.stderr)
        return 1
    # Bytes, so Windows does not turn the newlines into carriage returns and newlines.
    sys.stdout.buffer.write("".join(f"{i}\n" for i in order).encode("ascii"))
    sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
