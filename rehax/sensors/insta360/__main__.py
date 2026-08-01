from rehax.capture.base import run_capture_from_cli
from .server import Insta360Server
run_capture_from_cli(Insta360Server, default_id="insta360-01", default_fps=30)
