from rehax.capture.base import run_capture_from_cli
from .server import LaptopServer
run_capture_from_cli(LaptopServer, default_id="laptop-01", default_fps=15)
