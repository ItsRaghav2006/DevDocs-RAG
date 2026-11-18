# syntax=docker/dockerfile:1
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install --yes --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

RUN --mount=type=cache,id=devdocs-pip,target=/root/.cache/pip,sharing=locked \
    python -m pip install --index-url https://download.pytorch.org/whl/cpu \
        'torch==2.15.0+cpu'

COPY pyproject.toml ./
RUN --mount=type=cache,id=devdocs-pip,target=/root/.cache/pip,sharing=locked \
    python -c 'import tomllib; from pathlib import Path; config = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8")); deps = config["project"]["dependencies"] + config["build-system"]["requires"]; Path("/tmp/devdocs-requirements.txt").write_text("\n".join(deps) + "\n", encoding="utf-8")' \
    && printf 'torch==2.15.0+cpu\n' > /tmp/devdocs-constraints.txt \
    && python -m pip install --constraint /tmp/devdocs-constraints.txt \
        --requirement /tmp/devdocs-requirements.txt \
    && rm /tmp/devdocs-requirements.txt /tmp/devdocs-constraints.txt

COPY README.md ./
COPY src ./src

RUN python -m pip install --no-deps --no-build-isolation . \
    && python -m pip check

EXPOSE 8000

CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
