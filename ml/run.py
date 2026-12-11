"""Run SPAMS ML commands from the repository root."""

import argparse
from importlib import import_module
from pathlib import Path
import sys

COMMANDS = {
    "validate": "ml.validate_dataset",
    "train": "ml.training.train_model",
    "evaluate": "ml.evaluation.evaluate_model",
    "predict": "ml.inference.predict",
    "experiment": "ml.experiments.run",
    "experiment-v2": "ml.experiments.v2_development",
    "final-v2": "ml.experiments.v2_final",
    "worker": "ml.worker.run_worker",
}
ROOT = Path(__file__).resolve().parent.parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=(*COMMANDS, "test"))
    parser.add_argument("args", nargs=argparse.REMAINDER)
    options = parser.parse_args()
    # Keep the firmware file code.py behind the Python standard library.
    sys.path.append(str(ROOT))
    if options.command == "test":
        import pytest

        return pytest.main([str(ROOT / "ml" / "tests"), *options.args])
    sys.argv = [options.command, *options.args]
    return import_module(COMMANDS[options.command]).main() or 0


if __name__ == "__main__":
    sys.exit(main())
