"""One folder per sensor. Each is an independent process:

    python -m rehax.sensors.kinect        real Kinect V2 (pykinect2)
    python -m rehax.sensors.webcam        real RGB webcam (MediaPipe) - camera ON
    python -m rehax.sensors.laptop        real laptop webcam (MediaPipe)
    python -m rehax.sensors.insta360      real Insta360 as a camera (MediaPipe)
    python -m rehax.sensors.imu           IMU bands (real driver: your hardware)
    python -m rehax.sensors.simulator     synthetic data for testing (no hardware)

Real sensors publish nothing when no body is detected, so 'no input' means no
motion and no coordinates downstream. Only the simulator invents data.
"""
