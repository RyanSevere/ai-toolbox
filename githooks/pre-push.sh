#!/bin/sh
################################################################################
# File: pre-push.sh
# Path: {PROJECT_ROOT}/githooks/pre-push.sh
# Created by: Ryan Severe
# Created: 2026-09-23
# Last Updated: 2026-12-22
# Description: Runs the gates named in the pushed commit's .githooks/gates/enabled
#              before a push, and names every gate it skips. Where gate-config
#              names a release-tag, first checks the rendered rules are the
#              profile's newest release. Two rules decide a failing gate: on the
#              deploy branch any failing gate refuses the push here, and on every
#              branch a failing gate named in refuse_everywhere (secret-scan)
#              does, because the push itself publishes it. Elsewhere a failing
#              gate is published as a report and the push goes through. A passing
#              set is published as a report tag so CI can confirm the push was
#              gated. In the profile repo it
#              first refuses a profile.lock that disagrees with features:.
#              Transport and sequencing only - it owns no gate logic.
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

set -eu

# Guard first, and before anything expensive. Verified 2026-09-23: a push issued
# from inside this hook re-invokes it, so without this the inner push recurses.
if [ "${GATE_REPORT_PUSH:-}" = "1" ]; then
  exit 0
fi

remote_name="${1:-origin}"
hook_started="$(date +%s)"
repo_root="$(git rev-parse --show-toplevel)"
gates_dir="$repo_root/.githooks/gates"
tag_root="gate-report"
retain_days=7
# Gates whose failure refuses the push on every branch, not only the deploy branch: a
# failure here means the push itself publishes something that cannot be taken back.
refuse_everywhere="secret-scan"

if [ ! -d "$gates_dir" ]; then
  echo "pre-push: no $gates_dir, nothing to gate" >&2
  exit 0
fi

# Which branch a failing gate actually blocks. Rendered by sync.py from the
# manifest, because a repository may deploy from dev rather than main -
# and rendered rather than git config, which one command changed unseen.
. "$(dirname "$0")/lib/gate_config.sh"
if ! deploy_branch="$(gate_config deploy-branch)"; then
  echo "pre-push: refusing - .githooks/gate-config has no deploy-branch, so there is no" >&2
  echo "          telling which branch a failing gate blocks. Re-render this repo from" >&2
  echo "          its profile: python core/sync.py --profile . <this repo> --write" >&2
  exit 1
fi

# Rendered only into the profile repo, the one that holds a lock. A target trusts its
# rendered list, so absence here is a target, not a default.
consent_script="$(gate_config consent-check)" || consent_script=""

. "$(dirname "$0")/lib/report_tag.sh"

enabled_at() {
  # The gate names in the enabled list as committed at $1: comments, blanks and the
  # carriage return an autocrlf checkout leaves are dropped. Fails if there is no list.
  ea_text="$(git show "$1:.githooks/gates/enabled" 2>/dev/null)" || return 1
  printf '%s\n' "$ea_text" | tr -d '\r' \
    | sed -e 's/#.*//' -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//' | grep -v '^$' || true
}

listed() {
  # Is $1 one of the newline-separated names in $2? Exact, never a pattern.
  printf '%s\n' "$2" | grep -qxF -- "$1"
}

skipped_gates() {
  # Every gate script here that the enabled list $1 leaves out.
  for sg_gate in "$gates_dir"/*.sh; do
    [ -e "$sg_gate" ] || continue
    sg_name="$(basename "$sg_gate" .sh)"
    listed "$sg_name" "$1" || printf '%s\n' "$sg_name"
  done
}

flag_changes() {
  # One line per gate that differs between the enabled lists $1 (before) and $2 (after).
  printf '%s\n' "$1" | while IFS= read -r fc_name; do
    [ -z "$fc_name" ] || listed "$fc_name" "$2" || printf '%s: on -> off\n' "$fc_name"
  done
  printf '%s\n' "$2" | while IFS= read -r fc_name; do
    [ -z "$fc_name" ] || listed "$fc_name" "$1" || printf '%s: off -> on\n' "$fc_name"
  done
}

consent_check() {
  # The profile repo only: profile.lock and features: must agree at the pushed commit $1,
  # checked in a worktree of that commit because the working tree can differ from it.
  case "$consent_script" in
    "" | /* | *..* | *[!A-Za-z0-9._/-]*)
      echo "pre-push: refusing - gate-config consent-check '$consent_script' is not a" >&2
      echo "          repo-relative path. Re-render this repo: python core/sync.py --profile . --self --write" >&2
      return 1 ;;
  esac
  # python3 first would find the Windows Store stub, which exists and does not run.
  cc_py=""
  for cc_candidate in python python3; do
    if command -v "$cc_candidate" >/dev/null 2>&1 \
        && "$cc_candidate" -c "import yaml" >/dev/null 2>&1; then
      cc_py="$cc_candidate"
      break
    fi
  done
  if [ -z "$cc_py" ]; then
    echo "pre-push: refusing - no python that can import yaml, so profile.lock cannot be" >&2
    echo "          checked. A check that cannot run is not a pass." >&2
    return 1
  fi
  cc_tree="$(mktemp -d)"
  if ! git worktree add --quiet --detach "$cc_tree" "$1" >/dev/null 2>&1; then
    rm -rf "$cc_tree"
    echo "pre-push: refusing - could not check out $1 to check its profile.lock" >&2
    return 1
  fi
  cc_status=0
  cc_out="$(cd "$cc_tree" && env -u GIT_DIR -u GIT_WORK_TREE -u GIT_INDEX_FILE \
    "$cc_py" "$consent_script" --check --profile . 2>&1)" || cc_status=1
  git worktree remove --force "$cc_tree" >/dev/null 2>&1 || true
  rm -rf "$cc_tree"
  if [ "$cc_status" -ne 0 ]; then
    echo "pre-push: refusing - profile.lock and profile.yaml features: disagree at $1." >&2
    printf '%s\n' "$cc_out" | sed 's/^/    /' >&2
    return 1
  fi
}

rules_ls_remote() {
  # The profile's release tags on $1 matching the glob $2, peeled: `git ls-remote` output,
  # failing if the remote cannot be read or does not answer within 20 seconds. timeout(1)
  # where it is the real one (Windows has an unrelated timeout.exe, and macOS has none),
  # otherwise a background watchdog. stdin is closed: the hook's own is the ref list.
  if timeout 1 true >/dev/null 2>&1; then
    timeout 20 git ls-remote --tags "$1" "refs/tags/$2" "refs/tags/$2^{}" < /dev/null 2>/dev/null
    return
  fi
  rl_out="$(mktemp)"
  git ls-remote --tags "$1" "refs/tags/$2" "refs/tags/$2^{}" < /dev/null > "$rl_out" 2>/dev/null &
  rl_pid=$!
  ( sleep 20; kill "$rl_pid" 2>/dev/null ) > /dev/null 2>&1 &
  rl_dog=$!
  rl_status=0
  wait "$rl_pid" || rl_status=1
  kill "$rl_dog" 2>/dev/null || true
  wait "$rl_dog" 2>/dev/null || true
  if [ "$rl_status" -eq 0 ]; then
    cat "$rl_out" || rl_status=1
  fi
  rm -f "$rl_out"
  return "$rl_status"
}

rules_newest_release() {
  # "<name> <commit>" for the release tag sorting last by name on the profile remote $1,
  # among the tags matching $2. Peeled, so an annotated tag gives its commit. Fails with
  # nothing printed if the remote cannot be read or no tag matches.
  rn_listing="$(rules_ls_remote "$1" "$2")" || return 1
  # name, 0 for a tag's own line or 1 for its peeled one, sha: the peeled line sorts after.
  rn_last="$(printf '%s\n' "$rn_listing" \
    | sed -n -e 's#^\([0-9a-f]*\)[[:space:]]*refs/tags/\(.*\)^{}$#\2 1 \1#p;t' \
             -e 's#^\([0-9a-f]*\)[[:space:]]*refs/tags/\(.*\)$#\2 0 \1#p' \
    | LC_ALL=C sort -k1,1 -k2,2 | tail -n 1)"
  [ -n "$rn_last" ] || return 1
  read -r rn_name _ rn_commit <<EOF
$rn_last
EOF
  printf '%s %s\n' "$rn_name" "$rn_commit"
}

rules_verdict() {
  # Says how the rendered rules stand against the newest release, or why that cannot be told.
  # Prints nothing when current; otherwise one line starting "behind" or "unknown". The
  # stamp is line 1 of gate-config; a gate-config with no release-tag line is not checked,
  # and neither is one whose stamp carries no sha (the profile's own repository).
  rv_glob="$(gate_config release-tag)" || return 0
  rv_stamp="$(sed -n '1p' "$repo_root/.githooks/gate-config" 2>/dev/null | tr -d '\r')"
  rv_rest="${rv_stamp#\# generated from }"
  if [ "$rv_rest" = "$rv_stamp" ]; then
    echo "unknown: line 1 of .githooks/gate-config is not a generated-from stamp"
    return 0
  fi
  rv_source="${rv_rest%% *}"
  case "$rv_source" in
    *@*) rv_sha="${rv_source#*@}" ;;
    *)
      case "${rv_rest#"$rv_source"}" in
        " - edit the source"*) return 0 ;;
      esac
      echo "unknown: the stamp in .githooks/gate-config is not in the stamp format"
      return 0 ;;
  esac
  if ! printf '%s' "$rv_sha" | grep -qx '[0-9a-f]\{7,40\}'; then
    echo "unknown: the stamp sha '$rv_sha' in .githooks/gate-config is not a commit sha"
    return 0
  fi
  if ! rv_remote="$(gate_config profile-remote)"; then
    echo "unknown: .githooks/gate-config has release-tag but no profile-remote"
    return 0
  fi
  if ! rv_newest="$(rules_newest_release "$rv_remote" "$rv_glob")"; then
    echo "unknown: no release tag matching $rv_glob could be read from $rv_remote"
    return 0
  fi
  rv_name="${rv_newest%% *}"
  rv_commit="${rv_newest#* }"
  case "$rv_commit" in
    "$rv_sha"*) ;;
    *) echo "behind: the rendered rules ($rv_sha) are not the newest release $rv_name ($(printf '%.7s' "$rv_commit"))" ;;
  esac
}

rules_freshness() {
  # Refuses (returns 1) on the deploy branch when the rules are behind or cannot be told
  # to be current; elsewhere warns once and carries on. $1 is the ref being pushed.
  rf_verdict="$(rules_verdict)"
  [ -n "$rf_verdict" ] || return 0
  case "$rf_verdict" in
    behind:*) rf_text="${rf_verdict#behind: }. Run 'python <profile>/core/sync.py --pull' in this repository" ;;
    *) rf_text="cannot tell whether the rules are current (${rf_verdict#unknown: })" ;;
  esac
  if [ "$1" = "refs/heads/$deploy_branch" ]; then
    echo "pre-push: refusing - $rf_text." >&2
    return 1
  fi
  echo "pre-push: warning - $rf_text." >&2
}

cutoff_stamp() {
  # GNU first, BSD second. Neither is guaranteed, and a wrong cutoff would
  # delete live reports - so failure here skips pruning rather than guessing.
  date -u -d "$retain_days days ago" +%Y%m%d 2>/dev/null \
    || date -u -v-"$retain_days"d +%Y%m%d 2>/dev/null \
    || return 1
}

prune_reports() {
  cutoff="$(cutoff_stamp)" || {
    echo "pre-push: cannot compute a $retain_days-day cutoff with this date(1); not pruning" >&2
    return 0
  }
  # '**' and not '*'. A single star does not cross a '/' in a ref pattern, so
  # 'refs/tags/gate-report/*' matched none of gate-report/<date>/<sha> and the
  # prune silently did nothing while exiting zero. Found 2026-09-23 by tagging
  # synthetic old reports rather than waiting a week.
  pruned=0
  for ref in $(git for-each-ref --format='%(refname:short)' "refs/tags/$tag_root/**"); do
    stamp="$(printf '%s' "$ref" | cut -d/ -f2 | cut -d- -f1)"
    case "$stamp" in
      [0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9]) ;;
      *) continue ;;  # not a stamp this hook wrote; leave it alone
    esac
    [ "$stamp" -lt "$cutoff" ] || continue
    git tag -d "$ref" >/dev/null 2>&1 || true
    # stdin is redirected because the hook's own stdin is the ref list git is
    # about to push, and an inner command must not consume it. The failure is
    # reported rather than swallowed - a prune that quietly does nothing leaves
    # the remote growing forever with nothing to show for it.
    if GATE_REPORT_PUSH=1 git push --quiet "$remote_name" ":refs/tags/$ref" < /dev/null; then
      pruned=$((pruned + 1))
    else
      echo "pre-push: could not delete remote tag $ref" >&2
    fi
  done
  [ "$pruned" -eq 0 ] || echo "pre-push: pruned $pruned report tag(s) older than $cutoff" >&2
}

run_gates() {
  # Emits the gates object on stdout; returns 1 if any gate failed.
  # $1 is the sha being pushed, $2 the sha already on the remote. Gates that
  # compare a range need both, and the remote's name, passed third; the rest
  # ignore them. $3 is the enabled list.
  local_sha="$1"
  remote_sha="$2"
  failed=0
  failed_names=""
  first=1
  overhead=0
  gates_sum=0
  # Read line by line, never word-split: an unquoted list would glob a forged '*'.
  # A gate's stdin is closed, because the loop's stdin is the list itself.
  while IFS= read -r name; do
    [ -n "$name" ] || continue
    gate="$gates_dir/$name.sh"
    started="$(date +%s)"
    if ! printf '%s' "$name" | grep -qx '[a-z0-9][a-z0-9-]*'; then
      status="fail"
      detail="listed in enabled, but not a gate name"
    elif [ ! -f "$gate" ]; then
      status="fail"
      detail="listed in enabled, but $gate does not exist"
    elif detail="$(sh "$gate" "$local_sha" "$remote_sha" "$remote_name" 2>&1 < /dev/null)"; then
      status="pass"
    else
      status="fail"
    fi
    if [ "$status" = "fail" ]; then
      failed=1
      failed_names="$failed_names$name
"
      echo "pre-push: $name FAILED" >&2
      printf '%s\n' "$detail" | sed 's/^/    /' >&2
    fi
    ended="$(date +%s)"
    seconds=$(( ended - started ))
    gates_sum=$(( gates_sum + seconds ))
    [ "$status" = "fail" ] || echo "pre-push: $name passed (${seconds}s)" >&2
    [ "$first" -eq 1 ] || printf ',\n'
    first=0
    printf '    "%s": {"status": "%s", "seconds": %s, "detail": "%s"}' \
      "$(printf '%s' "$name" | json_escape)" "$status" "$seconds" \
      "$(printf '%s' "$detail" | json_escape)"
    # The hook's own work after the gate's seconds were read, and not part of them.
    overhead=$(( overhead + $(date +%s) - ended ))
  done <<EOF
$3
EOF
  # This runs in a command substitution, so a variable cannot carry these out.
  printf '%s %s\n' "$overhead" "$gates_sum" > "$gate_times_file"
  # The same goes for the names of the failed gates, for the check after this one.
  printf '%s' "$failed_names" > "$gate_failed_file"
  return "$failed"
}

publish_report() {
  commit="$1"
  gates_json="$2"
  skipped_json="$3"
  changes_json="$4"
  tag="$tag_root/$(date -u +%Y%m%d-%H%M%S)/$commit"

  # The hook's own steps, each in whole seconds; one that did not run is left out.
  read -r pr_overhead pr_gates < "$gate_times_file" || { pr_overhead=0; pr_gates=0; }
  # The steps so far, as seconds is: on a push of several refs they add up across refs.
  overhead_total=$(( overhead_total + pr_overhead ))
  total=$(( $(date +%s) - hook_started ))
  steps_json=""
  steps_sum="$pr_gates"
  for pr_pair in "prune:$step_prune" "consent:$step_consent" "freshness:$step_freshness" \
                 "enabled_lists:$step_enabled" "gate_overhead:$overhead_total"; do
    pr_value="${pr_pair#*:}"
    [ -n "$pr_value" ] || continue
    steps_sum=$(( steps_sum + pr_value ))
    steps_json="${steps_json:+$steps_json, }\"${pr_pair%%:*}\": $pr_value"
  done
  # What no step above accounts for, so the report adds up. Never negative: whole-second
  # truncation of the parts can add to more than the whole by a second.
  pr_remainder=$(( total - steps_sum ))
  [ "$pr_remainder" -ge 0 ] || pr_remainder=0
  steps_json="$steps_json, \"remainder\": $pr_remainder"

  tmp="$(mktemp)"
  # seconds is the whole hook so far, pruning included.
  printf '{\n  "commit": "%s",\n  "generated": "%s",\n  "seconds": %s,\n  "steps": {%s},\n  "skipped": %s,\n  "flag_changes": %s,\n  "gates": {\n%s\n  }\n}\n' \
    "$commit" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$total" "$steps_json" \
    "$skipped_json" "$changes_json" "$gates_json" > "$tmp"

  # The push is the thing that has to have happened, not the update-ref. A report
  # that never reached the remote is indistinguishable from one never written.
  pr_started="$(date +%s)"
  if ! publish_report_tag "$tag" "$tmp" "gate report for $commit" "$remote_name"; then
    rm -f "$tmp"
    echo "pre-push: could not publish $tag. CI will refuse this push." >&2
    return 1
  fi
  publish_seconds=$(( publish_seconds + $(date +%s) - pr_started ))
  published=1
  rm -f "$tmp"
}

gate_times_file="$(mktemp)"
gate_failed_file="$(mktemp)"
trap 'rm -f "$gate_times_file" "$gate_failed_file"' EXIT
publish_seconds=0
published=0
# The hook's own steps, summed over every pushed ref. Empty means the step never ran.
step_consent=""
step_freshness=""
step_enabled=0
overhead_total=0

prune_started="$(date +%s)"
prune_reports
step_prune=$(( $(date +%s) - prune_started ))

# stdin carries: <local ref> <local sha> <remote ref> <remote sha>
while read -r _local_ref local_sha remote_ref remote_sha; do
  # The last field keeps any carriage return a CRLF-fed stdin leaves, and a sha with one
  # matches neither the all-zero test nor any commit.
  remote_sha="$(printf '%s' "$remote_sha" | tr -d '\r')"
  # Branches only, tested on the remote ref. A push of --tags hands this loop one
  # line per tag, and without this the hook published a report for each - four
  # reports for one push, observed 2026-09-23. The local ref is not usable here:
  # 'git push origin HEAD:refs/heads/main' reports it as 'HEAD'.
  case "$remote_ref" in
    refs/heads/*) ;;
    *) continue ;;
  esac

  # An all-zero local sha means the ref is being deleted. Nothing to gate.
  case "$local_sha" in
    *[!0]*) ;;
    *) continue ;;
  esac

  # The list as pushed, not as checked out - CI reads the pushed commit's copy. A
  # missing list refuses: running everything or nothing would both be a guess.
  step_started="$(date +%s)"
  if ! enabled="$(enabled_at "$local_sha")"; then
    echo "pre-push: refusing - $local_sha has no .githooks/gates/enabled, so there is no" >&2
    echo "          telling which gates this repo runs. Re-render this repo from" >&2
    echo "          its profile: python core/sync.py --profile . <this repo> --write" >&2
    exit 1
  fi
  step_enabled=$(( step_enabled + $(date +%s) - step_started ))

  if [ -n "$consent_script" ]; then
    step_started="$(date +%s)"
    consent_check "$local_sha" < /dev/null || exit 1
    step_consent=$(( ${step_consent:-0} + $(date +%s) - step_started ))
  fi

  step_started="$(date +%s)"
  # A new branch has no remote sha, so it is compared with the deploy branch. With
  # neither, say so - printing nothing would read as "no flag changed".
  base="$remote_sha"
  case "$base" in
    *[!0]*) ;;
    *) base="$(git rev-parse --verify --quiet "refs/remotes/$remote_name/$deploy_branch")" \
         || base="" ;;
  esac
  if [ -z "$base" ]; then
    echo "pre-push: no earlier pushed list to compare gate flags with" >&2
    changes=""
  elif ! before="$(enabled_at "$base")"; then
    echo "pre-push: cannot read an enabled list at $base to compare gate flags with" >&2
    changes=""
  else
    changes="$(flag_changes "$before" "$enabled")"
  fi
  step_enabled=$(( step_enabled + $(date +%s) - step_started ))
  [ -z "$changes" ] || printf '%s\n' "$changes" | sed 's/^/pre-push: flag changed: /' >&2

  # An empty list passes everything, so it is said aloud: a repo whose owner
  # believes it is gated must not push unchecked without a word.
  if [ -z "$enabled" ]; then
    echo "pre-push: no gates enabled - this push is not checked" >&2
  fi

  skipped="$(skipped_gates "$enabled")"
  [ -z "$skipped" ] || printf '%s\n' "$skipped" \
    | sed 's/^/pre-push: skipped /; s/$/ (off in profile.lock)/' >&2

  # Each line's own ref, set before its gates run; a gate that picks a range reads it.
  PUSH_REMOTE_REF="$remote_ref"
  export PUSH_REMOTE_REF

  # Opt-in by the rendered release-tag line. Before the gates: a target on stale rules has
  # no business spending minutes on gates the newer rules may have changed.
  if gate_config release-tag > /dev/null 2>&1; then
    step_started="$(date +%s)"
    rules_freshness "$remote_ref" || exit 1
    step_freshness=$(( ${step_freshness:-0} + $(date +%s) - step_started ))
  else
    rules_freshness "$remote_ref" || exit 1
  fi

  if ! gates_json="$(run_gates "$local_sha" "$remote_sha" "$enabled")"; then
    # run_gates runs in a command substitution, so the names of the failed gates come
    # back in a file. A file that cannot be read is an unknown, and an unknown is not
    # "not the secret scan": every branch refuses.
    if ! failed_names="$(cat "$gate_failed_file" 2>/dev/null)"; then
      echo "pre-push: refusing - could not tell which gate failed, so a failing secret-scan" >&2
      echo "          cannot be ruled out, and a secret is published by the push itself." >&2
      exit 1
    fi
    # A gate in refuse_everywhere refuses on every branch. Publishing a report would not
    # take a secret back out of the remote, so none is published.
    for rg_name in $refuse_everywhere; do
      if listed "$rg_name" "$failed_names"; then
        echo "pre-push: refusing - secret-scan failed, and a secret is published by the push itself, on any branch." >&2
        echo "          Remove it from the commit that adds it (amend or rebase): a later commit that deletes it does not take it out of the push." >&2
        exit 1
      fi
    done
    # Every other gate's failure is judged by the branch. Moving gates to push time was
    # to stop failing checks emailing and building, not to stop work leaving a machine -
    # so a feature branch carries the failure forward as a published report and lets the
    # push through.
    if [ "$remote_ref" = "refs/heads/$deploy_branch" ]; then
      echo "pre-push: refusing - $deploy_branch is the deploy branch." >&2
      echo "          Push this to another branch, or fix the gate above." >&2
      exit 1
    fi
    echo "pre-push: publishing a failing report for $remote_ref and continuing." >&2
    echo "          CI will show this red. It will not merge into $deploy_branch." >&2
  fi

  # '%s\n', because read drops a last line with no newline - and with it a name.
  skipped_json="$(printf '%s\n' "$skipped" | sed '/^$/d' | json_list)"
  changes_json="$(printf '%s\n' "$changes" | sed '/^$/d' | json_list)"
  publish_report "$local_sha" "$gates_json" "$skipped_json" "$changes_json" || exit 1
done

# Last, so it follows the publish push's own output. Not in any report: the report is
# written before the push it would time.
[ "$published" -eq 0 ] || echo "pre-push: publish ${publish_seconds}s" >&2

exit 0
