#!/usr/bin/env python3
################################################################################
# File: gate_lists.py
# Path: {PROJECT_ROOT}/gate_lists.py
# Created by: Ryan Severe
# Created: 2026-11-15
# Last Updated: 2026-12-14
# Description: Builds the one-way gates' pattern files from a profile: the leak
#              denylist and the core-names list. Writes the two files named and
#              prints counts, never a pattern - the lists are secret-adjacent
#              and the person running this may be an agent whose output is logged.
#              Run beside a VENDORED record, it leaves the core's own repository
#              name off the leak list, since the core names itself throughout.
#              With --repo NAME, a tracked repository's own name is left off too.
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
import sys
from pathlib import Path

import sync
import vendor

HERE = Path(__file__).resolve().parent

# The gates match each line as a fixed string, ignoring case, after trimming it and
# dropping blank lines and lines that start with #. So nothing is escaped, and an entry
# is only unsafe if it is blank, starts with #, or spans lines (githooks/lib/pattern_file.sh).
# <key>-1 to <key>-9: the issue references a leak would show.
ISSUE_NUMBERS = range(1, 10)


def _entry(value: object, where: str) -> str:
    """One pattern as the gates will read it, or a refusal that names `where`, never the value."""
    if not isinstance(value, str) or not value.strip():
        raise sync.SyncError(f"every entry under {where} must be a non-empty string")
    text = value.strip()
    if "\n" in text or "\r" in text or text.startswith("#"):
        raise sync.SyncError(f"an entry under {where} starts with # or spans lines, which the "
                             "gates would read as a comment or as two patterns")
    return text


def _entries(manifest: dict, key: str) -> list[str]:
    value = manifest.get(key)
    if value is None:
        return []
    if not isinstance(value, list):
        raise sync.SyncError(f"{key!r} must be a list")
    return [_entry(item, repr(key)) for item in value]


def _issue_keys(manifest: dict) -> list[str]:
    """Every key sync.issue_keys would list: the source's, each live target's, each tracked repo's."""
    keys = []
    src = manifest.get("source") or {}
    if src.get("key"):
        keys.append(src["key"])
    for cfg in (manifest.get("targets") or {}).values():
        cfg = cfg or {}
        if not cfg.get("skip") and cfg.get("key"):
            keys.append(cfg["key"])
    for cfg in (manifest.get("tracked") or {}).values():
        if (cfg or {}).get("key"):
            keys.append(cfg["key"])
    return keys


def build(manifest: dict, core_repo: str | None = None,
          also_repo: str | None = None) -> tuple[list[str], list[str]]:
    """The leak denylist and the core-names list, each sorted and without repeats.

    A core names itself throughout, so when `core_repo` is given every leak entry equal to it,
    ignoring case, is left out, from whichever source it came. `also_repo` is another
    repository's own name, left out the same way.
    """
    src = manifest.get("source") or {}
    if not isinstance(src.get("repo"), str) or not src["repo"].strip():
        raise sync.SyncError("the profile has no source.repo, so a list built from it would "
                             "check nothing")
    source_repo = _entry(src["repo"], "'source.repo'")
    name = manifest.get("profile_name")
    profile_name = _entry(name, "'profile_name'") if name not in (None, "") else None

    leak = set(_entries(manifest, "personal"))
    for key in _issue_keys(manifest):
        base = _entry(key, "an issue key")
        leak.update(f"{base}-{n}" for n in ISSUE_NUMBERS)
    leak.add(source_repo)
    if profile_name:
        leak.add(profile_name)
    email = str((manifest.get("identity") or {}).get("email") or "").strip()
    if email:
        leak.add(_entry(email, "'identity.email'"))
    leak.update(_entries(manifest, "leak_extra"))

    core_names = {source_repo} | ({profile_name} if profile_name else set())
    own = {name.strip().lower() for name in (core_repo, also_repo) if name}
    if own:
        leak = {entry for entry in leak if entry.lower() not in own}
    return sorted(leak - {""}), sorted(core_names - {""})


def _write(path: Path, entries: list[str]) -> None:
    """One entry per line, a trailing newline, UTF-8 with no BOM."""
    path.write_bytes("".join(f"{entry}\n" for entry in entries).encode("utf-8"))


def _core_repo(core: Path) -> str | None:
    """The repository name the vendored record names, or None when there is no VENDORED.

    A VENDORED that exists but cannot be read raises vendor.VendorError, never None.
    """
    if not (core / vendor.VENDORED).exists():
        return None
    return vendor.read_record(core).source.partition("/")[2]


def _repo_refusal(repo: str, core_repo: str | None, manifest: dict) -> str | None:
    """Why `--repo repo` (already stripped) is refused, or None. First refusal wins: empty,
    then the core, then a name that is not under `tracked`; all compared ignoring case."""
    if not repo:
        return f"--repo {repo} is not a tracked repository in this profile"
    if core_repo and repo.lower() == core_repo.strip().lower():
        return f"--repo {repo} is the core; its name is already left out"
    tracked = manifest.get("tracked") or {}
    if repo.lower() not in {str(name).strip().lower() for name in tracked}:
        return f"--repo {repo} is not a tracked repository in this profile"
    return None


def main(argv: list[str] | None = None, core: Path = HERE) -> int:
    parser = argparse.ArgumentParser(
        prog="gate_lists.py",
        description="Write the one-way gate pattern files from profile.yaml. Writes the two "
                    "files named; prints counts, never patterns.")
    parser.add_argument("--profile", type=Path, default=Path("."),
                        help="the profile folder (default: the current folder)")
    parser.add_argument("--leak", type=Path, required=True,
                        help="the file to write the leak denylist to")
    parser.add_argument("--core-names", type=Path, required=True,
                        help="the file to write the core-names list to")
    parser.add_argument("--repo", default=None,
                        help="a tracked repository whose own name is also left off the leak "
                             "list, as the core's is")
    args = parser.parse_args(argv)
    try:
        manifest = sync.load_profile(sync.resolve_profile(args.profile))
        core_repo = _core_repo(core)
        core_only = build(manifest, core_repo)[0]  # a profile that cannot build exits 1 here
        repo = None if args.repo is None else args.repo.strip()
        refusal = None if repo is None else _repo_refusal(repo, core_repo, manifest)
        if refusal:
            print(f"[ERROR] {refusal}", file=sys.stderr)
            return 2
        leak, core_names = build(manifest, core_repo, repo)
        dropped = core_repo is not None and len(build(manifest)[0]) != len(core_only)
        repo_dropped = repo is not None and len(core_only) != len(leak)
    except (sync.SyncError, vendor.VendorError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    _write(args.leak, leak)
    _write(args.core_names, core_names)
    note = f", leaving out the core's own name ({core_repo})" if dropped else ""
    if repo is not None:
        if not repo_dropped:
            note += f", --repo {repo}: its name was not on the list"
        elif dropped:
            note += f" and {repo}'s"
        else:
            note += f", leaving out {repo}'s own name"
    print(f"[OK] wrote {len(leak)} leak pattern(s) to {args.leak} and "
          f"{len(core_names)} core name(s) to {args.core_names}{note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
