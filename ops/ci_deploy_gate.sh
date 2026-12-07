#!/bin/bash
# The only command GitHub's deploy key can run on the server. Installed once, outside the repository, as
# /root/kauli-ci/gate.sh, and named in that key's line in /root/.ssh/authorized_keys:
#
#   restrict,command="/root/kauli-ci/gate.sh" ssh-ed25519 AAAA... kauli-github-deploy
#
# `restrict` turns off terminals and forwarding, and `command=` means whatever the caller asks to run, this runs instead.
# The caller sends one thing: the full id of the commit to deploy. It must already be on GitHub's main branch and must
# follow on from what is live, so the key cannot deploy anything that is not on main or go back in time.
set -euo pipefail

SHA="${SSH_ORIGINAL_COMMAND:-}"
[[ "$SHA" =~ ^[0-9a-f]{40}$ ]] || { echo "Send the full id of the commit to deploy."; exit 2; }

mkdir -p /root/kauli-ci
exec 9>/root/kauli-ci/deploy.lock
flock -w 3600 9 || { echo "Another deploy is still running after an hour; try again later."; exit 3; }

cd /root/kauli
git fetch -q origin main
git merge-base --is-ancestor "$SHA" origin/main || { echo "Commit $SHA is not on GitHub's main branch."; exit 4; }

PREV=$(git rev-parse HEAD)
if git merge-base --is-ancestor "$SHA" "$PREV"; then
  echo "Nothing to do: $SHA is already live (the server is on $PREV)."
  exit 0
fi
git merge-base --is-ancestor "$PREV" "$SHA" || { echo "main does not follow on from what is live ($PREV). Deploy by hand."; exit 5; }

git merge -q --ff-only "$SHA"

# The deploy runs on its own on the server (it keeps the lock), and this only streams its log back to GitHub, so a
# dropped connection or a cancelled GitHub run can never stop a deploy halfway through a switch-over.
RUNLOG="/root/kauli-ci/deploy-${SHA:0:7}.log"; DONE="/root/kauli-ci/deploy-${SHA:0:7}.done"
rm -f "$DONE"; : > "$RUNLOG"
setsid bash -c 'bash /root/kauli/ops/ci_deploy.sh "$1" "$2" > "$3" 2>&1; echo $? > "$4"' _ "$SHA" "$PREV" "$RUNLOG" "$DONE" \
  < /dev/null &
tail -n +1 -f --pid="$!" "$RUNLOG"
cat "$RUNLOG" >> /root/kauli-ci/deploys.log
exit "$(cat "$DONE" 2>/dev/null || echo 1)"
