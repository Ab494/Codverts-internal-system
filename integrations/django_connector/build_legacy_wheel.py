"""Build the opt-in connector wheel for an isolated Django 4.1.5 pilot."""

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def legacy_metadata(metadata):
    versioned, versions = re.subn(
        r'(?m)^version = "([0-9]+\.[0-9]+\.[0-9]+)"$',
        r'version = "\g<1>+legacy.django415"',
        metadata,
    )
    pinned, dependencies = re.subn(
        r'(?m)^dependencies = \["Django>=5\.2,<7"\]$',
        'dependencies = ["Django==4.1.5"]',
        versioned,
    )
    if (versions, dependencies) != (1, 1):
        raise ValueError("Review the standard package metadata before building a legacy wheel.")
    return pinned


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    source = Path(__file__).resolve().parent
    metadata = legacy_metadata((source / "pyproject.toml").read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="codverts-legacy-wheel-") as directory:
        build = Path(directory)
        (build / "pyproject.toml").write_text(metadata, encoding="utf-8")
        shutil.copytree(source / "src", build / "src", ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
        subprocess.run(
            [sys.executable, "-m", "pip", "wheel", "--no-deps", "--wheel-dir", str(args.output_dir.resolve()), str(build)],
            check=True,
        )


if __name__ == "__main__":
    main()
