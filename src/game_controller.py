import random
import time
import math

class RehabGame:
    def __init__(self, canvas_width=640, canvas_height=360):
        self.width = canvas_width
        self.height = canvas_height
        self.game_type = "Balloon Pop"  # "Balloon Pop" or "Target Reach"
        self.score = 0
        self.start_time = 0.0
        self.duration = 45.0  # 45 seconds game time
        self.active = False
        
        # Cursor positions (Right and Left hands). Init off-screen
        self.cursor_x = -100
        self.cursor_y = -100
        self.cursor_l_x = -100
        self.cursor_l_y = -100
        
        # Game elements
        self.balloons = []  # List of dicts: {x, y, radius, speed, color, popped}
        self.targets = []   # List of dicts: {x, y, radius, active, hold_time_start, completed}
        
        # Repetition tracking during gameplay
        self.reps_count = 0
        self.max_reached_angle = 0.0
        
        # Game target spawn timers
        self.last_spawn_time = 0.0

    def start(self, game_type="Balloon Pop"):
        self.game_type = game_type
        self.score = 0
        self.start_time = time.time()
        self.active = True
        self.balloons = []
        self.targets = []
        self.reps_count = 0
        self.max_reached_angle = 0.0
        self.last_spawn_time = time.time()
        
        # Reset positions to offscreen
        self.cursor_x = -100
        self.cursor_y = -100
        self.cursor_l_x = -100
        self.cursor_l_y = -100
        
        if self.game_type == "Target Reach":
            self._spawn_target()

    def stop(self):
        self.active = False

    def update(self, joints, current_angle=0.0):
        """
        Updates the game state.
        joints: dictionary of tracked joints {id: (x,y,z)}
        current_angle: current joint angle for ROM tracking
        """
        if not self.active:
            return
            
        time_elapsed = time.time() - self.start_time
        if time_elapsed >= self.duration:
            self.active = False
            return
            
        self.max_reached_angle = max(self.max_reached_angle, current_angle)
        
        # 1. Update Right Hand cursor (joint 11) relative to Right Shoulder (joint 8)
        if 8 in joints and 11 in joints:
            sh_r = joints[8]
            hand_r = joints[11]
            dx = hand_r[0] - sh_r[0]
            dy = hand_r[1] - sh_r[1]
            
            # Map relative coordinates to Canvas (dx: -0.4 to 0.4m, dy: -0.4 to 0.5m)
            norm_x = (dx + 0.4) / 0.8
            norm_y = (dy + 0.4) / 0.9
            norm_x = max(0.0, min(1.0, norm_x))
            norm_y = max(0.0, min(1.0, norm_y))
            
            self.cursor_x = int(norm_x * self.width)
            self.cursor_y = int((1.0 - norm_y) * self.height)
        else:
            self.cursor_x = -100
            self.cursor_y = -100
            
        # 2. Update Left Hand cursor (joint 7) relative to Left Shoulder (joint 4)
        if 4 in joints and 7 in joints:
            sh_l = joints[4]
            hand_l = joints[7]
            dx_l = hand_l[0] - sh_l[0]
            dy_l = hand_l[1] - sh_l[1]
            
            # Map left hand relative coordinates (same ranges apply relative to left shoulder)
            norm_x_l = (dx_l + 0.4) / 0.8
            norm_y_l = (dy_l + 0.4) / 0.9
            norm_x_l = max(0.0, min(1.0, norm_x_l))
            norm_y_l = max(0.0, min(1.0, norm_y_l))
            
            self.cursor_l_x = int(norm_x_l * self.width)
            self.cursor_l_y = int((1.0 - norm_y_l) * self.height)
        else:
            self.cursor_l_x = -100
            self.cursor_l_y = -100
            
        # 3. Update Game Objects based on active game mode
        if self.game_type == "Balloon Pop":
            self._update_balloon_pop()
        elif self.game_type == "Target Reach":
            self._update_target_reach()

    def get_time_left(self):
        if not self.active:
            return 0.0
        elapsed = time.time() - self.start_time
        return max(0.0, self.duration - elapsed)

    def _spawn_balloon(self):
        colors = ["#FF4136", "#0074D9", "#2ECC40", "#FFDC00", "#B10DC9", "#FF851B"]
        balloon = {
            "x": random.randint(50, self.width - 50),
            "y": self.height + 30,
            "radius": random.randint(25, 35),
            "speed": random.uniform(1.5, 3.5),
            "color": random.choice(colors),
            "popped": False
        }
        self.balloons.append(balloon)

    def _update_balloon_pop(self):
        # Spawn balloon periodically (every 1.5 seconds)
        now = time.time()
        if now - self.last_spawn_time > 1.5 and len(self.balloons) < 6:
            self._spawn_balloon()
            self.last_spawn_time = now
            
        # Move balloons up
        for b in self.balloons:
            b["y"] -= b["speed"]
            
        # Check collision with both hand cursors
        for b in self.balloons:
            if not b["popped"]:
                popped = False
                
                # Check right hand
                if self.cursor_x > 0:
                    dist_r = math.hypot(self.cursor_x - b["x"], self.cursor_y - b["y"])
                    if dist_r < (b["radius"] + 15):
                        popped = True
                
                # Check left hand if right hand didn't pop it
                if not popped and self.cursor_l_x > 0:
                    dist_l = math.hypot(self.cursor_l_x - b["x"], self.cursor_l_y - b["y"])
                    if dist_l < (b["radius"] + 15):
                        popped = True
                        
                if popped:
                    b["popped"] = True
                    self.score += 10
                    self.reps_count += 1  # Log repetition
                    
        # Remove offscreen or popped balloons
        self.balloons = [b for b in self.balloons if b["y"] > -50 and not b["popped"]]

    def _spawn_target(self):
        quadrants = [
            (self.width // 4, self.height // 4 + 20),
            (self.width // 2, self.height // 5 + 10),
            (3 * self.width // 4, self.height // 4 + 20)
        ]
        pos = random.choice(quadrants)
        
        target = {
            "x": pos[0] + random.randint(-40, 40),
            "y": pos[1] + random.randint(-20, 20),
            "radius": 35,
            "hold_time_start": None,
            "hold_progress": 0.0, # 0.0 to 1.0 (requires holding hand there for 1.2s)
            "completed": False
        }
        self.targets = [target]

    def _update_target_reach(self):
        if not self.targets:
            self._spawn_target()
            return
            
        target = self.targets[0]
        
        # Calculate distance for both hands
        dist_r = math.hypot(self.cursor_x - target["x"], self.cursor_y - target["y"]) if self.cursor_x > 0 else 9999.0
        dist_l = math.hypot(self.cursor_l_x - target["x"], self.cursor_l_y - target["y"]) if self.cursor_l_x > 0 else 9999.0
        dist = min(dist_r, dist_l)
        
        # Check if either cursor is overlaying the target
        if dist < (target["radius"] + 15):
            if target["hold_time_start"] is None:
                target["hold_time_start"] = time.time()
            else:
                elapsed = time.time() - target["hold_time_start"]
                target["hold_progress"] = min(1.0, elapsed / 1.2) # Needs 1.2 seconds hold
                
                if target["hold_progress"] >= 1.0:
                    target["completed"] = True
                    self.score += 25
                    self.reps_count += 1
                    self.targets = [] # Remove target
                    self._spawn_target() # Spawn next target
        else:
            # Reset hold timer if hand leaves target
            target["hold_time_start"] = None
            target["hold_progress"] = 0.0
            
    def get_render_elements(self):
        """Returns lists of elements to render on the GUI canvas."""
        elements = {
            "game_type": self.game_type,
            "active": self.active,
            "score": self.score,
            "time_left": self._format_time(self.get_time_left()),
            "cursor_r": (self.cursor_x, self.cursor_y),
            "cursor_l": (self.cursor_l_x, self.cursor_l_y),
            "balloons": [],
            "targets": []
        }
        
        if self.game_type == "Balloon Pop":
            for b in self.balloons:
                elements["balloons"].append({
                    "x": b["x"],
                    "y": b["y"],
                    "r": b["radius"],
                    "color": b["color"]
                })
        elif self.game_type == "Target Reach" and self.targets:
            t = self.targets[0]
            elements["targets"].append({
                "x": t["x"],
                "y": t["y"],
                "r": t["radius"],
                "progress": t["hold_progress"]
            })
            
        return elements

    def _format_time(self, t):
        mins = int(t // 60)
        secs = int(t % 60)
        return f"{mins:02d}:{secs:02d}"
