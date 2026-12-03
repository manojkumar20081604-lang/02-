from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass

try:
    import psutil
except ImportError:
    psutil = None


@dataclass(frozen=True)
class GpuMetrics:
    name: str
    utilization: int | None
    memory_used_mb: int | None
    memory_total_mb: int | None


@dataclass(frozen=True)
class SystemMetrics:
    cpu: int
    memory: int
    memory_used_gb: float
    memory_total_gb: float
    gpu: GpuMetrics | None = None


def parse_gpu_line(line: str) -> GpuMetrics | None:
    parts = [part.strip() for part in line.strip().split(",", 3)]
    if len(parts) != 4 or not parts[0]:
        return None
    try:
        utilization = int(parts[1])
        used = int(parts[2])
        total = int(parts[3])
    except ValueError:
        return None
    return GpuMetrics(
        name=parts[0],
        utilization=max(0, min(100, utilization)),
        memory_used_mb=max(0, used),
        memory_total_mb=max(0, total),
    )


def read_gpu() -> GpuMetrics | None:
    executable = shutil.which("nvidia-smi")
    if not executable:
        return None
    try:
        completed = subprocess.run(
            [
                executable,
                "--query-gpu=name,utilization.gpu,memory.used,memory.total",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=2,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if completed.returncode != 0:
        return None
    for line in completed.stdout.splitlines():
        parsed = parse_gpu_line(line)
        if parsed is not None:
            return parsed
    return None


def sample_metrics() -> SystemMetrics:
    if psutil is None:
        raise RuntimeError("psutil is not installed; system metrics are unavailable")
    cpu = int(round(psutil.cpu_percent(interval=0.05)))
    memory = psutil.virtual_memory()
    return SystemMetrics(
        cpu=max(0, min(100, cpu)),
        memory=max(0, min(100, int(round(memory.percent)))),
        memory_used_gb=round(memory.used / (1024**3), 1),
        memory_total_gb=round(memory.total / (1024**3), 1),
        gpu=read_gpu(),
    )
