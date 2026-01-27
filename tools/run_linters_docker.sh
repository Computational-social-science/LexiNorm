#!/usr/bin/env bash
set -euo pipefail

# Run code linters/formatters inside a disposable Python 3.10 container to avoid
# host Python incompatibilities (e.g., black on Python 3.14).

IMG=python:3.10-slim
WORKDIR=/workspace

echo "Running linters in container ${IMG}..."
docker run --rm -v "$(pwd)":${WORKDIR} -w ${WORKDIR} ${IMG} \
  /bin/sh -lc "python -m pip install --upgrade pip >/dev/null && \
    pip install black==23.3.0 isort==5.12.0 flake8==6.1.0 mypy==1.6.0 >/dev/null && \
    black src tests && isort src tests && flake8 src tests && mypy src --ignore-missing-imports"

echo "Linters completed in container."
