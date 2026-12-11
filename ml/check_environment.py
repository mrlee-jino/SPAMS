"""Check the existing Python environment and the ML workspace."""

from importlib import import_module, metadata
from pathlib import Path
import platform
import sys

ROOT = Path(__file__).resolve().parent
DEPENDENCIES = {
    "numpy": "numpy", "pandas": "pandas", "scikit-learn": "sklearn",
    "scipy": "scipy", "joblib": "joblib", "librosa": "librosa",
    "soundfile": "soundfile", "matplotlib": "matplotlib", "seaborn": "seaborn",
    "jupyter": "jupyter", "ipykernel": "ipykernel", "supabase": "supabase",
    "python-dotenv": "dotenv", "pytest": "pytest",
}
DIRECTORIES = (
    "config", "data/raw", "data/synthetic", "data/processed", "features",
    "training", "evaluation", "inference", "models/synthetic", "models/actual",
    "reports/synthetic", "reports/actual", "notebooks", "tests",
)


def main():
    print(f"Python {platform.python_version()} | {sys.executable}", flush=True)
    python_ok = sys.version_info >= (3, 11)
    active = sys.prefix != sys.base_prefix
    print(f"{'OK' if python_ok else 'FAIL'} Python 3.11 or later")
    print(f"{'OK' if active else 'FAIL'} virtual environment | {sys.prefix}", flush=True)
    checks = [python_ok, active]
    for distribution, module in DEPENDENCIES.items():
        try:
            installed = metadata.version(distribution)
            import_module(module)
        except metadata.PackageNotFoundError:
            print(f"FAIL {distribution} is missing", flush=True)
            checks.append(False)
        except Exception as error:
            print(f"FAIL {distribution} {installed} import: {type(error).__name__}: {error}", flush=True)
            checks.append(False)
        else:
            print(f"OK {distribution} {installed}", flush=True)
    for directory in DIRECTORIES:
        exists = (ROOT / directory).is_dir()
        checks.append(exists)
        print(f"{'OK' if exists else 'FAIL'} ml/{directory}")
    passed = all(checks)
    print("Environment verified." if passed else "Environment verification failed.")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
