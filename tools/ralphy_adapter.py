"""
Lightweight adapter to integrate an external automation agent named 'Ralphy'.

This module provides a permissive, optional interface so the project can
call Ralphy when available. It intentionally never raises if Ralphy is
not present; callers should check `is_enabled()` before relying on results.

Environment variables:
 - RALPHY_ENABLED=1   -> allow attempts to invoke Ralphy
 - RALPHY_CMD         -> command to invoke (default: 'ralphy')
 - RALPHY_URL         -> optional HTTP endpoint (not implemented by default)

The adapter favors a local CLI if present. It is safe to include in CI
or local runs even when Ralphy is absent.
"""

import logging
import os
import shutil
import subprocess
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)


def is_enabled() -> bool:
    return os.environ.get("RALPHY_ENABLED", "") in ("1", "true", "True")


def _find_cmd():
    cmd = os.environ.get("RALPHY_CMD", "ralphy")
    path = shutil.which(cmd)
    return path


def run_task(
    task_name: str, args: Optional[list] = None, timeout: int = 30
) -> Dict[str, Any]:
    """Run a named task via Ralphy CLI if available.

    Returns a dict with keys:
        enabled(bool), executed(bool), returncode(int|None), stdout, stderr
    """
    res: Dict[str, Any] = {
        "enabled": False,
        "executed": False,
        "returncode": None,
        "stdout": "",
        "stderr": "",
    }

    if not is_enabled():
        logger.debug("Ralphy disabled via env")
        return res

    cmd_path = _find_cmd()
    if not cmd_path:
        logger.debug("Ralphy CLI not found on PATH")
        return res

    res["enabled"] = True
    cmd = [cmd_path, task_name]
    if args:
        cmd += list(args)

    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        res["executed"] = True
        res["returncode"] = p.returncode
        res["stdout"] = p.stdout
        res["stderr"] = p.stderr
        logger.info("Ralphy executed %s rc=%s", task_name, p.returncode)
    except Exception as e:
        res["stderr"] = str(e)
        logger.exception("Error invoking Ralphy")

    return res


if __name__ == "__main__":
    import sys

    logging.basicConfig(level=logging.DEBUG)
    if len(sys.argv) > 1:
        print(run_task(sys.argv[1]))
    else:
        print({"enabled": is_enabled(), "cmd": _find_cmd()})
