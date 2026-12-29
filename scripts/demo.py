"""Run the whole flow on the sample data, end to end."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from prompt_rubric_scorer.cli import main

if __name__ == "__main__":
    for argv in (
        ["validate"],
        ["score", "--no-fail"],
        ["agreement", "--no-fail"],
        ["disagreements"],
    ):
        print(f"$ prompt-rubric-scorer {' '.join(argv)}\n")
        main(argv)
        print()
