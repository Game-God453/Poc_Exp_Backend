"""
RetBleed Attack Service Configuration
"""

import os
from enum import Enum


class ProcessorArchitecture(str, Enum):
    TIGERLAKE = "tigerlake"
    SKYLAKE = "skylake"
    ICELAKE = "icelake"


class RetBleedConfig:
    API_HOST: str = os.getenv("API_HOST", "0.0.0.0")
    API_PORT: int = int(os.getenv("API_PORT", "3034"))  # RetBleed uses 3034
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "info")

    PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    DEFAULT_EXPERIMENTS_ROOT = os.path.join(PROJECT_ROOT, "poc", "retbleed_intel", "pocs")
    EXPERIMENTS_ROOT: str = os.getenv("RETBLEED_ROOT", DEFAULT_EXPERIMENTS_ROOT)

    DEFAULT_ATTACK_SCRIPT = os.path.join(PROJECT_ROOT, "run_retbleed_poc.sh")
    ATTACK_SCRIPT: str = os.getenv("RETBLEED_ATTACK_SCRIPT", DEFAULT_ATTACK_SCRIPT)

    ATTACK_PROG_PATH: str = os.getenv("RETBLEED_ATTACK_PROG", "src")

    CPU_CORE: int = int(os.getenv("CPU_CORE", "0"))
    PROCESSOR_ARCH: ProcessorArchitecture = ProcessorArchitecture(
        os.getenv("PROCESSOR_ARCH", "tigerlake")
    )

    TASKSET_ENABLED: bool = os.getenv("TASKSET_ENABLED", "true").lower() == "true"

    PHASE_TIMEOUT: int = int(os.getenv("PHASE_TIMEOUT", "300"))
    TOTAL_TIMEOUT: int = int(os.getenv("TOTAL_TIMEOUT", "3600"))

    RETBLEED_PHASES = {
        "initialize": 0,
        "training": 1,
        "rsb_underflow": 2,
        "injection": 3,
        "detection": 4,
        "quantification": 5,
    }

    LOG_PATTERNS = {
        "phase_start": r"^### (.+?) ###$",
        "phase_complete": r"^(.+) time = (\d+\.?\d*) ?s$",
        "result_start": r"^### RESULTS START ###$",
        "result_end": r"^### RESULTS END ###$",
        "result_key": r"^(\S+) = (.+)$",
        "error_keywords": ["[ERROR]", "Segmentation fault", "core dumped", "Error"],
    }


config = RetBleedConfig()
