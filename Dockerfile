# syntax=docker/dockerfile:1
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY docs/security-remediation-manifest.json /tmp/devdocs-security-manifest.json

RUN apt-get update \
    && apt-get install --yes --no-install-recommends libgomp1 \
    && apt-get install --yes --only-upgrade --no-install-recommends \
        libc-bin libc6 libssl3t64 libzstd1 login.defs openssl \
        openssl-provider-legacy passwd zlib1g \
    && python -c 'import json, subprocess; rows = json.load(open("/tmp/devdocs-security-manifest.json"))["artifacts"]; failures = [row["package"] for row in rows if row["scope"] == "container OS" and subprocess.run(["dpkg", "--compare-versions", subprocess.check_output(["dpkg-query", "-W", "-f=${Version}", row["package"]], text=True).strip(), "ge", row["version"]]).returncode]; assert not failures, failures' \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY constraints/security-linux-py311.txt /tmp/devdocs-security-constraints.txt

RUN --mount=type=cache,id=devdocs-pip,target=/root/.cache/pip,sharing=locked \
    python -m pip install --constraint /tmp/devdocs-security-constraints.txt \
        'pip==26.2' 'setuptools==84.1.0'

RUN --mount=type=cache,id=devdocs-pip,target=/root/.cache/pip,sharing=locked \
    python -m pip install --no-deps --constraint /tmp/devdocs-security-constraints.txt --index-url https://download.pytorch.org/whl/cpu \
        'torch==2.15.0+cpu'

# Resolve Torch's dependencies from PyPI below, not from the CPU wheel index.
COPY pyproject.toml ./
RUN --mount=type=cache,id=devdocs-pip,target=/root/.cache/pip,sharing=locked \
    python -c 'import tomllib; from pathlib import Path; config = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8")); deps = config["project"]["dependencies"] + config["build-system"]["requires"]; Path("/tmp/devdocs-requirements.txt").write_text("\n".join(deps) + "\n", encoding="utf-8")' \
    && printf 'torch==2.15.0+cpu\n' > /tmp/devdocs-constraints.txt \
    && python -m pip install --constraint /tmp/devdocs-constraints.txt \
        --constraint /tmp/devdocs-security-constraints.txt \
        --requirement /tmp/devdocs-requirements.txt \
    && rm /tmp/devdocs-requirements.txt /tmp/devdocs-constraints.txt

COPY README.md ./
COPY src ./src

RUN python -m pip install --no-deps --no-build-isolation . \
    && python -m pip check

EXPOSE 8000

CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
