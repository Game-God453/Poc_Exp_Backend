"""
BPI (Branch Privilege Injection / CVE-2024-45332) Attack Service Configuration
"""

import os
from enum import Enum
from typing import Optional

class AttackInstructionType(str, Enum):
    """Supported branch instruction types for BPI injection"""
    JUMP = "jump"
    CALL = "call"
    RET = "ret"

class ProcessorArchitecture(str, Enum):
    """Supported Intel processor architectures"""
    TIGERLAKE = "tigerlake"
    SKYLAKE = "skylake"
    ICELAKE = "icelake"

class BPIConfig:
    """BPI Attack Service Configuration"""
    
    # API Server
    API_HOST: str = os.getenv("API_HOST", "0.0.0.0")
    API_PORT: int = int(os.getenv("API_PORT", "3031"))  # VMScape用3030，BPI用3031
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "info")
    
    # BPI Attack Parameters
    # 默认指向当前仓库下的 bprc/experiments 目录（你当前的实际路径）
    PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    DEFAULT_EXPERIMENTS_ROOT = os.path.join(PROJECT_ROOT, "poc", "bprc", "experiments")
    EXPERIMENTS_ROOT: str = os.getenv("BPI_ROOT", DEFAULT_EXPERIMENTS_ROOT)

    # If you want /attack/start to run a wrapper script (e.g. run_bpi_poc.sh), set this.
    # Default is the PoC binary under EXPERIMENTS_ROOT.
    DEFAULT_ATTACK_SCRIPT = os.path.join(PROJECT_ROOT, "run_bpi_poc.sh")
    ATTACK_SCRIPT: str = os.getenv("BPI_ATTACK_SCRIPT", DEFAULT_ATTACK_SCRIPT)

    # Default PoC binary (used when ATTACK_SCRIPT does not exist).
    ATTACK_PROG_PATH: str = os.getenv("BPI_ATTACK_PROG", "exp-leak-supervisor/main")
    KMOD_PATH: str = os.getenv("BPI_KMOD", "uarch-research-fw/kmod_ap/ap.ko")
    
    # Attack Configuration
    CPU_CORE: int = int(os.getenv("CPU_CORE", "0"))
    PROCESSOR_ARCH: ProcessorArchitecture = ProcessorArchitecture(
        os.getenv("PROCESSOR_ARCH", "tigerlake")
    )
    
    # Performance and Optimizations  
    TASKSET_ENABLED: bool = os.getenv("TASKSET_ENABLED", "true").lower() == "true"
    SUDO_PASSWORD: Optional[str] = os.getenv("SUDO_PASSWORD", None)
    
    # Timeout settings (seconds)
    PHASE_TIMEOUT: int = int(os.getenv("PHASE_TIMEOUT", "300"))
    TOTAL_TIMEOUT: int = int(os.getenv("TOTAL_TIMEOUT", "3600"))
    
    # Phase definitions for BPI attack (对齐 MODULE_INTEGRATION 要求)
    # 第一阶段必须为 `environment_build`，最后阶段为 `report_generation`。
    BPI_PHASES = {
        "environment_build": 0,
        "training": 1,
        "race_condition": 2,
        "injection": 3,
        "detection": 4,
        "quantification": 5,
        "report_generation": 6,
    }
    
    # Output patterns for log parsing (对齐VMScape的解析逻辑)
    LOG_PATTERNS = {
        "phase_start": r"^### (.+?) ###$",  # VMScape用这个模式
        "phase_complete": r"^(.+) time = (\d+\.?\d*) ?s$",  # VMScape用这个模式
        "result_start": r"^### RESULTS START ###$",
        "result_end": r"^### RESULTS END ###$",
        "result_key": r"^(\S+) = (.+)$",
        "error_keywords": ["[ERROR]", "Segmentation fault", "core dumped", "Error"],  # 对齐VMScape的错误检测
    }

config = BPIConfig()
