"""
GhostRace Attack Service Configuration
"""

import os
from enum import Enum
from typing import Optional


class ProcessorArchitecture(str, Enum):
    TIGERLAKE = "tigerlake"
    SKYLAKE = "skylake"
    ICELAKE = "icelake"


class GhostRaceConfig:
    API_HOST: str = os.getenv("API_HOST", "0.0.0.0")
    API_PORT: int = int(os.getenv("API_PORT", "3033"))  # GhostRace uses 3033
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "info")

    PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    DEFAULT_EXPERIMENTS_ROOT = os.path.join(PROJECT_ROOT, "poc", "ghostrace", "src_poc")
    EXPERIMENTS_ROOT: str = os.getenv("GHOSTRACE_ROOT", DEFAULT_EXPERIMENTS_ROOT)

    DEFAULT_ATTACK_SCRIPT = os.path.join(PROJECT_ROOT, "run_ghostrace_poc.sh")
    ATTACK_SCRIPT: str = os.getenv("GHOSTRACE_ATTACK_SCRIPT", DEFAULT_ATTACK_SCRIPT)

    ATTACK_PROG_PATH: str = os.getenv("GHOSTRACE_ATTACK_PROG", "src")

    CPU_CORE: int = int(os.getenv("CPU_CORE", "0"))
    PROCESSOR_ARCH: ProcessorArchitecture = ProcessorArchitecture(
        os.getenv("PROCESSOR_ARCH", "tigerlake")
    )

    TASKSET_ENABLED: bool = os.getenv("TASKSET_ENABLED", "true").lower() == "true"

    PHASE_TIMEOUT: int = int(os.getenv("PHASE_TIMEOUT", "300"))
    TOTAL_TIMEOUT: int = int(os.getenv("TOTAL_TIMEOUT", "3600"))

    GHOSTRACE_PHASES = {
        "environment_build": 0,
        "training": 1,
        "race_condition": 2,
        "injection": 3,
        "detection": 4,
        "quantification": 5,
        "report_generation": 6,
    }

    LOG_PATTERNS = {
        "phase_start": r"^### (.+?) ###$",
        "phase_complete": r"^(.+) time = (\d+\.?\d*) ?s$",
        "result_start": r"^### RESULTS START ###$",
        "result_end": r"^### RESULTS END ###$",
        "result_key": r"^(\S+) = (.+)$",
        "error_keywords": ["[ERROR]", "Segmentation fault", "core dumped", "Error"],
    }


config = GhostRaceConfig()
