import numpy as np

def make_vector(p1, p2):
    """Creates a 3D vector from point p1 to point p2 (each is a list or tuple of (x, y, z))."""
    return np.array([p2[0] - p1[0], p2[1] - p1[1], p2[2] - p1[2]])

def get_length(v):
    """Calculates the Euclidean norm of a vector."""
    return np.linalg.norm(v)

def angle_between_vectors(v1, v2):
    """Calculates the angle in degrees between two 3D vectors v1 and v2."""
    norm1 = np.linalg.norm(v1)
    norm2 = np.linalg.norm(v2)
    if norm1 == 0 or norm2 == 0:
        return 0.0
    
    dot_product = np.dot(v1, v2)
    cos_angle = dot_product / (norm1 * norm2)
    # Clamp to avoid floating point precision errors causing NaN in arccos
    cos_angle = np.clip(cos_angle, -1.0, 1.0)
    angle_rad = np.arccos(cos_angle)
    return np.degrees(angle_rad)

def calculate_elbow_angle(shoulder, elbow, wrist):
    """
    Calculates the elbow angle.
    A straight elbow (fully extended) will be 180 degrees.
    A fully bent elbow will be around 30 to 45 degrees.
    """
    # Vector from Elbow to Shoulder
    v_elbow_to_shoulder = make_vector(elbow, shoulder)
    # Vector from Elbow to Wrist
    v_elbow_to_wrist = make_vector(elbow, wrist)
    
    return angle_between_vectors(v_elbow_to_shoulder, v_elbow_to_wrist)

def calculate_shoulder_angle(shoulder, elbow, spine_shoulder, spine_mid):
    """
    Calculates the shoulder angle relative to the torso vertical axis.
    The vertical axis points downward from SpineShoulder to SpineMid.
    The upper arm vector points from Shoulder to Elbow.
    
    At rest (arm down), the angle is 0 degrees.
    When the arm is horizontal (flexion or abduction), the angle is 90 degrees.
    When the arm is fully raised above the head, the angle is 180 degrees.
    """
    # Downward torso vertical vector
    v_torso_down = make_vector(spine_shoulder, spine_mid)
    
    # Upper arm vector (shoulder to elbow)
    v_shoulder_to_elbow = make_vector(shoulder, elbow)
    
    return angle_between_vectors(v_torso_down, v_shoulder_to_elbow)

def calculate_shoulder_flexion_abduction_split(shoulder, elbow, spine_shoulder, spine_mid, shoulder_left, shoulder_right):
    """
    Determines if a shoulder movement is Flexion (forward) or Abduction (sideways).
    Calculates the angle relative to the sagittal plane (Flexion) and frontal plane (Abduction).
    
    Uses torso coordinates:
    - Y-axis (Up): SpineMid -> SpineShoulder
    - X-axis (Right): ShoulderLeft -> ShoulderRight
    - Z-axis (Forward): Cross product of X and Y (perpendicular to torso plane)
    """
    # Torso local axes
    y_axis = make_vector(spine_mid, spine_shoulder)
    y_axis = y_axis / np.linalg.norm(y_axis)
    
    x_axis = make_vector(shoulder_left, shoulder_right)
    x_axis = x_axis / np.linalg.norm(x_axis)
    
    # Z-axis (pointing forward)
    z_axis = np.cross(x_axis, y_axis)
    z_axis = z_axis / np.linalg.norm(z_axis)
    
    # Re-orthogonalize X-axis to ensure coordinate frame is perfectly orthogonal
    x_axis = np.cross(y_axis, z_axis)
    
    # Upper arm vector
    v_arm = make_vector(shoulder, elbow)
    norm_arm = np.linalg.norm(v_arm)
    if norm_arm == 0:
        return 0.0, 0.0
    
    v_arm_normalized = v_arm / norm_arm
    
    # Projects the arm vector onto the frontal plane (X-Y plane) and sagittal plane (Z-Y plane)
    # Projection onto X axis (sideways extension)
    proj_x = np.dot(v_arm_normalized, x_axis)
    # Projection onto Z axis (forward extension)
    proj_z = np.dot(v_arm_normalized, z_axis)
    
    # Standard shoulder angle (relative to torso down)
    v_torso_down = -y_axis
    total_angle = angle_between_vectors(v_torso_down, v_arm)
    
    # Flexion (forward) vs Abduction (sideways) partition
    # If the arm is projecting more forward (positive or negative Z) than sideways, it is flexion
    # Else it is abduction.
    # Clinically, we evaluate based on the dominant direction of projection.
    is_forward = abs(proj_z) > abs(proj_x)
    
    return total_angle, is_forward

def calculate_wrist_orientation(elbow, wrist, hand):
    """
    Calculates wrist orientation/rotation.
    Computes rotation of Hand relative to Forearm vector (Elbow -> Wrist).
    We calculate the angle between forearm and hand vector (Wrist -> Hand).
    """
    v_forearm = make_vector(elbow, wrist)
    v_hand = make_vector(wrist, hand)
    return angle_between_vectors(v_forearm, v_hand)

def calculate_kinematics(time_series, angle_series):
    """
    Calculates angular velocity (deg/s) and angular acceleration (deg/s^2).
    time_series: list of timestamps (seconds)
    angle_series: list of angles (degrees)
    
    Returns lists: velocities, accelerations
    """
    if len(time_series) < 2:
        return [0.0], [0.0]
        
    velocities = [0.0]
    for i in range(1, len(angle_series)):
        dt = time_series[i] - time_series[i-1]
        if dt > 0:
            d_theta = angle_series[i] - angle_series[i-1]
            velocities.append(d_theta / dt)
        else:
            velocities.append(velocities[-1])
            
    accelerations = [0.0]
    for i in range(1, len(velocities)):
        dt = time_series[i] - time_series[i-1]
        if dt > 0:
            d_omega = velocities[i] - velocities[i-1]
            accelerations.append(d_omega / dt)
        else:
            accelerations.append(accelerations[-1])
            
    return velocities, accelerations

def calculate_trajectory_similarity(traj1, traj2):
    """
    Compares two joint angle trajectories using Cosine Similarity on resampled frames.
    traj1, traj2: 1D arrays or lists of angles.
    Returns: similarity score between 0.0 (completely different) and 1.0 (identical shape).
    """
    if len(traj1) < 2 or len(traj2) < 2:
        return 0.0
        
    # Resample both to the same size (e.g. 50 points) to compare them
    size = 50
    t1_resampled = np.interp(np.linspace(0, 1, size), np.linspace(0, 1, len(traj1)), traj1)
    t2_resampled = np.interp(np.linspace(0, 1, size), np.linspace(0, 1, len(traj2)), traj2)
    
    # Calculate cosine similarity
    dot = np.dot(t1_resampled, t2_resampled)
    norm1 = np.linalg.norm(t1_resampled)
    norm2 = np.linalg.norm(t2_resampled)
    
    if norm1 == 0 or norm2 == 0:
        return 0.0
    return float(dot / (norm1 * norm2))
