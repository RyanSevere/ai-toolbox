#!/bin/sh
################################################################################
# File: requires.sh
# Path: {PROJECT_ROOT}/actions/report-gate/requires.sh
# Created by: Ryan Severe
# Created: 2026-12-18
# Last Updated: 2026-12-18
# Description: Installs the packages a profile's test suite needs, so the tests
#              gate can run on a bare runner. The profile names one pip
#              requirements file with a 'requires: <path>' line in its
#              test-roots file, which sits in the config-dir that gate-config
#              names. Both files are read from the commit $SHA, never from the
#              checkout, which on a pull request can be another commit. The
#              requirements file is installed into a fresh virtual environment
#              under $RUNNER_TEMP, and only that command is run from the
#              declaration. The environment's bin directory is added to
#              $GITHUB_PATH last, once the install has succeeded, and
#              'declared=yes' is then written to $GITHUB_OUTPUT: a requires:
#              line is what turns the merge test on, and nothing is written
#              there in any other case. With no declaration file or no
#              'requires:' line nothing is installed, and the output says the
#              merged tree will not be tested. A
#              refusal by the reader, a file that is not in the commit, a
#              failed environment or a failed install fails the step.
#              Values arrive through the environment, never the script text.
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

: "${SHA:?SHA is required}"
: "${GATE_CONFIG:?GATE_CONFIG is required}"
: "${RUNNER_TEMP:?RUNNER_TEMP is required}"
: "${GITHUB_PATH:?GITHUB_PATH is required}"
: "${GITHUB_OUTPUT:?GITHUB_OUTPUT is required}"

if [ ! -f "$GATE_CONFIG" ]; then
  echo "REFUSED: gate-config $GATE_CONFIG cannot be read, so the declaration cannot be found."
  exit 1
fi

# tr strips the carriage return an autocrlf checkout leaves on Windows.
config_dir="$(sed -n 's/^config-dir=//p' "$GATE_CONFIG" | tr -d '\r' | head -n 1)"
if [ -z "$config_dir" ]; then
  echo "REFUSED: gate-config $GATE_CONFIG has no config-dir=, so the declaration cannot be found."
  exit 1
fi
case "/$config_dir/" in
  */../*|//*|*\\*)
    echo "REFUSED: config-dir '$config_dir' in $GATE_CONFIG is not a path inside the repository."
    exit 1
    ;;
esac

reader="$(dirname "$GATE_CONFIG")/lib/test_decl.sh"
if [ ! -f "$reader" ]; then
  echo "REFUSED: the reader $reader is missing, so the declaration cannot be read."
  exit 1
fi

# The commit's own tree, from a temporary index so the real index and working tree are not
# touched. checkout-index, not git archive, which drops export-ignore files. A failure here
# is a refusal, never a commit with no declaration.
tree="$(mktemp -d "$RUNNER_TEMP/requires-tree.XXXXXX")"
index_dir="$(mktemp -d "$RUNNER_TEMP/requires-index.XXXXXX")"
if ! GIT_INDEX_FILE="$index_dir/index" git read-tree "$SHA" \
    || ! GIT_INDEX_FILE="$index_dir/index" git checkout-index -a --prefix="$tree/"; then
  echo "REFUSED: could not read the tree of commit $SHA, so the declaration cannot be read."
  exit 1
fi

declaration="$tree/$config_dir/test-roots"
if [ ! -f "$declaration" ]; then
  echo "No $config_dir/test-roots in $SHA: nothing to install, and the merged tree will not be tested."
  exit 0
fi

# shellcheck source=/dev/null
. "$reader"
if ! requirements="$(decl_requires "$declaration")"; then
  echo "$requirements"
  echo "REFUSED: $config_dir/test-roots in $SHA cannot be read, so nothing is installed."
  exit 1
fi
if [ -z "$requirements" ]; then
  echo "No requires: line in $config_dir/test-roots: nothing to install, and the merged tree will not be tested."
  exit 0
fi

if [ ! -f "$tree/$requirements" ]; then
  echo "REFUSED: $requirements, named by requires: in $config_dir/test-roots, is not a file in $SHA."
  exit 1
fi

venv="$(mktemp -d "$RUNNER_TEMP/requires-venv.XXXXXX")"
if ! python3 -m venv "$venv"; then
  echo "REFUSED: could not make a virtual environment for $requirements."
  exit 1
fi

# The one command run from the declaration. Nothing is installed outside the environment.
echo "Installing $requirements from $SHA into $venv"
if ! "$venv/bin/python" -m pip install -r "$tree/$requirements"; then
  echo "REFUSED: pip could not install $requirements."
  exit 1
fi

echo "$venv/bin" >> "$GITHUB_PATH"
# The line that turns the merge test on: the steps that follow run the tests gate only for it.
echo "declared=yes" >> "$GITHUB_OUTPUT"
echo "Installed $requirements; $venv/bin is on the path for the steps that follow."
exit 0
