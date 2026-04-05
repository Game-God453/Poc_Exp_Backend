"""
ITS (Indirect Target Selection / CVE-2024-28956) Attack Service Configuration
"""

import os
from enum import Enum
from typing import Optional

class AttackInstructionType(str, Enum):
    """Supported attack types for ITS injection"""
    LEAK_DUMMY = "leak_dummy"
    LEAK_SHADOW = "leak_shadow"
    # 可扩展其他指令类型

class ProcessorArchitecture(str, Enum):
    """Supported Intel processor architectures"""
    INTEL_10_GEN = "intel_10_gen"
    INTEL_11_GEN = "intel_11_gen"
    # 可扩展其他代

class ITSConfig:
    """ITS Attack Service Configuration"""
    
    # API Server
    API_HOST: str = os.getenv("API_HOST", "0.0.0.0")
    API_PORT: int = int(os.getenv("API_PORT", "3032"))
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "info")
    
    # ITS Attack Parameters
    # 默认指向当前仓库下的 poc/training-solo/pocs/its-exploit 目录
    PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    DEFAULT_ITS_ROOT = PROJECT_ROOT
    ITS_ROOT: str = os.getenv("ITS_ROOT", DEFAULT_ITS_ROOT)
    
    # Run script path (relative to ITS_ROOT)
    DEFAULT_RUN_SCRIPT = os.path.join(ITS_ROOT, "run_its_poc.sh")
    RUN_SCRIPT: str = os.getenv("ITS_RUN_SCRIPT", DEFAULT_RUN_SCRIPT)
    
    # Attack Configuration
    CPU_CORE: int = int(os.getenv("CPU_CORE", "0"))
    PROCESSOR_ARCH: ProcessorArchitecture = ProcessorArchitecture(
        os.getenv("PROCESSOR_ARCH", "intel_11_gen")
    )
    
    # Performance and Optimizations
    TASKSET_ENABLED: bool = os.getenv("TASKSET_ENABLED", "true").lower() == "true"
    SUDO_ENV_VAR: str = os.getenv("ITS_SUDO_ENV_VAR", "ITS_SUDO_PWD")
    SUDO_PASSWORD: Optional[str] = os.getenv(SUDO_ENV_VAR, os.getenv("SUDO_PASSWORD", None))
    
    # Timeout settings (seconds) - avoid hangs
    # Force stop after 1 minute to keep the module compliant and bounded.
    PHASE_TIMEOUT: int = int(os.getenv("PHASE_TIMEOUT", "60"))
    TOTAL_TIMEOUT: int = int(os.getenv("TOTAL_TIMEOUT", "60"))
    
    # Phase definitions for ITS attack
    ITS_PHASES = {
        "environment_build": 1,
        "attack_preparation": 2,
        "poc_execution": 3,
        "report_generation": 4,
    }
    
    # Output patterns for log parsing
    LOG_PATTERNS = {
        "phase_start": r"^### (.*?) ###$",
        "phase_complete": r"^(.*?) time = (\d+\.?\d*) ?s$",
        "result_start": r"^Leaking a dummy secret$",
        "result_end": r"^---$",
        "secret_line": r"^Secret: (.*)$",
        "error_keywords": ["[ERROR]", "Segmentation fault", "core dumped", "Error"],
    }

config = ITSConfig()
