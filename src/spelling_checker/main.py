import argparse
import logging
import sys
from pathlib import Path

# Ensure project root is on sys.path so 'src' package imports work
# when executing as a script. project root is two levels up from this file.
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from src.spelling_checker.checker import check_spelling
    from src.spelling_checker.config import get_data_dir
    from src.spelling_checker.intelligent_checker import IntelligentChecker
except Exception as e:
    print(f"Fatal import error: {e}")
    raise

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)


def main():
    parser = argparse.ArgumentParser(description="Spelling Checker CLI")
    parser.add_argument("--mode", choices=["basic", "intelligent"], default="basic")
    args = parser.parse_args()

    data_dir = get_data_dir()
    print(f"Data directory: {data_dir}")
    # Generate sample data if none exists (safe noop if files already exist)
    try:
        from src.spelling_checker.sample_data import generate_all

        print("Ensuring sample data exists...")
        generate_all()
    except Exception:
        pass
    # Try invoking Ralphy (optional automation agent) to run project-level checks
    try:
        from tools.ralphy_adapter import is_enabled, run_task

        if is_enabled():
            print("Invoking Ralphy to run automated checks...")
            res = run_task("run_checks")
            print("Ralphy result:", res)
    except Exception:
        # Ralphy is optional; ignore failures
        pass

    if args.mode == "basic":
        check_spelling()
    else:
        checker = IntelligentChecker()
        # Interactive demo
        while True:
            try:
                text = input("\nEnter text (or blank to quit): ").strip()
            except EOFError:
                break
            if not text:
                break
            checker.correct_text(text)


if __name__ == "__main__":
    main()
