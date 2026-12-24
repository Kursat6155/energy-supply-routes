"""Setuptools build hook that packages runtime data and route caches."""

from __future__ import annotations

import shutil
from pathlib import Path

from setuptools import setup
from setuptools.command.build_py import build_py as _build_py

ROOT = Path(__file__).resolve().parent
RUNTIME_FILES = (
    "route_cache.json",
    "scenario_route_cache.json",
    "reserves_route_matrix.npz",
)


class build_py(_build_py):
    """Copy raw data and runtime caches into the built package."""

    def run(self) -> None:
        super().run()
        target_root = Path(self.build_lib) / "supplyroutes" / "_data"
        raw_target = target_root / "raw"
        results_target = target_root / "results"
        raw_target.mkdir(parents=True, exist_ok=True)
        results_target.mkdir(parents=True, exist_ok=True)
        for source in sorted((ROOT / "data" / "raw").iterdir()):
            if source.is_file():
                shutil.copy2(source, raw_target / source.name)
        for name in RUNTIME_FILES:
            source = ROOT / "results" / name
            if source.exists():
                shutil.copy2(source, results_target / name)


setup(cmdclass={"build_py": build_py})
