from rehax.capture.base import run_capture_from_cli
from .server import ImuBandServer
run_capture_from_cli(ImuBandServer, default_id="imu-right-arm", default_fps=60)
