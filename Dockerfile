# Coach Log server for Azure Container Apps (or any container host).
#
#   docker build -t coach-log .
#   docker run -p 8130:8130 -v "$PWD/data/real:/app/data/real" \
#     -e COACH_LOG_AUTH=azure -e COACH_LOG_ALLOWED_USERS=you@example.com coach-log
#
# It listens on 0.0.0.0, so server.py refuses to start unless COACH_LOG_AUTH=azure says that Azure's
# built-in sign-in sits in front (Container Apps → Authentication). Data lives in a mounted volume at
# /app/data/real (Azure Files); keys come from Container Apps secrets as environment variables, or from
# /app/data/real/.secrets/env.local, which the sync page writes when a Claude key is pasted.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    COACH_LOG_ENV_FILE=/app/data/real/.secrets/env.local

WORKDIR /app
COPY requirements-server.txt .
RUN pip install --no-cache-dir -r requirements-server.txt

COPY build.py context_report.py safecalc.py rules.json sync.py server.py notify_line.py ai.py envfile.py ./
COPY scripts/add_snapshot.py scripts/
COPY site/ site/
# the synthetic demo, so the online copy can switch to it like the local one; real data is mounted at run time
COPY data/demo/ data/demo/
RUN python build.py --dataset demo >/dev/null

RUN mkdir -p data/real \
    && useradd --create-home --uid 1000 coach \
    && chown -R coach /app
USER coach

EXPOSE 8130
CMD ["python", "server.py", "--host", "0.0.0.0", "--port", "8130"]
