from rehax.capture.base import run_capture_from_cli
from .server import WebcamServer
run_capture_from_cli(WebcamServer, default_id="webcam-01", default_fps=30)
