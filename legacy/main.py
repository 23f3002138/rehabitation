import sys
import os
import tkinter as tk
from tkinter import ttk, messagebox
from PIL import Image, ImageTk

# Pure Python fallback for ImageTk.PhotoImage to bypass Windows AppControl blocking _imagingtk.pyd
def _pure_python_photo_image(image=None, file=None, **kw):
    if file:
        return tk.PhotoImage(file=file, **kw)
    if image is not None:
        if image.mode != 'RGB':
            image = image.convert('RGB')
        w, h = image.size
        header = f"P6 {w} {h} 255\n".encode('ascii')
        data = header + image.tobytes()
        return tk.PhotoImage(data=data, **kw)
    return tk.PhotoImage(**kw)

ImageTk.PhotoImage = _pure_python_photo_image
import cv2
import numpy as np
import matplotlib
matplotlib.use("TkAgg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import time
from datetime import datetime

# Add src folder to path for import convenience
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from database import RehabDatabase
from angle_calculator import (
    calculate_elbow_angle,
    calculate_shoulder_angle,
    calculate_shoulder_flexion_abduction_split,
    calculate_kinematics
)
from exercise_detector import ExerciseDetector
from game_controller import RehabGame
from kinect_reader import JointFrameReader, KINECT_AVAILABLE
import exercises as EX

class ModernRehabApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Antigravity Kinect Rehab System")
        self.root.geometry("1280x768")
        self.root.minsize(1100, 700)
        
        # Initialize backend modules
        self.db = RehabDatabase()
        default_mode = "kinect" if KINECT_AVAILABLE else "simulated"
        self.reader = JointFrameReader(mode=default_mode)
        self.game = RehabGame(canvas_width=640, canvas_height=360)
        self.after_id = None
        self.exercise_detector = None
        
        # State variables
        self.current_patient_id = None
        self.active_session = False
        self.session_angles_history = []
        self.session_timestamps_history = []
        
        # Configure overall style
        self.setup_styles()
        
        # Create Main Layout
        self.create_layout()
        
        # Load default profiles
        self.load_patients_list()

        # Sync reader with the default exercise selection
        self.reader.set_exercise(self.exercise_combo.get())
        self.session_calib = None
        self.session_calib_frames = 0

        # Start input polling
        self.reader.start()
        self.after_id = self.root.after(30, self.update_frame)

    def setup_styles(self):
        """Sets up a beautiful modern dark UI theme."""
        self.bg_dark = "#0F172A"       # Deep Slate
        self.bg_card = "#1E293B"       # Slate card
        self.bg_accent = "#38BDF8"     # Neon blue
        self.text_light = "#F8FAFC"    # Light off-white
        self.text_muted = "#94A3B8"    # Muted slate
        self.accent_green = "#22C55E"   # Emerald
        self.accent_orange = "#F59E0B"  # Amber orange
        
        self.root.configure(bg=self.bg_dark)
        
        style = ttk.Style()
        style.theme_use("clam")
        
        # Style configurations
        style.configure("TFrame", background=self.bg_dark)
        style.configure("Card.TFrame", background=self.bg_card, relief="flat")
        style.configure("TLabel", background=self.bg_dark, foreground=self.text_light, font=("Segoe UI", 10))
        style.configure("Card.TLabel", background=self.bg_card, foreground=self.text_light, font=("Segoe UI", 10))
        style.configure("Muted.TLabel", background=self.bg_card, foreground=self.text_muted, font=("Segoe UI", 9))
        style.configure("Title.TLabel", background=self.bg_card, foreground=self.text_light, font=("Segoe UI", 14, "bold"))
        style.configure("Header.TLabel", background=self.bg_dark, foreground=self.text_light, font=("Segoe UI", 16, "bold"))
        
        # Tabs
        style.configure("TNotebook", background=self.bg_dark, borderwidth=0)
        style.configure("TNotebook.Tab", background=self.bg_card, foreground=self.text_muted, borderwidth=0, padding=[15, 6], font=("Segoe UI", 10, "bold"))
        style.map("TNotebook.Tab", 
                  background=[("selected", self.bg_accent), ("active", self.bg_accent)], 
                  foreground=[("selected", self.bg_dark), ("active", self.bg_dark)])
                  
        # Buttons
        style.configure("TButton", font=("Segoe UI", 10, "bold"), borderwidth=0, padding=[10, 5])
        style.configure("Accent.TButton", background=self.bg_accent, foreground=self.bg_dark)
        style.map("Accent.TButton", background=[("active", "#7DD3FC")])
        style.configure("Green.TButton", background=self.accent_green, foreground=self.bg_dark)
        style.map("Green.TButton", background=[("active", "#4ADE80")])
        style.configure("Orange.TButton", background=self.accent_orange, foreground=self.bg_dark)
        style.map("Orange.TButton", background=[("active", "#FBBF24")])
        
        # Combobox
        style.configure("TCombobox", fieldbackground=self.bg_card, background=self.bg_card, foreground=self.text_light, borderwidth=0)

    def create_layout(self):
        """Builds the main container, sidebar, and tab notebook."""
        # Top title bar
        title_frame = ttk.Frame(self.root, style="TFrame", height=60)
        title_frame.pack(fill="x", padx=20, pady=10)
        
        title_lbl = ttk.Label(title_frame, text="KINECT REHABILITATION SUITE", style="Header.TLabel")
        title_lbl.pack(side="left")
        
        # Source Selection (Top Right)
        src_frame = ttk.Frame(title_frame, style="TFrame")
        src_frame.pack(side="right")
        ttk.Label(src_frame, text="Feed Source: ").pack(side="left", padx=5)
        self.src_combo = ttk.Combobox(src_frame, values=["Kinect V2", "Simulator"], width=18, state="readonly")
        default_combo = "Kinect V2" if KINECT_AVAILABLE else "Simulator"
        self.src_combo.set(default_combo)
        self.src_combo.pack(side="left", padx=5)
        self.src_combo.bind("<<ComboboxSelected>>", self.on_source_changed)
        
        # Horizontal Split: Sidebar (Left) & Tabs (Right)
        main_container = ttk.Frame(self.root, style="TFrame")
        main_container.pack(fill="both", expand=True, padx=20, pady=10)
        
        # Sidebar for Patient Select & Active Setup
        self.create_sidebar(main_container)
        
        # Tabs container (Right)
        self.notebook = ttk.Notebook(main_container)
        self.notebook.pack(side="left", fill="both", expand=True, padx=(20, 0))
        
        # Add Tabs
        self.create_exercise_tab()
        self.create_games_tab()
        self.create_dashboard_tab()
        self.create_patient_tab()

    def create_sidebar(self, parent):
        """Creates the sidebar containing Patient selection and current exercise config."""
        sidebar = ttk.Frame(parent, style="Card.TFrame", width=250)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)
        
        # --- Section 1: Patient Selection ---
        ttk.Label(sidebar, text="ACTIVE PATIENT", style="Title.TLabel").pack(anchor="w", padx=15, pady=(15, 5))
        self.patient_combo = ttk.Combobox(sidebar, width=22, state="readonly")
        self.patient_combo.pack(anchor="w", padx=15, pady=5)
        self.patient_combo.bind("<<ComboboxSelected>>", self.on_patient_selected)
        
        self.patient_details_lbl = ttk.Label(sidebar, text="No patient selected.\nPlease select or add a patient.", style="Muted.TLabel", justify="left")
        self.patient_details_lbl.pack(anchor="w", padx=15, pady=5)
        
        # Separator line
        ttk.Separator(sidebar, orient="horizontal").pack(fill="x", padx=15, pady=15)
        
        # --- Section 2: Exercise Settings ---
        ttk.Label(sidebar, text="EXERCISE SETUP", style="Title.TLabel").pack(anchor="w", padx=15, pady=5)
        
        ttk.Label(sidebar, text="Exercise Type:", style="Card.TLabel").pack(anchor="w", padx=15, pady=(10, 2))
        self.exercise_combo = ttk.Combobox(sidebar, values=EX.EXERCISE_NAMES, width=26, state="readonly")
        self.exercise_combo.set(EX.EXERCISE_NAMES[0])
        self.exercise_combo.pack(anchor="w", padx=15, pady=2)
        self.exercise_combo.bind("<<ComboboxSelected>>", self.on_exercise_changed)

        ttk.Label(sidebar, text="Body Side:", style="Card.TLabel").pack(anchor="w", padx=15, pady=(10, 2))
        self.side_combo = ttk.Combobox(sidebar, values=["Right", "Left"], width=10, state="readonly")
        self.side_combo.set("Right")
        self.side_combo.pack(anchor="w", padx=15, pady=2)

        ttk.Label(sidebar, text="Target ROM Angle (°):", style="Card.TLabel").pack(anchor="w", padx=15, pady=(10, 2))
        self.target_angle_var = tk.StringVar(value="120")
        self.target_angle_entry = ttk.Entry(sidebar, textvariable=self.target_angle_var, width=10)
        self.target_angle_entry.pack(anchor="w", padx=15, pady=2)
        
        # Control Buttons
        ttk.Separator(sidebar, orient="horizontal").pack(fill="x", padx=15, pady=15)
        
        self.session_btn = ttk.Button(sidebar, text="Start Session", style="Green.TButton", command=self.toggle_session)
        self.session_btn.pack(fill="x", padx=15, pady=5)
        
        self.session_status_lbl = ttk.Label(sidebar, text="Status: IDLE", style="Card.TLabel", foreground=self.text_muted)
        self.session_status_lbl.pack(anchor="w", padx=15, pady=5)

    def create_exercise_tab(self):
        """Creates the exercise live view tab containing webcam/Kinect canvas and joint dial graphs."""
        tab = ttk.Frame(self.notebook, style="TFrame")
        self.notebook.add(tab, text="Live Tracking")
        
        # Left Half: Live Video & Skeleton Frame
        video_panel = ttk.Frame(tab, style="Card.TFrame")
        video_panel.pack(side="left", fill="both", expand=True, padx=(0, 10), pady=10)
        
        ttk.Label(video_panel, text="Real-Time Feed & Skeleton", style="Title.TLabel").pack(anchor="w", padx=15, pady=10)
        
        self.canvas_video = tk.Canvas(video_panel, width=640, height=360, bg="#111827", highlightthickness=0)
        self.canvas_video.pack(fill="both", expand=True, padx=15, pady=5)
        
        # Console/Logs at the bottom of the video panel
        self.feedback_card = ttk.Frame(video_panel, style="Card.TFrame")
        self.feedback_card.pack(fill="x", padx=15, pady=10)
        self.feedback_lbl = ttk.Label(self.feedback_card, text="Ready. Click 'Start Session' in the sidebar.", style="Title.TLabel", font=("Segoe UI", 12, "bold"), foreground=self.bg_accent)
        self.feedback_lbl.pack(pady=10)
        
        # Right Half: Real-Time Joint Stats
        stats_panel = ttk.Frame(tab, style="TFrame", width=360)
        stats_panel.pack(side="right", fill="both", pady=10)
        stats_panel.pack_propagate(False)
        
        # --- Top row: the two primary numbers ---
        top_grid = ttk.Frame(stats_panel, style="TFrame")
        top_grid.pack(fill="x", pady=(0, 8))
        top_grid.columnconfigure(0, weight=1)
        top_grid.columnconfigure(1, weight=1)

        rep_card = ttk.Frame(top_grid, style="Card.TFrame")
        rep_card.grid(row=0, column=0, sticky="nsew", padx=(0, 4))
        ttk.Label(rep_card, text="REPS", style="Muted.TLabel").pack(anchor="center", pady=(8, 0))
        self.rep_count_lbl = ttk.Label(rep_card, text="0", font=("Segoe UI", 40, "bold"), foreground=self.bg_accent, background=self.bg_card)
        self.rep_count_lbl.pack(anchor="center", pady=(0, 8))

        angle_card = ttk.Frame(top_grid, style="Card.TFrame")
        angle_card.grid(row=0, column=1, sticky="nsew", padx=(4, 0))
        ttk.Label(angle_card, text="ANGLE", style="Muted.TLabel").pack(anchor="center", pady=(8, 0))
        self.current_angle_lbl = ttk.Label(angle_card, text="0.0°", font=("Segoe UI", 40, "bold"), foreground=self.accent_orange, background=self.bg_card)
        self.current_angle_lbl.pack(anchor="center", pady=(0, 8))

        # --- Kinematics grid: ROM / velocity / acceleration / smoothness ---
        kin_grid = ttk.Frame(stats_panel, style="TFrame")
        kin_grid.pack(fill="x", pady=(0, 8))
        kin_grid.columnconfigure(0, weight=1)
        kin_grid.columnconfigure(1, weight=1)

        def metric_card(col, row, title):
            card = ttk.Frame(kin_grid, style="Card.TFrame")
            card.grid(row=row, column=col, sticky="nsew",
                      padx=(0, 4) if col == 0 else (4, 0), pady=(0, 8))
            ttk.Label(card, text=title, style="Muted.TLabel").pack(anchor="center", pady=(6, 0))
            lbl = ttk.Label(card, text="--", font=("Segoe UI", 16, "bold"),
                            foreground=self.text_light, background=self.bg_card)
            lbl.pack(anchor="center", pady=(0, 6))
            return lbl

        self.rom_lbl = metric_card(0, 0, "ROM")
        self.vel_lbl = metric_card(1, 0, "VELOCITY °/s")
        self.acc_lbl = metric_card(0, 1, "ACCEL °/s²")
        self.smooth_lbl = metric_card(1, 1, "SMOOTHNESS")

        # --- Form / status card ---
        self.alert_card = ttk.Frame(stats_panel, style="Card.TFrame")
        self.alert_card.pack(fill="both", expand=True)
        ttk.Label(self.alert_card, text="FORM & POSTURE", style="Title.TLabel").pack(anchor="w", padx=15, pady=(10, 4))

        self.posture_status_lbl = ttk.Label(self.alert_card, text="Form check: OK", style="Card.TLabel",
                                            foreground=self.accent_green, font=("Segoe UI", 11, "bold"),
                                            wraplength=320, justify="left")
        self.posture_status_lbl.pack(anchor="w", padx=15, pady=2)

        self.success_rate_lbl = ttk.Label(self.alert_card, text="Valid reps: --", style="Card.TLabel")
        self.success_rate_lbl.pack(anchor="w", padx=15, pady=2)

        # Line graph frame (angle timeline)
        self.graph_frame = ttk.Frame(self.alert_card, style="Card.TFrame")
        self.graph_frame.pack(fill="both", expand=True, padx=15, pady=8)
        
        self.fig, self.ax = plt.subplots(figsize=(3, 1.5), facecolor=self.bg_card)
        self.ax.set_facecolor(self.bg_card)
        self.ax.spines['bottom'].set_color(self.text_muted)
        self.ax.spines['left'].set_color(self.text_muted)
        self.ax.spines['top'].set_visible(False)
        self.ax.spines['right'].set_visible(False)
        self.ax.tick_params(colors=self.text_muted, labelsize=7)
        self.line, = self.ax.plot([], [], color=self.bg_accent, linewidth=2)
        
        self.canvas_graph = FigureCanvasTkAgg(self.fig, master=self.graph_frame)
        self.canvas_graph.get_tk_widget().pack(fill="both", expand=True)

    def create_games_tab(self):
        """Creates the interactive game room frame inside the tab notebook."""
        tab = ttk.Frame(self.notebook, style="TFrame")
        self.notebook.add(tab, text="Rehab Games")
        
        left_panel = ttk.Frame(tab, style="Card.TFrame")
        left_panel.pack(side="left", fill="both", expand=True, padx=(0, 10), pady=10)
        
        header_frame = ttk.Frame(left_panel, style="Card.TFrame")
        header_frame.pack(fill="x", padx=15, pady=10)
        ttk.Label(header_frame, text="PHYSIO GAMIFICATION CENTER", style="Title.TLabel").pack(side="left")
        
        # Selector for games
        self.game_combo = ttk.Combobox(header_frame, values=["Balloon Pop", "Target Reach"], width=15, state="readonly")
        self.game_combo.set("Balloon Pop")
        self.game_combo.pack(side="right", padx=10)
        
        self.game_canvas = tk.Canvas(left_panel, width=640, height=360, bg="#111827", highlightthickness=0)
        self.game_canvas.pack(fill="both", expand=True, padx=15, pady=5)
        
        right_panel = ttk.Frame(tab, style="TFrame", width=300)
        right_panel.pack(side="right", fill="both", pady=10)
        
        game_stats = ttk.Frame(right_panel, style="Card.TFrame")
        game_stats.pack(fill="both", expand=True)
        
        ttk.Label(game_stats, text="GAME STATISTICS", style="Title.TLabel").pack(anchor="w", padx=15, pady=15)
        
        # Giant Score
        ttk.Label(game_stats, text="SCORE", style="Muted.TLabel").pack(anchor="w", padx=15, pady=(10, 0))
        self.game_score_lbl = ttk.Label(game_stats, text="0", font=("Segoe UI", 36, "bold"), foreground=self.bg_accent, background=self.bg_card)
        self.game_score_lbl.pack(anchor="w", padx=15, pady=5)
        
        # Timer
        ttk.Label(game_stats, text="TIME REMAINING", style="Muted.TLabel").pack(anchor="w", padx=15, pady=(10, 0))
        self.game_time_lbl = ttk.Label(game_stats, text="00:00", font=("Segoe UI", 24, "bold"), foreground=self.accent_orange, background=self.bg_card)
        self.game_time_lbl.pack(anchor="w", padx=15, pady=5)
        
        # Reps
        ttk.Label(game_stats, text="REPS IN GAME", style="Muted.TLabel").pack(anchor="w", padx=15, pady=(10, 0))
        self.game_reps_lbl = ttk.Label(game_stats, text="0", font=("Segoe UI", 24, "bold"), foreground=self.accent_green, background=self.bg_card)
        self.game_reps_lbl.pack(anchor="w", padx=15, pady=5)
        
        # Start/Stop Game Buttons
        self.game_control_btn = ttk.Button(game_stats, text="Start Game", style="Green.TButton", command=self.toggle_game)
        self.game_control_btn.pack(fill="x", padx=15, pady=20)
        
        instructions = (
            "Instructions:\n\n"
            "1. Select a game profile.\n"
            "2. Ensure you have a patient selected in the sidebar.\n"
            "3. Use your hand cursor to pop floating balloons or reach stationary targets.\n"
            "4. Pop triggers a therapist-approved repetition and ROM measure!"
        )
        ttk.Label(game_stats, text=instructions, style="Muted.TLabel", justify="left").pack(anchor="w", padx=15, pady=10)

    def create_dashboard_tab(self):
        """Creates the therapist analytics page containing past logs and progress plots."""
        tab = ttk.Frame(self.notebook, style="TFrame")
        self.notebook.add(tab, text="Therapist Dashboard")
        
        # Top stats cards row
        kpi_frame = ttk.Frame(tab, style="TFrame")
        kpi_frame.pack(fill="x", pady=10)
        
        # Card 1: Total Sessions
        card1 = ttk.Frame(kpi_frame, style="Card.TFrame")
        card1.pack(side="left", fill="both", expand=True, padx=(0, 10))
        ttk.Label(card1, text="TOTAL SESSIONS", style="Muted.TLabel").pack(anchor="w", padx=15, pady=(10, 2))
        self.kpi_sessions_lbl = ttk.Label(card1, text="0", font=("Segoe UI", 20, "bold"), foreground=self.bg_accent, background=self.bg_card)
        self.kpi_sessions_lbl.pack(anchor="w", padx=15, pady=(2, 10))
        
        # Card 2: Peak ROM
        card2 = ttk.Frame(kpi_frame, style="Card.TFrame")
        card2.pack(side="left", fill="both", expand=True, padx=10)
        ttk.Label(card2, text="PEAK ROM REACHED", style="Muted.TLabel").pack(anchor="w", padx=15, pady=(10, 2))
        self.kpi_rom_lbl = ttk.Label(card2, text="--°", font=("Segoe UI", 20, "bold"), foreground=self.accent_orange, background=self.bg_card)
        self.kpi_rom_lbl.pack(anchor="w", padx=15, pady=(2, 10))
        
        # Card 3: Avg success rate
        card3 = ttk.Frame(kpi_frame, style="Card.TFrame")
        card3.pack(side="left", fill="both", expand=True, padx=(10, 0))
        ttk.Label(card3, text="AVERAGE FORM QUALITY", style="Muted.TLabel").pack(anchor="w", padx=15, pady=(10, 2))
        self.kpi_quality_lbl = ttk.Label(card3, text="--%", font=("Segoe UI", 20, "bold"), foreground=self.accent_green, background=self.bg_card)
        self.kpi_quality_lbl.pack(anchor="w", padx=15, pady=(2, 10))
        
        # Bottom half: History Table (left) and Progress Plot (right)
        details_frame = ttk.Frame(tab, style="TFrame")
        details_frame.pack(fill="both", expand=True, pady=10)
        
        # Sessions Treeview
        tree_panel = ttk.Frame(details_frame, style="Card.TFrame")
        tree_panel.pack(side="left", fill="both", expand=True, padx=(0, 10))
        
        ttk.Label(tree_panel, text="EXERCISE HISTORY LOGS", style="Title.TLabel").pack(anchor="w", padx=15, pady=10)
        
        # Scrollbars and Treeview Table
        tree_scroll = ttk.Scrollbar(tree_panel)
        tree_scroll.pack(side="right", fill="y")
        
        # Configure Table style for Dark Theme compatibility
        tree_style = ttk.Style()
        tree_style.configure("Treeview", background="#1E293B", foreground="#F8FAFC", fieldbackground="#1E293B", rowheight=25)
        tree_style.map("Treeview", background=[("selected", self.bg_accent)], foreground=[("selected", self.bg_dark)])
        
        self.history_tree = ttk.Treeview(tree_panel, columns=("id", "date", "exercise", "reps", "max_angle", "quality"), show="headings", yscrollcommand=tree_scroll.set)
        tree_scroll.config(command=self.history_tree.yview)
        
        self.history_tree.heading("id", text="ID")
        self.history_tree.heading("date", text="Date/Time")
        self.history_tree.heading("exercise", text="Exercise")
        self.history_tree.heading("reps", text="Reps")
        self.history_tree.heading("max_angle", text="Max ROM")
        self.history_tree.heading("quality", text="Form Quality")
        
        self.history_tree.column("id", width=30, anchor="center")
        self.history_tree.column("date", width=110, anchor="center")
        self.history_tree.column("exercise", width=110, anchor="w")
        self.history_tree.column("reps", width=40, anchor="center")
        self.history_tree.column("max_angle", width=60, anchor="center")
        self.history_tree.column("quality", width=70, anchor="center")
        
        self.history_tree.pack(fill="both", expand=True, padx=15, pady=10)
        self.history_tree.bind("<<TreeviewSelect>>", self.on_history_row_selected)
        
        # Analytics Plot Panel
        plot_panel = ttk.Frame(details_frame, style="Card.TFrame", width=450)
        plot_panel.pack(side="right", fill="both")
        plot_panel.pack_propagate(False)
        
        ttk.Label(plot_panel, text="ROM PROGRESSION OVER TIME", style="Title.TLabel").pack(anchor="w", padx=15, pady=10)
        
        self.plot_frame = ttk.Frame(plot_panel, style="Card.TFrame")
        self.plot_frame.pack(fill="both", expand=True, padx=15, pady=10)
        
        self.fig_dash, self.ax_dash = plt.subplots(figsize=(4.5, 3), facecolor=self.bg_card)
        self.ax_dash.set_facecolor(self.bg_card)
        self.ax_dash.tick_params(colors=self.text_muted, labelsize=8)
        self.ax_dash.spines['bottom'].set_color(self.text_muted)
        self.ax_dash.spines['left'].set_color(self.text_muted)
        self.ax_dash.spines['top'].set_visible(False)
        self.ax_dash.spines['right'].set_visible(False)
        
        self.canvas_dash = FigureCanvasTkAgg(self.fig_dash, master=self.plot_frame)
        self.canvas_dash.get_tk_widget().pack(fill="both", expand=True)

    def create_patient_tab(self):
        """Creates patient registration forms."""
        tab = ttk.Frame(self.notebook, style="TFrame")
        self.notebook.add(tab, text="Patient Profiles")
        
        # Frame split
        left_form = ttk.Frame(tab, style="Card.TFrame")
        left_form.pack(side="left", fill="both", expand=True, padx=(0, 10), pady=10)
        
        ttk.Label(left_form, text="REGISTER NEW PATIENT", style="Title.TLabel").pack(anchor="w", padx=15, pady=15)
        
        # Forms
        ttk.Label(left_form, text="First Name:", style="Card.TLabel").pack(anchor="w", padx=15, pady=(5, 2))
        self.fname_var = tk.StringVar()
        ttk.Entry(left_form, textvariable=self.fname_var, width=30).pack(anchor="w", padx=15, pady=5)
        
        ttk.Label(left_form, text="Last Name:", style="Card.TLabel").pack(anchor="w", padx=15, pady=(10, 2))
        self.lname_var = tk.StringVar()
        ttk.Entry(left_form, textvariable=self.lname_var, width=30).pack(anchor="w", padx=15, pady=5)
        
        ttk.Label(left_form, text="Date of Birth (YYYY-MM-DD):", style="Card.TLabel").pack(anchor="w", padx=15, pady=(10, 2))
        self.dob_var = tk.StringVar(value="1980-01-01")
        ttk.Entry(left_form, textvariable=self.dob_var, width=30).pack(anchor="w", padx=15, pady=5)
        
        ttk.Label(left_form, text="Physiotherapy / Medical Notes:", style="Card.TLabel").pack(anchor="w", padx=15, pady=(10, 2))
        self.notes_text = tk.Text(left_form, width=35, height=6, bg="#1E293B", fg=self.text_light, insertbackground=self.text_light, relief="solid")
        self.notes_text.pack(anchor="w", padx=15, pady=5)
        
        ttk.Button(left_form, text="Register Profile", style="Accent.TButton", command=self.register_patient).pack(anchor="w", padx=15, pady=20)
        
        # Right list panel
        right_list = ttk.Frame(tab, style="Card.TFrame", width=400)
        right_list.pack(side="right", fill="both", pady=10)
        right_list.pack_propagate(False)
        
        ttk.Label(right_list, text="ALL REGISTERED PATIENTS", style="Title.TLabel").pack(anchor="w", padx=15, pady=15)
        
        self.patient_listbox = tk.Listbox(right_list, bg="#1E293B", fg=self.text_light, selectbackground=self.bg_accent, selectforeground=self.bg_dark, relief="flat", font=("Segoe UI", 10))
        self.patient_listbox.pack(fill="both", expand=True, padx=15, pady=10)
        self.patient_listbox.bind("<<ListboxSelect>>", self.on_listbox_patient_selected)
        
        ttk.Button(right_list, text="Delete Selected Patient", style="Orange.TButton", command=self.delete_selected_patient).pack(fill="x", padx=15, pady=15)

    # --- Controller Actions & Callbacks ---
    def on_source_changed(self, event=None):
        src = self.src_combo.get()
        if src == "Kinect V2":
            self.reader.set_mode("kinect")
        else:
            self.reader.set_mode("simulated")
        
        # Stop any active sessions
        if self.active_session:
            self.toggle_session()

    def on_exercise_changed(self, event=None):
        ex = self.exercise_combo.get()
        self.reader.set_exercise(ex)

        # Suggest target angle from the exercise configuration
        cfg = EX.EXERCISES.get(ex)
        if cfg:
            self.target_angle_var.set(str(int(cfg["default_target"])))

        if self.active_session:
            self.toggle_session()

    def load_patients_list(self):
        """Fetches patients from sqlite and updates components."""
        patients = self.db.get_all_patients()
        
        # Populate sidebar dropdown
        combo_values = []
        self.patient_map = {}
        for p in patients:
            disp = f"{p['last_name']}, {p['first_name']} (ID: {p['patient_id']})"
            combo_values.append(disp)
            self.patient_map[disp] = p['patient_id']
            
        self.patient_combo["values"] = combo_values
        
        # Populate Listbox
        self.patient_listbox.delete(0, tk.END)
        for val in combo_values:
            self.patient_listbox.insert(tk.END, val)
            
        # Select first if available and none selected yet
        if combo_values and not self.current_patient_id:
            self.patient_combo.set(combo_values[0])
            self.on_patient_selected()

    def on_patient_selected(self, event=None):
        sel = self.patient_combo.get()
        if not sel:
            return
            
        p_id = self.patient_map.get(sel)
        self.current_patient_id = p_id
        
        patient = self.db.get_patient_by_id(p_id)
        if patient:
            details = f"Name: {patient['first_name']} {patient['last_name']}\n"
            details += f"DOB: {patient['date_of_birth'] or 'N/A'}\n"
            details += f"Notes: {patient['notes'] or 'None'}"
            self.patient_details_lbl.configure(text=details)
            
            # Sync dashboard stats
            self.update_therapist_dashboard()

    def on_listbox_patient_selected(self, event=None):
        idxs = self.patient_listbox.curselection()
        if not idxs:
            return
        sel = self.patient_listbox.get(idxs[0])
        self.patient_combo.set(sel)
        self.on_patient_selected()

    def register_patient(self):
        fname = self.fname_var.get().strip()
        lname = self.lname_var.get().strip()
        dob = self.dob_var.get().strip()
        notes = self.notes_text.get("1.0", tk.END).strip()
        
        if not fname or not lname:
            messagebox.showerror("Validation Error", "First name and last name are required.")
            return
            
        self.db.add_patient(fname, lname, dob, notes)
        self.fname_var.set("")
        self.lname_var.set("")
        self.notes_text.delete("1.0", tk.END)
        self.load_patients_list()
        messagebox.showinfo("Success", f"Registered profile for {fname} {lname}!")

    def delete_selected_patient(self):
        if not self.current_patient_id:
            messagebox.showwarning("Warning", "No patient selected to delete.")
            return
        
        patient = self.db.get_patient_by_id(self.current_patient_id)
        confirm = messagebox.askyesno("Confirm Delete", f"Are you sure you want to delete patient {patient['first_name']} {patient['last_name']}? This deletes all session logs.")
        
        if confirm:
            self.db.delete_patient(self.current_patient_id)
            self.current_patient_id = None
            self.patient_combo.set("")
            self.patient_details_lbl.configure(text="No patient selected.\nPlease select or add a patient.")
            self.load_patients_list()
            self.update_therapist_dashboard()
            messagebox.showinfo("Success", "Patient profile removed.")

    def toggle_session(self):
        if not self.current_patient_id:
            messagebox.showwarning("Warning", "Please select a patient to start a session.")
            return
            
        if not self.active_session:
            # Start session
            try:
                tgt = float(self.target_angle_var.get())
            except ValueError:
                messagebox.showerror("Error", "Invalid target angle value.")
                return
                
            ex_name = self.exercise_combo.get()
            self.exercise_detector = ExerciseDetector(exercise_name=ex_name, target_angle=tgt)
            self.session_angles_history = []
            self.session_timestamps_history = []
            self.session_calib = None          # neutral-pose calibration snapshot
            self.session_calib_frames = 0
            # Motion gate for hinge exercises (elbow/knee isolation)
            self.hinge_monitor = EX.HingeStillnessMonitor.for_exercise(ex_name)
            self.active_session = True
            
            self.session_btn.configure(text="Stop & Save", style="Orange.TButton")
            self.session_status_lbl.configure(text=f"Status: ACTIVE ({ex_name})", foreground=self.accent_green)
            self.feedback_lbl.configure(text="Session started. Move your limb!")
        else:
            # Stop session and save
            self.active_session = False
            summary = self.exercise_detector.get_session_summary()
            
            if summary["reps_count"] > 0:
                self.db.save_session(
                    patient_id=self.current_patient_id,
                    exercise_name=summary["exercise_name"],
                    reps_count=summary["reps_count"],
                    max_angle=summary["max_angle"],
                    min_angle=summary["min_angle"],
                    avg_duration=summary["avg_duration"],
                    success_rate=summary["success_rate"],
                    notes=f"Side: {self.side_combo.get()}",
                    raw_angles=summary["raw_trajectory"],
                    rom=summary["rom"],
                    peak_velocity=summary["peak_velocity"],
                    peak_acceleration=summary["peak_acceleration"],
                    smoothness=summary["smoothness"],
                    compensated_reps=summary["compensated_reps"]
                )
                report_path = self.export_session_report(summary)
                messagebox.showinfo(
                    "Session Saved",
                    f"Session saved!\n"
                    f"Reps: {summary['reps_count']}  (compensated: {summary['compensated_reps']}, "
                    f"discarded: {summary.get('discarded_reps', 0)})\n"
                    f"ROM: {summary['rom']:.1f}°  ({summary['min_angle']:.1f}° to {summary['max_angle']:.1f}°)\n"
                    f"Peak velocity: {summary['peak_velocity']:.1f}°/s\n"
                    f"Peak acceleration: {summary['peak_acceleration']:.0f}°/s²\n"
                    f"Smoothness: {summary['smoothness']:.2f}\n"
                    f"Quality: {summary['success_rate']:.1f}%\n"
                    f"Report: {report_path}"
                )
            else:
                messagebox.showinfo("Session Info", "No repetitions completed. Session discarded.")
                
            self.session_btn.configure(text="Start Session", style="Green.TButton")
            self.session_status_lbl.configure(text="Status: IDLE", foreground=self.text_muted)
            self.rep_count_lbl.configure(text="0")
            self.current_angle_lbl.configure(text="0.0°")
            self.posture_status_lbl.configure(text="Form check: OK", foreground=self.accent_green)
            self.success_rate_lbl.configure(text="Valid reps: --")
            for lbl in (self.rom_lbl, self.vel_lbl, self.acc_lbl, self.smooth_lbl):
                lbl.configure(text="--")
            
            # Refresh logs
            self.update_therapist_dashboard()

    def export_session_report(self, summary):
        """Writes a per-session CSV report (rep-by-rep + session summary) to reports/."""
        import csv
        reports_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "reports")
        os.makedirs(reports_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_name = summary["exercise_name"].replace(" ", "_").replace("/", "-")
        path = os.path.join(reports_dir, f"session_{stamp}_{safe_name}.csv")

        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["SESSION SUMMARY"])
            w.writerow(["Exercise", summary["exercise_name"]])
            w.writerow(["Side", self.side_combo.get()])
            w.writerow(["Date", datetime.now().strftime("%Y-%m-%d %H:%M:%S")])
            w.writerow(["Repetitions", summary["reps_count"]])
            w.writerow(["Compensated Reps", summary["compensated_reps"]])
            w.writerow(["Discarded Reps (wrong movement)", summary.get("discarded_reps", 0)])
            w.writerow(["Max Angle (deg)", f"{summary['max_angle']:.2f}"])
            w.writerow(["Min Angle (deg)", f"{summary['min_angle']:.2f}"])
            w.writerow(["Range of Motion (deg)", f"{summary['rom']:.2f}"])
            w.writerow(["Peak Angular Velocity (deg/s)", f"{summary['peak_velocity']:.2f}"])
            w.writerow(["Peak Angular Acceleration (deg/s^2)", f"{summary['peak_acceleration']:.2f}"])
            w.writerow(["Movement Smoothness (0-1)", f"{summary['smoothness']:.3f}"])
            w.writerow(["Success Rate (%)", f"{summary['success_rate']:.1f}"])
            w.writerow(["Session Duration (s)", f"{summary['duration']:.1f}"])
            w.writerow([])
            w.writerow(["REP-BY-REP DETAIL"])
            w.writerow(["Rep", "Max Angle", "Min Angle", "ROM", "Peak Vel (deg/s)",
                        "Peak Acc (deg/s^2)", "Smoothness", "Valid", "Compensated", "Errors"])
            for r in summary["rep_history"]:
                w.writerow([r["rep_number"], f"{r['max_angle']:.2f}", f"{r['min_angle']:.2f}",
                            f"{r['rom']:.2f}", f"{r['peak_velocity']:.2f}",
                            f"{r['peak_acceleration']:.2f}", f"{r['smoothness']:.3f}",
                            "Yes" if r["is_successful"] else "No",
                            "Yes" if r.get("is_compensated") else "No",
                            "; ".join(r["errors"])])
            w.writerow([])
            w.writerow(["RAW ANGLE TRAJECTORY"])
            w.writerow(["Time (s)", "Angle (deg)"])
            for ts, ang in summary["raw_trajectory"]:
                w.writerow([f"{ts:.3f}", f"{ang:.2f}"])
        return path

    # --- Interactive Game toggles ---
    def toggle_game(self):
        if not self.current_patient_id:
            messagebox.showwarning("Warning", "Please select a patient before starting gameplay.")
            return
            
        if not self.game.active:
            g_type = self.game_combo.get()
            self.game.start(game_type=g_type)
            self.game_control_btn.configure(text="Stop Game", style="Orange.TButton")
        else:
            self.game.stop()
            self._save_game_session()
            self.game_control_btn.configure(text="Start Game", style="Green.TButton")

    def _save_game_session(self):
        # Save game reps as an exercise session in database
        if self.game.reps_count > 0:
            ex_name = f"Game: {self.game.game_type}"
            self.db.save_session(
                patient_id=self.current_patient_id,
                exercise_name=ex_name,
                reps_count=self.game.reps_count,
                max_angle=self.game.max_reached_angle,
                min_angle=0.0,
                avg_duration=self.game.duration / self.game.reps_count,
                success_rate=100.0, # Games count full extensions as success
                notes=f"Gameplay: Popped targets. Score: {self.game.score}."
            )
            messagebox.showinfo("Game Saved", f"Game session recorded!\nReps logged: {self.game.reps_count}\nScore: {self.game.score}")
            self.update_therapist_dashboard()
            
        self.game_score_lbl.configure(text="0")
        self.game_reps_lbl.configure(text="0")
        self.game_time_lbl.configure(text="00:00")

    # --- UI Rendering Loops (30 FPS) ---
    def update_frame(self):
        """Retrieves coordinates from the sensor reader, processes biomechanics, and redraws UI components."""
        joints, frame, status = self.reader.get_frame()
        
        # 1. Update sensor status in sidebar
        s = status.lower()
        if "tracking" in s:
            self.session_status_lbl.configure(text="Sensor: TRACKING BODY", foreground=self.accent_green)
        elif "no body" in s:
            self.session_status_lbl.configure(text="Sensor: NO BODY IN FRAME", foreground=self.accent_orange)
        elif "active" in s or "connected" in s:
            self.session_status_lbl.configure(text="Sensor: CONNECTED", foreground=self.accent_green)
        elif not self.active_session:
            self.session_status_lbl.configure(text="Sensor: ERROR", foreground="#EF4444")
                    
        # 2. Main Tracking Page Updates
        if frame is not None:
            # Draw joints on the canvas overlay
            self.render_skeleton_on_canvas(frame.copy(), joints)
            
        # 3. Process Exercise Biomechanics
        if self.active_session and joints:
            self.process_biomechanics(joints)
            
        # 4. Process Game Updates
        if self.game.active:
            # Map joints
            curr_ang = 0.0
            if self.active_session and self.exercise_detector:
                curr_ang = self.exercise_detector.current_rep_max_angle
            self.game.update(joints, curr_ang)
            self.render_game_on_canvas()
            
            # Check if game timed out
            if not self.game.active:
                self.toggle_game() # Wrap up game
                
        # Register next frame callback
        self.after_id = self.root.after(33, self.update_frame)

    def render_skeleton_on_canvas(self, frame_rgb, joints):
        h, w, _ = frame_rgb.shape

        # Warn on screen when the sensor sees video but no skeleton
        if not joints:
            cv2.rectangle(frame_rgb, (0, h - 60), (w, h), (15, 23, 42), -1)
            cv2.putText(frame_rgb, "NO BODY DETECTED", (20, h - 35),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (60, 60, 239), 2)
            cv2.putText(frame_rgb, "Stand 1.5-3 m from the Kinect, full body visible, nothing in front of you",
                        (20, h - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (248, 250, 252), 1)
        
        # Draw skeleton lines (bones) on standard OpenCV frame
        bones = [
            (0, 1),    # SpineBase to SpineMid
            (1, 20),   # SpineMid to SpineShoulder
            (20, 2),   # SpineShoulder to Neck
            (2, 3),    # Neck to Head
            (20, 4),   # SpineShoulder to ShoulderLeft
            (20, 8),   # SpineShoulder to ShoulderRight
            (4, 5),    # Left Shoulder to Elbow
            (5, 6),    # Left Elbow to Wrist
            (6, 7),    # Left Wrist to Hand
            (8, 9),    # Right Shoulder to Elbow
            (9, 10),   # Right Elbow to Wrist
            (10, 11),  # Right Wrist to Hand
            (0, 12),   # SpineBase to HipLeft
            (12, 13),  # Left Hip to Knee
            (13, 14),  # Left Knee to Ankle
            (14, 15),  # Left Ankle to Foot
            (0, 16),   # SpineBase to HipRight
            (16, 17),  # Right Hip to Knee
            (17, 18),  # Right Knee to Ankle
            (18, 19)   # Right Ankle to Foot
        ]
        
        # Helper projection function
        def project_3d(pt):
            # Scale coordinates into screen canvas dimensions
            # pt is (x, y, z).
            # Center of coordinate system is spine center.
            # Scale relative to width/height.
            x, y, z = pt
            px = int(w/2 + x * 220)
            py = int(h/2 - y * 220) # Invert y for canvas standard
            return px, py
            
        for joint1, joint2 in bones:
            if joint1 in joints and joint2 in joints:
                p1 = project_3d(joints[joint1])
                p2 = project_3d(joints[joint2])
                cv2.line(frame_rgb, p1, p2, (56, 189, 248), 3) # Neon accent blue
                
        # Draw joints
        for j_id, pt in joints.items():
            if j_id in self.reader.JOINT_NAMES:
                p = project_3d(pt)
                cv2.circle(frame_rgb, p, 6, (34, 197, 94), -1) # Green dots
                
        # Convert to TK format
        img_pil = Image.fromarray(frame_rgb)
        img_tk = ImageTk.PhotoImage(image=img_pil)
        
        self.canvas_video.create_image(0, 0, anchor="nw", image=img_tk)
        self.canvas_video.image = img_tk # Prevent garbage collection

    def process_biomechanics(self, joints):
        ex = self.exercise_combo.get()
        side = self.side_combo.get()

        try:
            # 1. Neutral-pose calibration (first ~15 frames of the session)
            if self.session_calib_frames < 15:
                self.session_calib = EX.capture_calibration(joints, side)
                self.session_calib_frames += 1

            # 2. Calculate the live exercise angle (exercises.py dispatch)
            primary_ang = EX.compute_angle(ex, joints, side, self.session_calib)
            if primary_ang is None:
                miss = EX.missing_joints(ex, joints, side)
                msg = ("Not tracked: " + ", ".join(miss) + " - step back so your whole body is visible!"
                       if miss else "Head orientation not tracked...")
                self.posture_status_lbl.configure(text=msg, foreground=self.accent_orange)
                return

            # 3. Movement gates - a violation ABORTS the repetition entirely.
            #    a) plane gate: limb moving in the wrong anatomical plane
            #    b) hinge gate: whole arm/leg rotating during elbow/knee exercise
            in_plane, plane_msg = EX.check_movement_plane(ex, joints, side, self.session_calib)
            if in_plane and getattr(self, "hinge_monitor", None) is not None:
                in_plane, plane_msg = self.hinge_monitor.check(joints, side)
            if not in_plane:
                self.exercise_detector.abort_current_rep("Wrong movement direction")
                self.current_angle_lbl.configure(text=f"{primary_ang:.1f}°")
                self.posture_status_lbl.configure(text=plane_msg, foreground="#EF4444")
                self.feedback_lbl.configure(text=self.exercise_detector.feedback)
                return

            # 4. Compensation detection against the calibration snapshot
            compensated, comp_msg = EX.check_compensation(ex, joints, side, self.session_calib)

            # 5. Update stats labels
            self.current_angle_lbl.configure(text=f"{primary_ang:.1f}°")

            # 6. Process frame with the state machine
            res = self.exercise_detector.process_frame(primary_ang, None,
                                                       compensated=compensated,
                                                       comp_message=comp_msg)

            # 4. Update UI labels from detector results
            self.rep_count_lbl.configure(text=str(res["rep_count"]))
            self.feedback_lbl.configure(text=res["feedback"])
            
            # Posture checks
            if res["form_warning"]:
                self.posture_status_lbl.configure(text=res["form_warning"], foreground=self.accent_orange)
            else:
                self.posture_status_lbl.configure(text="Form check: GOOD", foreground=self.accent_green)
                
            self.success_rate_lbl.configure(
                text=f"Valid reps: {self.exercise_detector.success_count}/{res['rep_count']}"
                     f"   ({res['success_rate']:.0f}% success)")

            # Kinematics metric cards
            self.rom_lbl.configure(text=f"{res['rom']:.1f}°")
            self.vel_lbl.configure(text=f"{res['velocity']:+.0f}")
            self.acc_lbl.configure(text=f"{res['acceleration']:+.0f}")
            smooth = (self.exercise_detector.rep_history[-1]["smoothness"]
                      if self.exercise_detector.rep_history else 1.0)
            self.smooth_lbl.configure(text=f"{smooth:.2f}")

            # Update dynamic micro plot (last 60 frames)
            self.session_angles_history.append(primary_ang)
            if len(self.session_angles_history) > 60:
                self.session_angles_history.pop(0)

            self.line.set_data(range(len(self.session_angles_history)), self.session_angles_history)
            self.ax.set_xlim(0, 60)
            lo = min(self.session_angles_history + [0])
            hi = max(self.session_angles_history + [10])
            self.ax.set_ylim(lo - 10, hi + 10)
            self.canvas_graph.draw()
            
        except Exception as e:
            # Fail silently, continue tracking loop
            pass

    def render_game_on_canvas(self):
        elem = self.game.get_render_elements()
        
        # Clear game canvas
        self.game_canvas.delete("all")
        
        # Draw game background gradient/elements
        self.game_canvas.create_rectangle(0, 0, 640, 360, fill="#0F172A", outline="")
        
        # Sync stats panels
        self.game_score_lbl.configure(text=str(elem["score"]))
        self.game_reps_lbl.configure(text=str(self.game.reps_count))
        self.game_time_lbl.configure(text=elem["time_left"])
        
        # Draw Game Targets (Balloons or Targets)
        if elem["game_type"] == "Balloon Pop":
            for b in elem["balloons"]:
                # Draw balloon body
                self.game_canvas.create_oval(b["x"] - b["r"], b["y"] - b["r"], b["x"] + b["r"], b["y"] + b["r"], fill=b["color"], outline="#FFFFFF", width=2)
                # Draw basket/string line
                self.game_canvas.create_line(b["x"], b["y"] + b["r"], b["x"], b["y"] + b["r"] + 20, fill="#FFFFFF")
        elif elem["game_type"] == "Target Reach":
            for t in elem["targets"]:
                # Draw circular target rings
                self.game_canvas.create_oval(t["x"] - t["r"], t["y"] - t["r"], t["x"] + t["r"], t["y"] + t["r"], fill="#1E293B", outline=self.accent_orange, width=3)
                self.game_canvas.create_oval(t["x"] - t["r"]//2, t["y"] - t["r"]//2, t["x"] + t["r"]//2, t["y"] + t["r"]//2, fill=self.accent_orange, outline="")
                
                # Draw circular progress sweep representing patient holding their arm there
                if t["progress"] > 0:
                    extent = int(t["progress"] * 359)
                    self.game_canvas.create_arc(t["x"] - t["r"] - 5, t["y"] - t["r"] - 5, t["x"] + t["r"] + 5, t["y"] + t["r"] + 5, start=90, extent=-extent, style="arc", outline=self.accent_green, width=4)
                    
        # Draw Right Hand Cursor (glow ring + dot)
        cx_r, cy_r = elem.get("cursor_r", (-100, -100))
        if cx_r > 0:
            self.game_canvas.create_oval(cx_r - 15, cy_r - 15, cx_r + 15, cy_r + 15, outline=self.bg_accent, width=2)
            self.game_canvas.create_oval(cx_r - 5, cy_r - 5, cx_r + 5, cy_r + 5, fill=self.bg_accent, outline="")
            
        # Draw Left Hand Cursor (glow ring + dot)
        cx_l, cy_l = elem.get("cursor_l", (-100, -100))
        if cx_l > 0:
            self.game_canvas.create_oval(cx_l - 15, cy_l - 15, cx_l + 15, cy_l + 15, outline=self.accent_green, width=2)
            self.game_canvas.create_oval(cx_l - 5, cy_l - 5, cx_l + 5, cy_l + 5, fill=self.accent_green, outline="")

    # --- Therapist Dashboard Updates ---
    def update_therapist_dashboard(self):
        if not self.current_patient_id:
            return
            
        sessions = self.db.get_patient_sessions(self.current_patient_id)
        
        # 1. Update KPI Widgets
        self.kpi_sessions_lbl.configure(text=str(len(sessions)))
        
        if sessions:
            max_rom = max([s["max_angle"] for s in sessions])
            avg_quality = np.mean([s["success_rate"] for s in sessions])
            self.kpi_rom_lbl.configure(text=f"{max_rom:.1f}°")
            self.kpi_quality_lbl.configure(text=f"{avg_quality:.1f}%")
        else:
            self.kpi_rom_lbl.configure(text="--°")
            self.kpi_quality_lbl.configure(text="--%")
            
        # 2. Clear & Populate Treeview Table
        for row in self.history_tree.get_children():
            self.history_tree.delete(row)
            
        for s in sessions:
            # Format time
            dt_formatted = s["date_time"]
            try:
                dt_obj = datetime.strptime(s["date_time"], "%Y-%m-%d %H:%M:%S")
                dt_formatted = dt_obj.strftime("%b %d, %H:%M")
            except Exception:
                pass
                
            self.history_tree.insert("", "end", values=(
                s["session_id"],
                dt_formatted,
                s["exercise_name"],
                s["reps_count"],
                f"{s['max_angle']:.1f}°",
                f"{s['success_rate']:.1f}%"
            ))
            
        # 3. Plot ROM progression over time
        self.draw_progress_plot(sessions)

    def draw_progress_plot(self, sessions):
        self.ax_dash.clear()
        
        if not sessions:
            self.ax_dash.text(0.5, 0.5, "No sessions recorded yet.", color=self.text_muted, ha="center", va="center")
            self.canvas_dash.draw()
            return
            
        # Group and sort by date
        sessions_sorted = sorted(sessions, key=lambda x: x["date_time"])
        
        # Plot ROM progression
        dates = []
        max_angles = []
        success_rates = []
        
        for idx, s in enumerate(sessions_sorted):
            try:
                dt = datetime.strptime(s["date_time"], "%Y-%m-%d %H:%M:%S")
                dates.append(dt.strftime("%d/%m"))
            except Exception:
                dates.append(f"S{idx+1}")
            max_angles.append(s["max_angle"])
            success_rates.append(s["success_rate"])
            
        x_vals = range(len(dates))
        self.ax_dash.plot(x_vals, max_angles, marker="o", color=self.bg_accent, linewidth=2, label="Max ROM Angle (°)")
        self.ax_dash.set_xticks(x_vals)
        self.ax_dash.set_xticklabels(dates, rotation=30)
        self.ax_dash.set_ylabel("Range of Motion (Deg)", color=self.text_light)
        self.ax_dash.tick_params(colors=self.text_muted, labelsize=7)
        self.ax_dash.spines['bottom'].set_color(self.text_muted)
        self.ax_dash.spines['left'].set_color(self.text_muted)
        self.ax_dash.spines['top'].set_visible(False)
        self.ax_dash.spines['right'].set_visible(False)
        self.ax_dash.set_facecolor(self.bg_card)
        self.fig_dash.tight_layout()
        self.canvas_dash.draw()

    def on_history_row_selected(self, event):
        selected_item = self.history_tree.selection()
        if not selected_item:
            return
            
        row_values = self.history_tree.item(selected_item[0], "values")
        session_id = row_values[0]
        
        # Fetch raw details
        details = self.db.get_session_details(session_id)
        if details and details.get('raw_data'):
            # Open secondary trajectory analysis window
            self.open_trajectory_window(details)

    def open_trajectory_window(self, session_details):
        """Displays raw joint angle trajectory overlays for detailed physiotherapist evaluation."""
        win = tk.Toplevel(self.root)
        win.title(f"Detailed Session Trajectory - ID {session_details['session_id']}")
        win.geometry("600x400")
        win.configure(bg=self.bg_dark)
        
        # Labels
        header_frame = ttk.Frame(win, style="TFrame")
        header_frame.pack(fill="x", padx=20, pady=10)
        
        ttk.Label(header_frame, text=f"Limb Trajectory Plot", font=("Segoe UI", 14, "bold"), foreground=self.text_light).pack(anchor="w")
        ttk.Label(header_frame, text=f"Exercise: {session_details['exercise_name']} | Date: {session_details['date_time']}", style="TLabel", foreground=self.text_muted).pack(anchor="w")
        
        # Plot canvas
        fig, ax = plt.subplots(figsize=(5.5, 3), facecolor=self.bg_dark)
        ax.set_facecolor(self.bg_dark)
        
        raw_data = session_details['raw_data']
        times = [pt['timestamp'] for pt in raw_data]
        angles = [pt['angle'] for pt in raw_data]
        
        # Calculate velocity profile as well
        velocities, _ = calculate_kinematics(times, angles)
        
        ax.plot(times, angles, color=self.bg_accent, label="ROM Angle (°)", linewidth=2.5)
        ax.tick_params(colors=self.text_muted, labelsize=8)
        ax.set_xlabel("Session Timeline (Seconds)", color=self.text_muted, fontsize=8)
        ax.set_ylabel("Angle (°)", color=self.text_muted, fontsize=8)
        ax.spines['bottom'].set_color(self.text_muted)
        ax.spines['left'].set_color(self.text_muted)
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        ax.legend(facecolor=self.bg_dark, labelcolor=self.text_light)
        
        plot_canvas = FigureCanvasTkAgg(fig, master=win)
        plot_canvas.get_tk_widget().pack(fill="both", expand=True, padx=20, pady=10)
        plot_canvas.draw()
        
        # Display stats
        stats_frame = ttk.Frame(win, style="Card.TFrame")
        stats_frame.pack(fill="x", padx=20, pady=10)
        
        ttk.Label(stats_frame, text=f"Reps Count: {session_details['reps_count']}   |   Max ROM: {session_details['max_angle']:.1f}°   |   Success rate: {session_details['success_rate']:.1f}%", style="Card.TLabel", font=("Segoe UI", 10, "bold"), foreground=self.accent_green).pack(pady=10)

    def on_closing(self):
        """Cleanup resources on exit."""
        if self.after_id:
            self.root.after_cancel(self.after_id)
        self.reader.stop()
        self.game.stop()
        self.root.destroy()

if __name__ == "__main__":
    root = tk.Tk()
    app = ModernRehabApp(root)
    root.protocol("WM_DELETE_WINDOW", app.on_closing)
    root.mainloop()
