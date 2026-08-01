from rehax.capture.base import run_capture_from_cli
from .server import SimulatorServer
run_capture_from_cli(SimulatorServer, default_id="sim-01", default_fps=30)
