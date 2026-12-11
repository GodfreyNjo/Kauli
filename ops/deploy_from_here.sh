#!/bin/bash
# Deploy from this computer, without waiting for GitHub's checks (about ten minutes). GitHub still deploys on its own
# after its checks; both go through the same gate on the server (/root/kauli-ci/gate.sh), which holds one lock, only
# moves forward along GitHub's main, and puts the last good version back if the new one does not start. So the two
# never collide: whichever comes second finds the commit already live and does nothing.
#
#   bash ops/deploy_from_here.sh            push main, run the quality gate and the tests for what changed, deploy
#   bash ops/deploy_from_here.sh --no-tests skip the tests (the quality gate still runs)
#
# Needs: WSL with the project's environment (/root/kauli-env), a clean main, and ~/.kauli-deploy (kept outside the
# repository, which is public) with two lines: HOST=root@<server address> and KEY=<path to the server's ssh key>.
set -euo pipefail

CONF="$HOME/.kauli-deploy"
[ -f "$CONF" ] || { echo "Make $CONF with HOST=root@<server address> and KEY=<path to the ssh key> first."; exit 1; }
HOST="$(sed -n 's/^HOST=//p' "$CONF")"
KEY="$(sed -n 's/^KEY=//p' "$CONF")"
KEY="${KEY/#\~/$HOME}"
[ -n "$HOST" ] && [ -f "$KEY" ] || { echo "$CONF needs HOST= and KEY= (a key file that exists)."; exit 1; }
PY="/root/kauli-env/.venv/bin/python"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WSL_ROOT="/mnt/$(echo "${ROOT:1:1}" | tr 'A-Z' 'a-z')${ROOT:2}"
cd "$ROOT"

say() { echo "[$(date +%H:%M:%S)] $*"; }
in_wsl() { MSYS_NO_PATHCONV=1 wsl -e bash -c "cd '$WSL_ROOT' && $1"; }
server() { ssh -i "$KEY" -o BatchMode=yes -o ConnectTimeout=20 -o ServerAliveInterval=30 "$HOST" "$@"; }

[ "$(git branch --show-current)" = "main" ] || { say "Switch to main first."; exit 1; }
git diff --quiet HEAD -- || { say "There are changes that are not committed. Commit them (or set them aside) first."; exit 1; }

say "Bringing in anything new on GitHub and sending this computer's commits"
git fetch -q origin main
git merge-base --is-ancestor origin/main HEAD || git rebase -q origin/main
git push -q origin HEAD:main
SHA="$(git rev-parse HEAD)"

LIVE="$(server "git -C /root/kauli rev-parse HEAD")"
if git merge-base --is-ancestor "$SHA" "$LIVE"; then
  say "Already live: ${SHA:0:7}."
  exit 0
fi
say "Live is ${LIVE:0:7}; deploying ${SHA:0:7}:"
git log --oneline "$LIVE..$SHA" | head -20

say "Quality gate"
in_wsl "$PY scripts/quality_gate.py" | tail -3

if [ "${1:-}" != "--no-tests" ]; then
  TESTS="$(git diff --name-only "$LIVE" "$SHA" -- 'tests/test_*.py' | while read -r f; do [ -f "$f" ] && echo "$f"; done | tr '\n' ' ')"
  if [ -n "$TESTS" ]; then
    say "Tests for what changed: $TESTS"
    in_wsl "$PY -m pytest -q -p no:cacheprovider $TESTS" | tail -3
  else
    say "No test files changed; GitHub's checks will still run the whole suite."
  fi
fi

say "Deploying on the server (build, wait for running orders, back up, switch, check)"
server "SSH_ORIGINAL_COMMAND=$SHA bash /root/kauli-ci/gate.sh"
say "Done: ${SHA:0:7} is live. GitHub's checks still run the whole suite on it."
