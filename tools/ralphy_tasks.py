"""Predefined tasks for Ralphy or local invocation.

These tasks are intentionally safe and idempotent. They wrap lint, tests
and dictionary build steps so an external automation agent can call them.
"""

import logging
import subprocess

logger = logging.getLogger(__name__)


def run(cmd, check=True):
    logger.info("RUN: %s", cmd)
    return subprocess.run(cmd, shell=True, check=check)


def task_lint():
    run("pip install flake8 mypy")
    run("flake8 src tests")
    run("mypy src --ignore-missing-imports")


def task_tests():
    run("pip install pytest")
    run("pytest -q")


def task_build_dicts():
    run("python -u src/spelling_checker/sample_data.py")
    run("python -u src/spelling_checker/improve_dictionary.py")


def main():
    import sys

    if len(sys.argv) < 2:
        print("Usage: ralphy_tasks.py <lint|tests|build_dicts|all>")
        return
    cmd = sys.argv[1]
    if cmd == "lint":
        task_lint()
    elif cmd == "tests":
        task_tests()
    elif cmd == "build_dicts":
        task_build_dicts()
    elif cmd == "all":
        task_lint()
        task_build_dicts()
        task_tests()
    else:
        print("Unknown task", cmd)


if __name__ == "__main__":
    main()
