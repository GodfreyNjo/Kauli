#!/bin/bash
# The automatic deploy, run on the server by ops/ci_deploy_gate.sh after GitHub's checks pass on main.
# The same steps as a deploy by hand (engineering guide, Deploying), in the order that keeps the site up longest:
#   1. build the new image while the old version keeps serving,
#   2. wait until no order is queued or processing (up to 30 minutes),
#   3. back up the database and check the copy,
#   4. switch over with ops/deploy.sh and check the home page answers,
#   5. if anything fails, put the code and the image back to what was live, so the site stays on the last good version.
# Usage: ci_deploy.sh <commit-to-deploy> <commit-that-was-live>
set -uo pipefail

SHA="$1"; PREV="$2"; SHORT="${SHA:0:7}"
cd /root/kauli
LOG="/root/kauli-ci/build-$SHORT.log"
switched=0

say() { echo "[$(date -u +%H:%M:%S)] $*"; }
give_up() {
  say "DEPLOY FAILED: $1"
  git reset -q --hard "$PREV"
  if [ "$switched" = 1 ] && docker image inspect kauli:previous >/dev/null 2>&1; then
    say "Putting the previous version back"
    docker tag kauli:previous kauli:latest
    bash ops/deploy.sh >/dev/null 2>&1 || say "The previous version did not start either: deploy by hand now."
  fi
  say "The server is back on $PREV."
  exit 1
}

say "Deploying $SHA (live was $PREV)"
git log --oneline "$PREV..$SHA" | head -20

say "Building (the live site keeps running)"
if ! docker build -t "kauli:$SHORT" . >"$LOG" 2>&1; then
  tail -30 "$LOG"
  give_up "the build failed (log on the server: $LOG)"
fi

say "Waiting until no order is running"
busy=1
for _ in $(seq 1 60); do
  busy=$(docker exec -i kauli python - busy < ops/ci_db.py 2>/dev/null || echo "?")
  [ "$busy" = "0" ] && break
  say "  $busy order(s) still running, checking again in 30 seconds"
  sleep 30
done
[ "$busy" = "0" ] || give_up "orders were still running after 30 minutes; re-run the deploy from GitHub later"

say "Backing up the database"
check=$(docker exec -i kauli python - backup "backup_pre_ci_$SHORT.db" < ops/ci_db.py 2>&1)
[ "$check" = "ok" ] || give_up "the database backup failed its check: $check"

say "Switching over"
docker image inspect kauli:latest >/dev/null 2>&1 && docker tag kauli:latest kauli:previous
docker tag "kauli:$SHORT" kauli:latest
switched=1
bash ops/deploy.sh || give_up "the new version did not start"

code=$(curl -s -o /dev/null -w "%{http_code}" --max-time 15 http://127.0.0.1:8000/)
[ "$code" = "200" ] || give_up "the home page answered $code, not 200"

say "Tidying up: keeping the last 10 automatic backups and the last 3 images"
ls -1t webapp/data/backup_pre_ci_*.db 2>/dev/null | tail -n +11 | xargs -r rm -f
docker images kauli --format '{{.Tag}}' | grep -E '^[0-9a-f]{7}$' | tail -n +4 | xargs -r -I{} docker rmi "kauli:{}" >/dev/null 2>&1
docker image prune -f >/dev/null 2>&1

say "LIVE: $SHA"
