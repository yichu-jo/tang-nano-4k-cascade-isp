"""Utilities for compiling and running Icarus Verilog simulations."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Iterable, Mapping, Sequence

REPO_ROOT = Path(__file__).resolve().parent.parent
RTL_ROOT = REPO_ROOT / "prj" / "m3_camera" / "src"
SIM_DIR = Path(__file__).resolve().parent
BUILD_DIR = SIM_DIR / "build"
OUT_DIR = SIM_DIR / "out"


def _find_tool(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    local_app = os.environ.get("LOCALAPPDATA", "")
    candidates = [
        Path(local_app) / "iverilog" / "bin" / f"{name}.exe" if local_app else Path("nonexistent"),
        Path(r"C:\iverilog\bin") / f"{name}.exe",
        Path(r"D:\iverilog\bin") / f"{name}.exe",
        Path(r"C:\Program Files\iverilog\bin") / f"{name}.exe",
    ]
    for cand in candidates:
        if cand.is_file():
            return str(cand)
    raise FileNotFoundError(
        f"Cannot locate '{name}' in PATH or standard install directories."
    )


def ensure_dirs() -> None:
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)


def run_sim(
    name: str,
    sources: Sequence[Path | str],
    plusargs: Iterable[str] = (),
    defines: Mapping[str, str] | None = None,
    timeout: int = 60,
) -> str:
    """Compile Verilog sources with iverilog and execute with vvp."""
    ensure_dirs()
    iverilog = _find_tool("iverilog")
    vvp = _find_tool("vvp")

    vvp_path = BUILD_DIR / f"{name}.vvp"
    cmd_compile = [iverilog, "-g2012", "-Wall", "-o", str(vvp_path)]
    if defines:
        for k, v in defines.items():
            cmd_compile.append(f"-D{k}={v}")
    for src in sources:
        cmd_compile.append(str(src))

    res_c = subprocess.run(
        cmd_compile,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if res_c.returncode != 0:
        raise RuntimeError(
            f"iverilog failed for {name}:\nSTDOUT:\n{res_c.stdout}\nSTDERR:\n{res_c.stderr}"
        )

    cmd_run = [vvp, str(vvp_path), *plusargs]
    res_r = subprocess.run(
        cmd_run,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if res_r.returncode != 0:
        raise RuntimeError(
            f"vvp failed for {name} (rc={res_r.returncode}):\n"
            f"STDOUT:\n{res_r.stdout}\nSTDERR:\n{res_r.stderr}"
        )
    if "FAIL" in res_r.stdout or "ERROR" in res_r.stdout:
        raise AssertionError(
            f"Simulation {name} reported failure:\n{res_r.stdout}\n{res_r.stderr}"
        )
    return res_r.stdout
