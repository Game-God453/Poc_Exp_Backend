from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys


BACKEND_DIR = Path(__file__).resolve().parent / "meltdown3a-backend"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

spec = spec_from_file_location("meltdown3a_backend_main", BACKEND_DIR / "main.py")
if spec is None or spec.loader is None:
    raise RuntimeError(f"Unable to load backend entry from {BACKEND_DIR / 'main.py'}")

backend_main = module_from_spec(spec)
sys.modules[spec.name] = backend_main
spec.loader.exec_module(backend_main)

app = backend_main.app
