# Kauli - single-container deployment. Matches the real architecture the
# app already has (webapp/worker.py is explicit: one background job at a
# time, no task queue "yet") - this image is meant to run as ONE instance,
# not behind an autoscaler. See docs/deploy-runway.md (or the "Kauli
# Launch Runway" artifact) for why that's a deliberate choice, not a
# limitation of this Dockerfile.
#
# Build:  docker build -t kauli:latest .
# Run:    the VM's own ./deploy.sh (see /root/kauli/deploy.sh) - NOT a
#         hand-typed `docker run`. A real incident (2026-09-18): a
#         redeploy that dropped the volume-mount flag silently wiped
#         every blog cover image, avatar, and order upload written since
#         that container started - no error, no warning, just gone the
#         moment the old container was removed. deploy.sh always includes
#         the mount and self-checks that real files (blog covers,
#         avatars) survived the redeploy before declaring success. If
#         deploy.sh doesn't exist yet on a fresh box, the command it
#         should contain is:
#           docker run -d --name kauli --network kauli_net \
#             --restart unless-stopped -p 8000:8000 \
#             -v /root/kauli/webapp/data:/app/webapp/data \
#             --env-file /root/kauli/.env kauli:latest
#
# webapp/data/ is a VOLUME, not baked into the image - it holds the
# SQLite db, client uploads, and every order's generated output. Losing
# that volume without a backup means losing every real order on the box;
# see the launch runway doc's "automate backups" step before this ever
# runs with real client data.
#
# --network kauli_net (a user-defined bridge - `docker network create
# kauli_net`, once) is required, not optional, from 2026-09-17 on: YouTube
# import needs the separate `bgutil-provider` sidecar container (see
# webapp/app.py's YT_DLP_EXTRACTOR_ARGS) reachable by its container name,
# which only resolves via Docker's embedded DNS on a user-defined network -
# the default `bridge` network doesn't do container-name DNS at all. Run
# that sidecar on the same network:
#   docker run -d --init --network kauli_net --restart unless-stopped \
#     --name bgutil-provider brainicism/bgutil-ytdlp-pot-provider

FROM python:3.12-slim AS base

# ffmpeg: used throughout kauli/mixer.py (time-stretch, gap-audio
# extraction, video muxing) - not optional, most of the pipeline shells
# out to it directly. curl: fetches the Piper voice models below.
# build-essential: sentencepiece/some transformers deps need to compile.
# clamav: the real malware scanner webapp/upload_security.py's
# scan_for_malware() has been coded against since the upload-security
# work, but was never actually installed anywhere - confirmed live, it
# was silently running in the documented fail-open "not scanned" mode
# this whole time. clamav-daemon (clamd + clamdscan) is added in its own
# layer further down: the 29s clamscan wait turned out to matter a lot
# to people uploading from a phone.
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg curl build-essential clamav \
    && rm -rf /var/lib/apt/lists/*

# Real virus definitions, downloaded at build time so the image boots
# with a working database from the first request - not left for a slow/
# flaky first-run download to block (or silently skip) the very first
# real upload. The Debian clamav package ships freshclam.conf with a
# literal "Example" line specifically so it refuses to run until a human
# has reviewed the config - real, well-known gotcha, not this project's
# quirk; stripping it is the standard fix, not a security shortcut, the
# rest of the shipped config (official ClamAV mirror) is fine as-is.
# `|| true` on freshclam itself: a build-time network hiccup shouldn't
# fail the whole image build over a scanner database - the entrypoint
# below refreshes it again at every real container start anyway, so an
# image that shipped with a stale (or even day-zero-empty) database
# self-heals on the next deploy or restart, both of which happen often
# in this project's real deploy cadence.
RUN sed -i '/^Example/d' /etc/clamav/freshclam.conf && (freshclam --quiet || true)

WORKDIR /app

# CPU-only torch, installed BEFORE the rest of requirements.txt and
# pinned to the CPU wheel index - see requirements.txt's own comment on
# this exact trap: a plain `pip install torch` (or letting coqui-tts pull
# it in as a transitive dep) grabs multi-GB CUDA libraries this box will
# never use, and torchcodec crashes at import time looking for
# libnvrtc.so on a machine with no GPU. Version pin matches what's
# actually been tested against this codebase this session (torch 2.13).
RUN pip install --no-cache-dir torch==2.13.0 torchaudio torchcodec \
    --index-url https://download.pytorch.org/whl/cpu

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# XTTS voice cloning (--tts xtts) - commented out of requirements.txt
# because its install order matters (see that file's own comment); torch
# is already CPU-only above, so this is safe to add now. CPML license
# requires COQUI_TOS_AGREED=1 for any non-interactive run, including
# every request this container ever serves - set for real, not just at
# build time, since XTTSCloneTTS._load() runs inside the running app.
ENV COQUI_TOS_AGREED=1
RUN pip install --no-cache-dir coqui-tts>=0.27.5

# Real Piper voice models - gitignored (data/voices/ - see .gitignore),
# so they don't exist anywhere except this build step. All 5 the voice
# picker in Ereri actually offers (webapp/app.py's piper_voices dict
# filters to whichever of these exist on disk) - baking them into the
# image trades ~370MB of image size for never needing a first-request
# download stall or a separate startup script. KAULI_PIPER_VOICE (.env)
# must point at one of these - en_GB-alba-medium.onnx is the project's
# own default.
RUN mkdir -p data/voices && cd data/voices && \
    curl -LO https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_GB/alba/medium/en_GB-alba-medium.onnx && \
    curl -LO https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_GB/alba/medium/en_GB-alba-medium.onnx.json && \
    curl -LO https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_GB/alan/medium/en_GB-alan-medium.onnx && \
    curl -LO https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_GB/alan/medium/en_GB-alan-medium.onnx.json && \
    curl -LO https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/amy/medium/en_US-amy-medium.onnx && \
    curl -LO https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/amy/medium/en_US-amy-medium.onnx.json && \
    curl -LO https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/ryan/medium/en_US-ryan-medium.onnx && \
    curl -LO https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/ryan/medium/en_US-ryan-medium.onnx.json && \
    curl -LO https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/high/en_US-lessac-high.onnx && \
    curl -LO https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/high/en_US-lessac-high.onnx.json

# clamd, the always-on scanner (2026-11-19): measured live, clamscan took
# 29s per upload because it loads every signature from disk on each call,
# which made a phone upload feel stuck. clamd keeps the signatures loaded,
# so clamdscan answers in about a second. It is its own layer here (not in
# the apt line above) so adding it doesn't rebuild the torch layers. It
# runs as the kauli user (no User/LocalSocketGroup lines: a non-root
# process can't switch to them), on the socket clamdscan expects, and the
# CMD below starts it. While it loads after a restart, scan_for_malware()
# falls back to clamscan, so no upload goes unscanned. clamdscan is its own
# package in this Debian release (clamav-daemon alone gave a running daemon
# that nothing asked: every scan fell back to clamscan, seen live after k25).
RUN apt-get update && apt-get install -y --no-install-recommends clamav-daemon clamdscan \
    && rm -rf /var/lib/apt/lists/* \
    && sed -i -e '/^User /d' -e '/^LocalSocketGroup /d' -e '/^LocalSocketMode /d' -e '/^Example/d' \
       -e '/^LocalSocket /d' -e '/^Foreground /d' /etc/clamav/clamd.conf \
    && printf 'LocalSocket /var/run/clamav/clamd.ctl\nLocalSocketMode 660\nForeground false\n' \
       >> /etc/clamav/clamd.conf

# setuptools 78.1 has published advisories (pip-audit, 2026-11-19); it is only used to install packages, so
# upgrading it after everything else is installed changes nothing at run time.
RUN pip install --no-cache-dir --upgrade "setuptools>=84.1.0"

# Voice and music separation (webapp/kedapp_separate.py, kauli/providers/separate.py): the open Demucs model, run on
# this server so no customer recording leaves it. Installed without its own dependency list (torch is already here,
# CPU-only, and the rest are small) and with its weights baked in now, so the first dub opened does not wait on a
# download. Its own layer, so changing it does not rebuild the torch layers above. The build fails here, not in
# production, if the model cannot be loaded.
RUN pip install --no-cache-dir --no-deps demucs openunmix julius einops lameenc
ENV TORCH_HOME=/opt/torch KAULI_SEPARATE=on
RUN mkdir -p /opt/torch && python -c "from demucs.pretrained import get_model; get_model('htdemucs')" \
    && chmod -R a+rX /opt/torch

# Real app code - copied last so a code-only change doesn't invalidate
# the (slow, multi-GB) dependency layers above during a rebuild.
COPY kauli/ kauli/
COPY webapp/ webapp/
# Real secrets come from --env-file at `docker run` time (or Secret
# Manager/a mounted file, depending on host) - never baked into the
# image. .env.example itself is excluded from the build context
# (.dockerignore) - it's documentation for a human setting up .env, not
# something the running app reads.

# webapp/data/ holds the SQLite db, uploads, and generated output - a
# volume, not image content (see the run command in this file's own
# header comment). Declaring it here documents that even if you forget
# to mount it, rather than silently writing into the container's
# throwaway layer.
VOLUME ["/app/webapp/data"]

# Runs as root by default (a real gap flagged in a security review) - a
# fixed, non-root UID/GID instead, matching what actually needs write
# access: /app itself (bytecode caches, webapp/data before a volume is
# mounted over it), /var/lib/clamav (freshclam has to write real
# virus-definition updates there on every container start, not just at
# build time), and a real home directory (see -m below - a gap this list
# originally missed: MT providers that lazily download a HuggingFace model,
# like Helsinki-NLP/opus-mt-swc-en, cache it under $HOME/.cache by default,
# and a non-root user with no real home directory made every one of those
# downloads fail with a PermissionError, dead-lettering the order instead of
# just running slower - a real production incident caught from a live
# dead-lettered job, not a hypothetical). 10001 is arbitrary but fixed -
# chosen so the HOST-side bind mount (/root/kauli/webapp/data on the real
# VM) can be chowned to match it exactly once, rather than a UID that
# changes between builds.
RUN groupadd -g 10001 kauli && useradd -u 10001 -g kauli -m -s /usr/sbin/nologin kauli \
    && mkdir -p /var/log/clamav /var/run/clamav \
    && chown -R kauli:kauli /app /var/lib/clamav /var/log/clamav /var/run/clamav
USER kauli

EXPOSE 8000

# No --reload (that's dev-only, watches the filesystem and restarts on
# every change - real overhead and an unnecessary attack surface in
# production). Single worker: matches worker.py's own "one job at a
# time" design - see this file's header comment on why this image is
# meant to run as exactly one instance, not N behind a load balancer.
#
# freshclam runs again here, in the background (`&`, not blocking
# startup), on every real container start - refreshes the virus
# definitions baked in at build time without making a deploy or restart
# wait on a database download, and self-heals a build that shipped with
# a stale/missing one. `exec` hands PID 1 to uvicorn directly once it
# starts, not the shell - real signal handling (SIGTERM on `docker stop`
# reaches uvicorn itself for a clean shutdown, not a wrapper shell that
# swallows it).
#
# clamd starts in the background too (it loads its signatures, about 20s,
# then serves every scan; see the clamd note above).
CMD ["sh", "-c", "freshclam --quiet >/tmp/freshclam.log 2>&1 & clamd >/tmp/clamd.log 2>&1 & exec uvicorn webapp.app:app --host 0.0.0.0 --port 8000"]
