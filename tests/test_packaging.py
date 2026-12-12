"""The installed package must contain every file the app uses, not just the Python modules.

Tests normally run against the source folder, where every file exists, so a file missing from
the package only shows up after deployment. This builds the real wheel and compares.
"""

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src" / "liftlog"


def source_files() -> set[str]:
    return {
        path.relative_to(SOURCE).as_posix()
        for path in SOURCE.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
    }


@pytest.fixture(scope="module")
def wheel_files(tmp_path_factory) -> set[str]:
    # Build from a short temporary copy: the build folder stays out of the repo, and deep
    # paths stay within Windows' path length limit.
    work = tmp_path_factory.mktemp("pkg")
    shutil.copytree(SOURCE, work / "src" / "liftlog", ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("pyproject.toml", "README.md"):
        shutil.copy(ROOT / name, work / name)
    result = subprocess.run(  # noqa: S603 - fixed arguments
        [sys.executable, "-m", "pip", "wheel", "--no-deps", "--no-build-isolation", "-q",
         "-w", str(work / "dist"), str(work)],
        capture_output=True, text=True, check=False,
    )  # fmt: skip
    if result.returncode != 0:
        pytest.fail(f"Building the wheel failed:\n{result.stdout}\n{result.stderr}")
    (wheel,) = (work / "dist").glob("liftlog-*.whl")
    with zipfile.ZipFile(wheel) as archive:
        return {
            name.removeprefix("liftlog/")
            for name in archive.namelist()
            if name.startswith("liftlog/")
        }


def test_wheel_contains_every_source_file(wheel_files):
    missing = sorted(source_files() - wheel_files)
    assert not missing, f"Left out of the installed package: {missing}"


def test_wheel_contains_the_nested_templates(wheel_files):
    assert {"templates/auth/signup.html", "templates/workouts/calendar.html"} <= wheel_files
