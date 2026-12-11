# Deploying

**A push to `main` deploys.** Once GitHub's checks pass on `main`, the live site is updated by itself, whether the
change was edited on github.com, merged from a pull request or pushed from any code editor. So only push to `main`
what is ready for customers; work in progress goes on a branch and a pull request (the checks run there too, and
nothing deploys until it is merged).

## The automatic deploy

1. You push to `main` (or merge a pull request into it).
2. GitHub runs the `checks` job: the quality gate and the whole test suite (about 12 minutes). If it fails, nothing
   deploys; fix it and push again.
3. The `deploy` job connects to the server with a key that can do one thing only: start a deploy of a commit that is
   already on `main` and follows on from what is live (`ops/ci_deploy_gate.sh`, installed as `/root/kauli-ci/gate.sh`).
4. The server (`ops/ci_deploy.sh`) builds the new image while the old one keeps serving, waits until no order is
   queued or processing (up to 30 minutes), backs up the database (`backup_pre_ci_<commit>.db`, the last 10 kept),
   switches over and checks the home page. If any step fails it puts the previous version back by itself.
5. Watch it under **Actions** on GitHub; the deploy step prints each stage. The server keeps the full log in
   `/root/kauli-ci/deploys.log`, and `git -C /root/kauli log --oneline -1` on the server shows the commit that is live.

To re-run a deploy that waited too long for running orders, open the run on GitHub and choose **Re-run jobs**.
A pushed commit that only changes documentation still deploys; that is harmless.

### The three deploy secrets (repository Settings, Secrets and variables, Actions)

- `KAULI_DEPLOY_HOST`: the server address.
- `KAULI_DEPLOY_KNOWN_HOSTS`: the server's SSH host key line, so GitHub cannot be pointed at another machine.
- `KAULI_DEPLOY_SSH_KEY`: the private half of the deploy-only key. Its public half is in the server's
  `authorized_keys` as `restrict,command="/root/kauli-ci/gate.sh" ... kauli-github-deploy`. To revoke it, delete that
  line on the server and the secret on GitHub.

Until all three are set the deploy job only prints a warning.

## Deploying from your own computer (fast)

GitHub runs the whole test suite before it deploys, which takes about ten minutes. To deploy straight away from the
computer you work on, run this from the project folder on `main`, with everything committed:

    bash ops/deploy_from_here.sh

It pushes `main`, runs the quality gate and the tests for the test files that changed, then asks the server to deploy
through the same gate the automatic deploy uses (`/root/kauli-ci/gate.sh`): build while the site keeps running, wait for
running orders, back up the database, switch over, check the home page, and put the last good version back if anything
fails. Add `--no-tests` to skip the tests. GitHub's checks still run the whole suite on the same commit afterwards; its
deploy then finds the commit already live and does nothing. The two share one lock on the server, so they never collide.

It needs WSL with the project's environment and a small settings file in your home folder, `~/.kauli-deploy`, with
`HOST=root@<server address>` and `KEY=<path to the server's ssh key>`. It stays outside the repository, which is public.

## Deploying by hand

Still possible, and needed if `main` was rewritten or the automatic deploy refuses.

### Before

1. `bash scripts/check.sh` passes (quality gate and the whole test suite).
2. The change is reviewed and merged to `main`, and `git log` shows the commits you expect.
3. **If it changes the database** (a new table or column, or a migration that updates rows): take a backup first and check it is sound (step 3 below).
4. Say what is going out, in plain words, and what you will check afterwards.

### Steps

The server builds its own image from a copy of the repository. We send it only the new commits, as a git bundle, so a deploy never depends on GitHub being up. Push the same commits to GitHub afterwards, so `main` and the server agree; otherwise the next automatic deploy refuses (it only deploys a commit that follows on from what is live).

1. Make a bundle of everything since the commit the server is on: `git bundle create k.bundle <server-commit>..HEAD`.
2. Copy it to the server with the deploy key (the key and the server address are in the team's password manager, never in the repository).
3. On the server, **back up the database** with SQLite's own backup call (a plain file copy of a live database can be torn), then check it:

```bash
docker exec kauli python3 -c "
import sqlite3
src = sqlite3.connect('/app/webapp/data/kauli_demo.db'); dst = sqlite3.connect('/app/webapp/data/backup-pre-YYYYMMDD.db'); src.backup(dst)
print(sqlite3.connect('/app/webapp/data/backup-pre-YYYYMMDD.db').execute('pragma integrity_check').fetchone())"
```

4. Bring the commits in: `git pull --ff-only /root/k.bundle HEAD` in the repository directory on the server. (`--ff-only` refuses anything that is not a clean continuation.)
5. Build the image in the background (it takes a few minutes, longer when the Dockerfile changed) and wait for it to report success:
   `nohup sh -c "docker build -t kauli:latest . > /root/kauli-build.log 2>&1; echo exit=\$? > /root/kauli-build.done" &`,
   then wait for `kauli-build.done` to say `exit=0`. A build in the foreground dies with the SSH session.
6. Run `./deploy.sh` in that directory. It restarts the container with the data volume attached, bound to the loopback address only, and prints whether the stored files survived.

## After: check the live site

Do all of these, and say what you saw.

- [ ] The pages you changed load (HTTP 200) and show the change. Add `?cb=123` to skip caches.
- [ ] The home page, sign-in and one service page load.
- [ ] `docker logs kauli --since 3m | grep -ci error` is **0**.
- [ ] The container's port is **not** reachable from outside (`curl http://<server>:8000` must fail).
- [ ] The user and order counts are what they were (nothing was lost).
- [ ] If there was a migration: the rows it should have changed changed, and no others.
- [ ] The Diagnostics page shows no new failure.
- [ ] The malware scanner daemon is up (give it about 20 seconds after the restart):
      `docker exec kauli sh -c 'ls -l /var/run/clamav/clamd.ctl && time clamdscan --no-summary /app/webapp/static/demo-en.wav'`
      should print `OK` in about a second. Without it every upload waits 20 to 30 seconds on the slow scanner.

## Rolling back

The data volume is never touched by a deploy, so rolling back means running the previous code:

1. On the server, put the repository back on the last good commit (`git reset --hard <good-commit>`), rebuild, and run `./deploy.sh`.
2. A migration only adds columns and tables and does not need undoing. If a migration changed **rows** wrongly, restore from the backup you took in step 3, and say so to the owner first.
3. Write down what failed, add the missing test, and fix forward.

## What never to do

- Never edit the live database by hand, or copy it while it is being written.
- Never put a secret in a command that is saved in shell history or in a message.
- Never touch other applications' containers on the shared server.
- Never skip the checks because the change is "small".
