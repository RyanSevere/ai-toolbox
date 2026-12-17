#!/usr/bin/env python3
################################################################################
# File: freshness.py
# Path: {PROJECT_ROOT}/.cursor/hooks/lib/freshness.py
# Created by: Ryan Severe
# Created: 2026-12-16
# Last Updated: 2026-12-16
# Description: Keeps a checkout current for the session-start hook. It fetches,
#              and fast-forwards a checkout that is clean and only behind its
#              upstream. Any other state is left alone, with one line saying
#              why. A lookup that fails is reported as unknown freshness,
#              never as current.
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

import os
import shutil
import subprocess
from pathlib import Path

LOCAL_TIMEOUT = 5.0  # seconds for each git call that does not touch the network


class _Unknown(Exception):
    """A git call could not give an answer; the message is the line's reason."""


def _is_repository(repo: Path) -> bool:
    try:
        return any((folder / ".git").exists() for folder in (repo, *repo.parents))
    except OSError:
        return False


def _git(repo: Path, *args: str, timeout: float) -> subprocess.CompletedProcess:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    try:
        return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout, env=env,
                              check=False)
    except subprocess.TimeoutExpired:
        raise _Unknown(f"git {args[0]} timed out") from None
    except OSError:
        raise _Unknown("git could not be run") from None


def _out(repo: Path, *args: str) -> str:
    """The stdout of a git call that must succeed; _Unknown when it does not."""
    done = _git(repo, *args, timeout=LOCAL_TIMEOUT)
    if done.returncode != 0:
        raise _Unknown(f"git {args[0]} failed")
    return done.stdout.strip()


def _unknown(reason: str) -> str:
    return f"Checkout freshness is unknown: {reason}. Nothing was changed."


def _inspect(repo: Path, fetch_timeout: float) -> str | None:
    if shutil.which("git") is None:
        raise _Unknown("git was not found")
    done = _git(repo, "symbolic-ref", "--short", "-q", "HEAD", timeout=LOCAL_TIMEOUT)
    branch = done.stdout.strip() if done.returncode == 0 else ""
    if not branch:
        return "Checkout not moved: HEAD is detached, so it has no upstream."
    remote = _git(repo, "config", "--get", f"branch.{branch}.remote", timeout=LOCAL_TIMEOUT)
    merge = _git(repo, "config", "--get", f"branch.{branch}.merge", timeout=LOCAL_TIMEOUT)
    if remote.returncode != 0 or merge.returncode != 0:
        if remote.returncode > 1 or merge.returncode > 1:
            raise _Unknown("the upstream could not be read")
        return f"Checkout not moved: branch {branch} has no upstream."
    upstream_branch = merge.stdout.strip().removeprefix("refs/heads/")
    if upstream_branch != branch:
        return (f"Checkout not moved: local branch {branch} differs from its upstream branch "
                f"{upstream_branch}.")
    fetched = _git(repo, "fetch", "--quiet", remote.stdout.strip(), timeout=fetch_timeout)
    if fetched.returncode != 0:
        raise _Unknown("the fetch failed")
    counts = _out(repo, "rev-list", "--left-right", "--count", "HEAD...@{upstream}").split()
    try:
        ahead, behind = int(counts[0]), int(counts[1])
    except (IndexError, ValueError):
        raise _Unknown("the commit counts could not be read") from None
    if not ahead and not behind:
        return None
    if ahead and behind:
        return (f"Checkout not moved: it has diverged from its upstream, {ahead} ahead and "
                f"{behind} behind.")
    if ahead:
        return f"Checkout not moved: it is {ahead} commits ahead of its upstream."
    listed = _git(repo, "status", "--porcelain", "--untracked-files=no", timeout=LOCAL_TIMEOUT)
    if listed.returncode != 0:
        raise _Unknown("git status failed")
    state = [line for line in listed.stdout.splitlines() if line]
    staged = any(line[0] not in " ?" for line in state)
    unstaged = any(line[1] != " " for line in state)
    if staged or unstaged:
        which = ("staged and unstaged" if staged and unstaged else
                 "staged" if staged else "unstaged")
        return f"Checkout not moved: it has {which} changes to tracked files."
    merged = _git(repo, "merge", "--ff-only", "@{upstream}", timeout=LOCAL_TIMEOUT)
    if merged.returncode != 0:
        return (f"Checkout not moved: the fast-forward of {behind} commits was refused by git. "
                "Nothing was changed.")
    return f"Checkout fast-forwarded by {behind} commits to match its upstream."


def check_and_forward(repo: Path, fetch_timeout: float) -> str | None:
    """Fetch, and fast-forward repo when it is clean and only behind its upstream.

    Returns None when there is nothing to say (not a git repository, or 0 commits behind), else
    one line for the session. It never raises for a git failure: that is a line saying freshness
    is unknown.
    """
    if not _is_repository(repo):
        return None
    try:
        return _inspect(repo, fetch_timeout)
    except _Unknown as exc:
        return _unknown(str(exc))
