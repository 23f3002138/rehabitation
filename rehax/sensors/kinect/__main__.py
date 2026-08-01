from rehax.capture.base import run_capture_from_cli
from .server import KinectServer
run_capture_from_cli(KinectServer, default_id="kinect-01", default_fps=30)
