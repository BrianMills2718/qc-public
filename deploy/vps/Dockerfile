# Full Qualitative Analysis workbench for Brian's personal netcup VPS.
#
# Serves `start_server.py` (the /workspace surface with live analysis and
# durable projects) on port 8014 behind the Cloudflare tunnel. Unlike the
# Cloudflare Container image, this one keeps its projects on a host volume, so
# a restart does not lose them.
#
# Build context (assembled by personal-vps `apps/qual/deploy.sh`):
#   app/         this repository at the deployed commit (git archive)
#   llm_client/  a git clone of BrianMills2718/llm_client at the pinned revision
#                (the VPS has no GitHub credentials, so it cannot fetch it)
FROM python:3.12-slim-bookworm

RUN apt-get update \
    && apt-get install -y --no-install-recommends git sqlite3 ca-certificates \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --uid 10001 --create-home --shell /usr/sbin/nologin app

# Exact tested dependency set. requirements.txt carries `>=` ranges, which
# would let an unrelated upstream release change what this image runs; the lock
# is what actually gets installed. Regenerate with deploy/vps/refresh-lock.sh.
COPY app/deploy/vps/requirements.lock /opt/requirements.lock
RUN pip install --no-cache-dir -r /opt/requirements.lock

# Shared LLM client at its pinned revision, installed from the staged clone.
# Root owns the files while the service runs as `app`, so git needs to be told
# the checkout is safe or it refuses to report HEAD.
COPY llm_client /opt/llm_client
RUN pip install --no-cache-dir -e /opt/llm_client --no-deps \
    && git config --system --add safe.directory /opt/llm_client

COPY app /opt/app
WORKDIR /opt/app
RUN install -d -o app -g app /data

ARG BUILD_COMMIT=unknown
ARG LLM_CLIENT_REVISION
RUN test -n "${LLM_CLIENT_REVISION}" \
    && test "$(git -C /opt/llm_client rev-parse HEAD)" = "${LLM_CLIENT_REVISION}"

ENV QC_BUILD_COMMIT=${BUILD_COMMIT} \
    LLM_CLIENT_REVISION=${LLM_CLIENT_REVISION} \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/opt/app \
    SERVER_HOST=0.0.0.0 \
    SERVER_PORT=8014 \
    ENABLE_DOCS=false \
    QC_PROJECTS_DIR=/data/projects \
    QC_WORKSPACE_SPEND_DIR=/data/spend_controls \
    QC_OPEN_SCIENCE_DEMO_DIR=/data/comparison \
    LLM_CLIENT_DATA_ROOT=/data/llm_client/logs \
    LLM_CLIENT_DB_PATH=/data/llm_client/llm_observability.db \
    LLM_OBSERVABILITY_DB=/data/llm_client/llm_observability.db \
    LLM_CLIENT_PROJECT=qualitative_coding \
    HOME=/home/app

USER app
EXPOSE 8014
HEALTHCHECK --interval=60s --timeout=10s --start-period=60s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8014/health', timeout=8)"
CMD ["python", "start_server.py"]
