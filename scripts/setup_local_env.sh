#!/usr/bin/env bash
set -euo pipefail

# Local environment setup script
# Creates a venv in .venv, installs minimal requirements and optional dev tools

# Prefer an explicit Python 3.10 binary to avoid tooling incompatibilities (black/mypy)
if command -v python3.10 >/dev/null 2>&1; then
    PYTHON=${PYTHON:-python3.10}
else
    PYTHON=${PYTHON:-python3}
fi

# Use a dedicated venv name to avoid colliding with other tools' venvs
VENV_DIR=.venv_copilot

echo "Using Python: $($PYTHON --version 2>&1)"
echo "Creating virtual environment in ${VENV_DIR}..."
$PYTHON -m venv ${VENV_DIR}
if [ -f "${VENV_DIR}/bin/activate" ]; then
    echo "To activate: source ${VENV_DIR}/bin/activate"
else
    echo "Virtualenv created at ${VENV_DIR}. Activation script not found (unexpected)."
fi

echo "Installing base requirements into ${VENV_DIR}..."
source ${VENV_DIR}/bin/activate
pip install --upgrade pip
pip install -r requirements-base.txt

PY_VER=$(${VENV_DIR}/Scripts/python -c "import sys; print(sys.version_info[:2])")
echo "Virtualenv Python version: ${PY_VER}"
if [[ "${PY_VER}" != "(3, 10)" && "${PY_VER}" != "(3, 11)" ]]; then
    echo "Warning: Recommended Python 3.10 or 3.11 for tooling compatibility. Consider installing python3.10 and re-running with PYTHON=python3.10"
fi

echo "Upgrading pip..."
pip install --upgrade pip

echo "Installing requirements..."
pip install -r requirements.txt

echo "Installing dev/test deps..."
pip install pytest

echo "Environment setup complete. Activate with: source ${VENV_DIR}/bin/activate"

echo "Set RALPHY_ENABLED=0 to disable Ralphy by default. Export RALPHY_ENABLED=1 to enable."
