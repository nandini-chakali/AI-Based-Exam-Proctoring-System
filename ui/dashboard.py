import customtkinter as ctk
from tkinter import messagebox
import tkinter as tk
from PIL import Image, ImageTk
import cv2
import time
import threading
import json
import os
from datetime import datetime

from core.camera import Camera
from core.face_detector import FaceDetector
from core.activity_tracker import ActivityTracker
from core.risk_engine import RiskEngine
from core.window_tracker import WindowTracker
from core.screenshot_capture import save_evidence_frame
from core.database import (init_db, create_exam_session, save_violation,
                            finalize_exam_session, get_exam_sessions,
                            get_violations_for_session, get_setting, set_setting)
from core.ai_coach import AICoach
from core.report_generator import generate_exam_report
from core.exam_questions import EXAM_QUESTIONS, TOTAL_MARKS

T = {
    "bg":      "#0d0d1a",
    "panel":   "#13132b",
    "card":    "#1a1a35",
    "accent":  "#6c63ff",
    "green":   "#00d26a",
    "red":     "#ff4757",
    "orange":  "#f5a623",
    "text":    "#e8e8ff",
    "subtext": "#8888aa",
    "border":  "#2a2a50",
}

VIOL_DEFS = [
    ("face_missing",   "👤 Face Missing"),
    ("multiple_faces", "👥 Multiple Faces"),
    ("looking_away",   "👁 Looking Away"),
    ("window_switch",  "🖥 Window Switch"),
    ("inactivity",     "⏸ Inactivity"),
]


def run_app():
    init_db()
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")

    cam         = Camera()
    detector    = FaceDetector()
    tracker     = ActivityTracker()
    engine      = RiskEngine()
    win_tracker = WindowTracker()
    ai_coach    = AICoach(get_setting('gemini_api_key') or '')

    state = {
        "student_id":    "",
        "exam_id":       "",
        "session_id":    None,
        "exam_active":   False,
        "exam_start":    0,
        "exam_duration": 60,
        "answers":       {},
        "current_q":     0,
        "violations":    [],
        "last_frame":    None,
        "camera_ok":     False,
    }

    root = ctk.CTk()
    root.title("AI-Based Online Exam Proctoring System")
    root.geometry("1340x860")
    root.minsize(1200, 750)
    root.configure(fg_color=T["bg"])

    container = ctk.CTkFrame(root, fg_color=T["bg"], corner_radius=0)
    container.pack(fill="both", expand=True)

    pages = {}
    current_page = [None]

    def show_page(name):
        if current_page[0] and current_page[0] in pages:
            pages[current_page[0]].pack_forget()
        current_page[0] = name
        pages[name].pack(fill="both", expand=True)
        if name == "history":
            load_history()

    # ══════════════════════════════════════════════════════════
    # PAGE 1 — LOGIN
    # ══════════════════════════════════════════════════════════
    login_page = ctk.CTkFrame(container, fg_color=T["bg"])
    pages["login"] = login_page

    # Background gradient effect via nested frames
    bg_top = ctk.CTkFrame(login_page, fg_color=T["panel"], height=4, corner_radius=0)
    bg_top.pack(fill="x")

    center = ctk.CTkFrame(login_page, fg_color=T["panel"],
                           corner_radius=20, width=500, height=540)
    center.place(relx=0.5, rely=0.5, anchor="center")
    center.pack_propagate(False)

    ctk.CTkLabel(center, text="🎓",
                 font=ctk.CTkFont(size=52)).pack(pady=(32, 2))
    ctk.CTkLabel(center, text="Online Exam Proctoring System",
                 font=ctk.CTkFont("Georgia", 18, "bold"),
                 text_color=T["accent"]).pack()
    ctk.CTkLabel(center, text="AI-Powered Integrity Monitoring",
                 font=ctk.CTkFont(size=12),
                 text_color=T["subtext"]).pack(pady=(2, 28))

    for label, placeholder, attr in [
        ("Student ID", "e.g. STU-001", "sid"),
        ("Exam ID",    "e.g. EXAM-AI-2024", "eid"),
    ]:
        ctk.CTkLabel(center, text=label, font=ctk.CTkFont(size=13),
                     text_color=T["text"], anchor="w").pack(fill="x", padx=52)
        e = ctk.CTkEntry(center, placeholder_text=placeholder,
                          height=42, font=ctk.CTkFont(size=13),
                          fg_color=T["card"], border_color=T["border"])
        e.pack(fill="x", padx=52, pady=(4, 16))
        if attr == "sid":
            sid_entry = e
        else:
            eid_entry = e

    login_err = ctk.CTkLabel(center, text="", font=ctk.CTkFont(size=11),
                              text_color=T["red"])
    login_err.pack()

    def on_login():
        sid = sid_entry.get().strip()
        eid = eid_entry.get().strip()
        if not sid or not eid:
            login_err.configure(text="⚠  Please fill in both fields.")
            return
        state["student_id"] = sid
        state["exam_id"] = eid
        login_err.configure(text="")
        show_page("camera_check")
        start_camera_preview()

    ctk.CTkButton(center, text="Continue  →", height=46,
                  fg_color=T["accent"], hover_color="#5248d4",
                  font=ctk.CTkFont(size=14, weight="bold"),
                  command=on_login).pack(fill="x", padx=52, pady=(8, 32))

    # ══════════════════════════════════════════════════════════
    # PAGE 2 — CAMERA CHECK
    # ══════════════════════════════════════════════════════════
    cam_page = ctk.CTkFrame(container, fg_color=T["bg"])
    pages["camera_check"] = cam_page

    ctk.CTkLabel(cam_page, text="Camera Verification & Calibration",
                 font=ctk.CTkFont("Georgia", 22, "bold"),
                 text_color=T["accent"]).pack(pady=(28, 2))
    ctk.CTkLabel(cam_page,
                 text="Ensure your face is clearly visible in the frame before starting the exam.",
                 font=ctk.CTkFont(size=13), text_color=T["subtext"]).pack(pady=(0, 16))

    cam_body = ctk.CTkFrame(cam_page, fg_color="transparent")
    cam_body.pack(fill="both", expand=True, padx=32, pady=(0, 16))

    cam_preview_lbl = ctk.CTkLabel(cam_body, text="📷\n\nInitialising camera...",
                                    font=ctk.CTkFont(size=15),
                                    text_color=T["subtext"],
                                    width=500, height=375,
                                    fg_color=T["card"], corner_radius=14)
    cam_preview_lbl.pack(side="left")

    cam_right = ctk.CTkFrame(cam_body, fg_color=T["panel"], corner_radius=16, width=340)
    cam_right.pack(side="right", fill="y", padx=(24, 0))
    cam_right.pack_propagate(False)

    ctk.CTkLabel(cam_right, text="System Checklist",
                 font=ctk.CTkFont(size=15, weight="bold"),
                 text_color=T["text"]).pack(pady=(24, 10))

    check_labels = {}
    for c in ["Camera Connected", "Face Detected", "Lighting OK", "Single Person"]:
        row = ctk.CTkFrame(cam_right, fg_color=T["card"], corner_radius=8)
        row.pack(fill="x", padx=16, pady=4)
        lbl = ctk.CTkLabel(row, text=f"⏳  {c}", font=ctk.CTkFont(size=12),
                            text_color=T["subtext"], anchor="w")
        lbl.pack(fill="x", padx=12, pady=10)
        check_labels[c] = lbl

    cam_msg_lbl = ctk.CTkLabel(cam_right, text="Checking...",
                                font=ctk.CTkFont(size=12),
                                text_color=T["orange"], wraplength=290)
    cam_msg_lbl.pack(pady=12, padx=12)

    start_exam_btn = ctk.CTkButton(cam_right, text="▶  Start Exam",
                                    height=46, fg_color=T["green"],
                                    hover_color="#00a854",
                                    font=ctk.CTkFont(size=14, weight="bold"),
                                    state="disabled",
                                    command=lambda: begin_exam())
    start_exam_btn.pack(fill="x", padx=16, pady=(4, 8))

    ctk.CTkButton(cam_right, text="← Back", height=36,
                  fg_color=T["card"], hover_color=T["border"],
                  font=ctk.CTkFont(size=12),
                  command=lambda: (stop_camera_preview(), show_page("login"))
                  ).pack(fill="x", padx=16, pady=(0, 24))

    cam_preview_running = [False]
    cam_preview_after   = [None]

    def start_camera_preview():
        cam_preview_running[0] = True
        _cam_preview_tick()

    def stop_camera_preview():
        cam_preview_running[0] = False
        if cam_preview_after[0]:
            root.after_cancel(cam_preview_after[0])
            cam_preview_after[0] = None

    def _cam_preview_tick():
        if not cam_preview_running[0]:
            return
        frame = cam.get_frame()

        def set_check(name, ok, warn=False):
            icon = "✅" if ok else ("⚠️" if warn else "❌")
            col = T["green"] if ok else (T["orange"] if warn else T["red"])
            check_labels[name].configure(text=f"{icon}  {name}", text_color=col)

        if frame is not None:
            state["last_frame"] = frame
            small = cv2.resize(frame, (500, 375))
            rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
            img = Image.fromarray(rgb)
            imgtk = ctk.CTkImage(light_image=img, dark_image=img, size=(500, 375))
            cam_preview_lbl.configure(image=imgtk, text="")
            cam_preview_lbl._image = imgtk

            fp, fc, lc, _ = detector.detect(frame)
            set_check("Camera Connected", True)
            set_check("Face Detected", fp)
            set_check("Lighting OK", fp)
            set_check("Single Person", fc <= 1, warn=(fc > 1))

            all_ok = fp and fc <= 1
            state["camera_ok"] = all_ok
            start_exam_btn.configure(state="normal" if all_ok else "disabled")
            cam_msg_lbl.configure(
                text="✅ All checks passed! Ready to start the exam." if all_ok
                else ("⚠ Multiple faces detected — only you should be visible." if fc > 1
                      else "⚠ No face detected. Adjust camera position."),
                text_color=T["green"] if all_ok else T["orange"]
            )
        else:
            set_check("Camera Connected", False)
            cam_msg_lbl.configure(
                text="❌ No camera detected. Connect a webcam to proceed.",
                text_color=T["red"])
            state["camera_ok"] = False
            start_exam_btn.configure(state="disabled")

        cam_preview_after[0] = root.after(80, _cam_preview_tick)

    def begin_exam():
        if not state["camera_ok"]:
            messagebox.showwarning("Camera", "Camera checks failed. Please fix before starting.")
            return
        frame = cam.get_frame()
        if frame:
            detector.calibrate(frame)
        stop_camera_preview()
        sid = create_exam_session(state["student_id"], state["exam_id"])
        state["session_id"] = sid
        state["exam_active"] = True
        state["exam_start"]  = time.time()
        state["answers"]     = {}
        state["violations"]  = []
        engine.reset()
        show_page("exam")
        _setup_exam_ui()
        _start_monitoring()

    # ══════════════════════════════════════════════════════════
    # PAGE 3 — EXAM
    # ══════════════════════════════════════════════════════════
    exam_page = ctk.CTkFrame(container, fg_color=T["bg"])
    pages["exam"] = exam_page

    # Top bar
    topbar = ctk.CTkFrame(exam_page, fg_color=T["panel"], height=56, corner_radius=0)
    topbar.pack(fill="x")
    topbar.pack_propagate(False)

    ctk.CTkLabel(topbar, text="🎓  Online Examination  — AI Proctor Active",
                 font=ctk.CTkFont("Georgia", 15, "bold"),
                 text_color=T["accent"]).pack(side="left", padx=20)

    exam_info_lbl = ctk.CTkLabel(topbar, text="",
                                  font=ctk.CTkFont(size=12),
                                  text_color=T["subtext"])
    exam_info_lbl.pack(side="left", padx=6)

    topbar_right = ctk.CTkFrame(topbar, fg_color="transparent")
    topbar_right.pack(side="right", padx=16)

    risk_badge_lbl = ctk.CTkLabel(topbar_right, text="  Risk: Low  ",
                                   font=ctk.CTkFont(size=12, weight="bold"),
                                   text_color=T["green"],
                                   fg_color=T["card"], corner_radius=8)
    risk_badge_lbl.pack(side="right", padx=(6, 0))

    timer_lbl = ctk.CTkLabel(topbar_right, text="60:00",
                              font=ctk.CTkFont("Georgia", 20, "bold"),
                              text_color=T["orange"])
    timer_lbl.pack(side="right", padx=8)
    ctk.CTkLabel(topbar_right, text="Time Remaining:",
                 font=ctk.CTkFont(size=11),
                 text_color=T["subtext"]).pack(side="right")

    # Body
    exam_body = ctk.CTkFrame(exam_page, fg_color="transparent")
    exam_body.pack(fill="both", expand=True, padx=12, pady=10)

    # ── Left: question panel ──────────────────────────────────
    q_panel = ctk.CTkFrame(exam_body, fg_color=T["panel"], corner_radius=14)
    q_panel.pack(side="left", fill="both", expand=True, padx=(0, 10))

    q_scroll = ctk.CTkScrollableFrame(q_panel, fg_color="transparent")
    q_scroll.pack(fill="both", expand=True, padx=16, pady=16)

    q_num_lbl = ctk.CTkLabel(q_scroll, text="",
                              font=ctk.CTkFont(size=11), text_color=T["subtext"])
    q_num_lbl.pack(anchor="w")

    q_text_lbl = ctk.CTkLabel(q_scroll, text="",
                               font=ctk.CTkFont(size=14, weight="bold"),
                               text_color=T["text"],
                               wraplength=660, justify="left")
    q_text_lbl.pack(anchor="w", pady=(8, 4))

    q_marks_lbl = ctk.CTkLabel(q_scroll, text="",
                                font=ctk.CTkFont(size=11), text_color=T["accent"])
    q_marks_lbl.pack(anchor="w", pady=(0, 12))

    mcq_frame = ctk.CTkFrame(q_scroll, fg_color="transparent")
    mcq_var   = ctk.StringVar(value="")

    sa_frame = ctk.CTkFrame(q_scroll, fg_color="transparent")
    sa_box = ctk.CTkTextbox(sa_frame, height=200,
                             font=ctk.CTkFont(size=13),
                             fg_color=T["card"], text_color=T["text"],
                             border_color=T["border"], border_width=1)
    sa_box.pack(fill="x")
    ctk.CTkLabel(sa_frame, text="Write your answer above. Your response auto-saves on navigation.",
                 font=ctk.CTkFont(size=10), text_color=T["subtext"]).pack(anchor="w", pady=3)

    # Nav
    nav_bar = ctk.CTkFrame(q_panel, fg_color="transparent", height=56)
    nav_bar.pack(fill="x", padx=16, pady=(0, 12))
    nav_bar.pack_propagate(False)

    prev_btn = ctk.CTkButton(nav_bar, text="← Prev", width=110, height=38,
                              fg_color=T["card"], hover_color=T["border"],
                              font=ctk.CTkFont(size=13),
                              command=lambda: _nav(-1))
    prev_btn.pack(side="left")

    next_btn = ctk.CTkButton(nav_bar, text="Next →", width=110, height=38,
                              fg_color=T["accent"], hover_color="#5248d4",
                              font=ctk.CTkFont(size=13),
                              command=lambda: _nav(1))
    next_btn.pack(side="left", padx=8)

    submit_exam_btn = ctk.CTkButton(nav_bar, text="✓  Submit Exam", width=170, height=38,
                                     fg_color=T["green"], hover_color="#00a854",
                                     font=ctk.CTkFont(size=13, weight="bold"),
                                     command=lambda: _confirm_submit())
    submit_exam_btn.pack(side="right")

    # ── Right: monitor panel ──────────────────────────────────
    mon_panel = ctk.CTkFrame(exam_body, fg_color=T["panel"],
                              corner_radius=14, width=296)
    mon_panel.pack(side="right", fill="y")
    mon_panel.pack_propagate(False)

    ctk.CTkLabel(mon_panel, text="Live Monitor",
                 font=ctk.CTkFont(size=13, weight="bold"),
                 text_color=T["text"]).pack(pady=(14, 6))

    mon_cam_lbl = ctk.CTkLabel(mon_panel, text="📷",
                                width=264, height=198,
                                fg_color=T["card"], corner_radius=8,
                                font=ctk.CTkFont(size=30))
    mon_cam_lbl.pack(padx=16)

    # Violation counters card
    vc_card = ctk.CTkFrame(mon_panel, fg_color=T["card"], corner_radius=10)
    vc_card.pack(fill="x", padx=16, pady=10)
    ctk.CTkLabel(vc_card, text="Violations",
                 font=ctk.CTkFont(size=12, weight="bold"),
                 text_color=T["subtext"]).pack(anchor="w", padx=12, pady=(8, 2))

    viol_counter_lbls = {}
    for key, label in VIOL_DEFS:
        row = ctk.CTkFrame(vc_card, fg_color="transparent")
        row.pack(fill="x", padx=6)
        ctk.CTkLabel(row, text=label, font=ctk.CTkFont(size=11),
                     text_color=T["subtext"], anchor="w").pack(side="left", padx=6, pady=2)
        cnt_lbl = ctk.CTkLabel(row, text="0",
                                font=ctk.CTkFont(size=12, weight="bold"),
                                text_color=T["text"])
        cnt_lbl.pack(side="right", padx=10)
        viol_counter_lbls[key] = cnt_lbl
    ctk.CTkFrame(vc_card, height=6, fg_color="transparent").pack()

    # Risk card
    risk_card = ctk.CTkFrame(mon_panel, fg_color=T["card"], corner_radius=10)
    risk_card.pack(fill="x", padx=16, pady=(0, 10))
    ctk.CTkLabel(risk_card, text="Risk Score",
                 font=ctk.CTkFont(size=12, weight="bold"),
                 text_color=T["subtext"]).pack(anchor="w", padx=12, pady=(8, 0))
    risk_score_big = ctk.CTkLabel(risk_card, text="0",
                                   font=ctk.CTkFont("Georgia", 34, "bold"),
                                   text_color=T["green"])
    risk_score_big.pack()
    risk_level_lbl2 = ctk.CTkLabel(risk_card, text="Low Risk",
                                    font=ctk.CTkFont(size=12), text_color=T["green"])
    risk_level_lbl2.pack(pady=(0, 8))

    # Question nav grid
    ctk.CTkLabel(mon_panel, text="Question Navigator",
                 font=ctk.CTkFont(size=11), text_color=T["subtext"]).pack(anchor="w", padx=16)
    qnav_grid = ctk.CTkScrollableFrame(mon_panel, fg_color="transparent", height=120)
    qnav_grid.pack(fill="x", padx=16, pady=(2, 8))
    qnav_btns = []

    mon_after = [None]

    # ── Exam logic helpers ────────────────────────────────────

    def _setup_exam_ui():
        exam_info_lbl.configure(
            text=f"  {state['student_id']}  |  {state['exam_id']}"
        )
        for w in qnav_grid.winfo_children():
            w.destroy()
        qnav_btns.clear()
        cols = 5
        for i in range(len(EXAM_QUESTIONS)):
            r, c = i // cols, i % cols
            btn = ctk.CTkButton(qnav_grid, text=str(i+1),
                                 width=38, height=30,
                                 font=ctk.CTkFont(size=10),
                                 fg_color=T["card"],
                                 hover_color=T["border"],
                                 corner_radius=6,
                                 command=lambda idx=i: _jump(idx))
            btn.grid(row=r, column=c, padx=2, pady=2)
            qnav_btns.append(btn)
        state["current_q"] = 0
        _render_q(0)

    def _render_q(idx):
        q = EXAM_QUESTIONS[idx]
        n = len(EXAM_QUESTIONS)
        q_num_lbl.configure(text=f"Question {idx+1} of {n}  ({q['type'].replace('_', ' ').title()})")
        q_text_lbl.configure(text=q["question"])
        q_marks_lbl.configure(text=f"[{q['marks']} marks]")

        if q["type"] == "mcq":
            sa_frame.pack_forget()
            mcq_frame.pack(fill="x", anchor="w")
            for w in mcq_frame.winfo_children():
                w.destroy()
            saved = state["answers"].get(q["id"], "")
            mcq_var.set(saved)
            for key, text in q["options"].items():
                rb = ctk.CTkRadioButton(
                    mcq_frame,
                    text=f"  {key})  {text}",
                    variable=mcq_var, value=key,
                    font=ctk.CTkFont(size=13),
                    text_color=T["text"],
                    radiobutton_width=18, radiobutton_height=18,
                    fg_color=T["accent"]
                )
                rb.pack(anchor="w", pady=5)
        else:
            mcq_frame.pack_forget()
            sa_frame.pack(fill="x", anchor="w")
            sa_box.delete("1.0", "end")
            saved = state["answers"].get(q["id"], "")
            if saved:
                sa_box.insert("1.0", saved)

        for i, b in enumerate(qnav_btns):
            qid = EXAM_QUESTIONS[i]["id"]
            answered = qid in state["answers"]
            if i == idx:
                b.configure(fg_color=T["accent"])
            elif answered:
                b.configure(fg_color=T["green"])
            else:
                b.configure(fg_color=T["card"])

        prev_btn.configure(state="normal" if idx > 0 else "disabled")
        next_btn.configure(state="normal" if idx < n-1 else "disabled")

    def _save_current():
        q = EXAM_QUESTIONS[state["current_q"]]
        if q["type"] == "mcq":
            v = mcq_var.get()
            if v:
                state["answers"][q["id"]] = v
        else:
            v = sa_box.get("1.0", "end").strip()
            if v:
                state["answers"][q["id"]] = v

    def _nav(d):
        _save_current()
        new = state["current_q"] + d
        if 0 <= new < len(EXAM_QUESTIONS):
            state["current_q"] = new
            _render_q(new)

    def _jump(idx):
        _save_current()
        state["current_q"] = idx
        _render_q(idx)

    def _confirm_submit():
        _save_current()
        ans = len(state["answers"])
        tot = len(EXAM_QUESTIONS)
        if not messagebox.askyesno("Submit Exam",
                                    f"You have answered {ans} of {tot} questions.\n\n"
                                    f"Submit the exam now?"):
            return
        _submit_exam()

    def _submit_exam():
        state["exam_active"] = False
        if mon_after[0]:
            root.after_cancel(mon_after[0])

        duration = max(1, int((time.time() - state["exam_start"]) / 60))
        vc    = engine.get_violation_counts()
        rscore = engine.get_risk_score()
        rlevel = engine.get_risk_level()

        summary = ai_coach.generate_exam_summary(
            state["student_id"], state["exam_id"],
            duration, vc, rlevel, rscore
        )
        finalize_exam_session(
            state["session_id"], duration, rscore, rlevel,
            vc.get("face_missing", 0), vc.get("window_switch", 0),
            vc.get("looking_away", 0), vc.get("multiple_faces", 0),
            vc.get("inactivity", 0), state["answers"], summary
        )
        evidence_paths = [v[1] for v in state["violations"]]
        report_path = generate_exam_report(
            state["student_id"], state["exam_id"],
            duration, vc, rscore, rlevel, summary, evidence_paths
        )
        show_page("results")
        _render_results(duration, vc, rscore, rlevel, summary, report_path)

    # ── Monitoring loop ───────────────────────────────────────

    def _start_monitoring():
        _mon_tick()

    def _mon_tick():
        if not state["exam_active"]:
            return

        frame = cam.get_frame()
        if frame is not None:
            state["last_frame"] = frame
            s = cv2.resize(frame, (264, 198))
            rgb = cv2.cvtColor(s, cv2.COLOR_BGR2RGB)
            img = Image.fromarray(rgb)
            imgtk = ctk.CTkImage(light_image=img, dark_image=img, size=(264, 198))
            mon_cam_lbl.configure(image=imgtk, text="")
            mon_cam_lbl._image = imgtk
            fp, fc, lc, _ = detector.detect(frame)
        else:
            fp, fc, lc = False, 0, False

        act  = tracker.update()
        wact = win_tracker.is_study_window_active()

        prev_vc = dict(engine.get_violation_counts())
        engine.evaluate(fp, fc, lc, wact, act)
        new_vc = engine.get_violation_counts()

        for vtype in new_vc:
            if new_vc[vtype] > prev_vc.get(vtype, 0):
                evpath = ""
                if state["last_frame"] is not None:
                    evpath = save_evidence_frame(state["last_frame"], vtype)
                state["violations"].append((vtype, evpath))
                save_violation(state["session_id"], vtype, evpath)

        vc = engine.get_violation_counts()
        for key, lbl in viol_counter_lbls.items():
            cnt = vc.get(key, 0)
            lbl.configure(text=str(cnt),
                           text_color=T["red"] if cnt > 0 else T["text"])

        rs = engine.get_risk_score()
        rl = engine.get_risk_level()
        rc = engine.get_risk_color()
        risk_score_big.configure(text=str(rs), text_color=rc)
        risk_level_lbl2.configure(text=f"{rl} Risk", text_color=rc)
        risk_badge_lbl.configure(text=f"  Risk: {rl}  ", text_color=rc)

        elapsed   = int(time.time() - state["exam_start"])
        remaining = max(0, state["exam_duration"] * 60 - elapsed)
        rm, rs_   = remaining // 60, remaining % 60
        tcol = T["red"] if remaining < 300 else T["orange"]
        timer_lbl.configure(text=f"{rm:02d}:{rs_:02d}", text_color=tcol)

        if remaining == 0:
            messagebox.showinfo("Time's Up", "Exam time expired. Submitting now.")
            _submit_exam()
            return

        mon_after[0] = root.after(100, _mon_tick)

    # ══════════════════════════════════════════════════════════
    # PAGE 4 — RESULTS
    # ══════════════════════════════════════════════════════════
    results_outer = ctk.CTkFrame(container, fg_color=T["bg"])
    pages["results"] = results_outer

    results_scroll = ctk.CTkScrollableFrame(results_outer, fg_color="transparent")
    results_scroll.pack(fill="both", expand=True)

    def _render_results(duration, vc, rscore, rlevel, summary, report_path):
        for w in results_scroll.winfo_children():
            w.destroy()

        rc = (T["red"] if rlevel == "High"
              else T["orange"] if rlevel == "Medium"
              else T["green"])

        ctk.CTkLabel(results_scroll, text="✅  Exam Submitted Successfully",
                     font=ctk.CTkFont("Georgia", 24, "bold"),
                     text_color=T["green"]).pack(pady=(28, 4))
        ctk.CTkLabel(results_scroll,
                     text=f"Student: {state['student_id']}   |   Exam: {state['exam_id']}",
                     font=ctk.CTkFont(size=13), text_color=T["subtext"]).pack()

        # Risk banner
        banner = ctk.CTkFrame(results_scroll, fg_color=rc, corner_radius=12)
        banner.pack(fill="x", padx=60, pady=20)
        ctk.CTkLabel(banner,
                     text=f"INTEGRITY RISK LEVEL: {rlevel.upper()}   |   RISK SCORE: {rscore}",
                     font=ctk.CTkFont("Georgia", 18, "bold"),
                     text_color="white").pack(pady=14)

        # Stats row
        stats_row = ctk.CTkFrame(results_scroll, fg_color="transparent")
        stats_row.pack(fill="x", padx=60, pady=(0, 16))

        def _scard(parent, label, val, color):
            c = ctk.CTkFrame(parent, fg_color=T["card"], corner_radius=12)
            c.pack(side="left", expand=True, fill="x", padx=6)
            ctk.CTkLabel(c, text=label, font=ctk.CTkFont(size=11),
                         text_color=T["subtext"]).pack(pady=(12, 2))
            ctk.CTkLabel(c, text=str(val),
                         font=ctk.CTkFont("Georgia", 26, "bold"),
                         text_color=color).pack(pady=(0, 12))

        _scard(stats_row, "Duration", f"{duration}m", T["text"])
        _scard(stats_row, "Questions Answered",
               f"{len(state['answers'])}/{len(EXAM_QUESTIONS)}", T["accent"])
        total_v = sum(vc.values())
        _scard(stats_row, "Total Violations", str(total_v),
               T["red"] if total_v > 0 else T["green"])
        _scard(stats_row, "Evidence Saved",
               str(len([v for v in state["violations"] if v[1]])), T["orange"])

        # Violation breakdown
        vbc = ctk.CTkFrame(results_scroll, fg_color=T["panel"], corner_radius=14)
        vbc.pack(fill="x", padx=60, pady=(0, 16))
        ctk.CTkLabel(vbc, text="Violation Breakdown",
                     font=ctk.CTkFont(size=14, weight="bold"),
                     text_color=T["text"]).pack(anchor="w", padx=20, pady=(16, 8))
        for key, label in VIOL_DEFS:
            cnt = vc.get(key, 0)
            row = ctk.CTkFrame(vbc, fg_color=T["card"], corner_radius=8)
            row.pack(fill="x", padx=20, pady=3)
            ctk.CTkLabel(row, text=label, font=ctk.CTkFont(size=12),
                         text_color=T["text"], anchor="w").pack(side="left", padx=12, pady=8)
            ctk.CTkLabel(row, text=str(cnt),
                         font=ctk.CTkFont(size=13, weight="bold"),
                         text_color=T["red"] if cnt > 0 else T["green"]
                         ).pack(side="right", padx=20)
        ctk.CTkFrame(vbc, height=10, fg_color="transparent").pack()

        # AI summary
        if summary:
            ai_c = ctk.CTkFrame(results_scroll, fg_color=T["panel"], corner_radius=14)
            ai_c.pack(fill="x", padx=60, pady=(0, 16))
            ctk.CTkLabel(ai_c, text="🤖  AI Integrity Analysis",
                         font=ctk.CTkFont(size=14, weight="bold"),
                         text_color=T["accent"]).pack(anchor="w", padx=20, pady=(16, 6))
            ctk.CTkLabel(ai_c, text=summary,
                         font=ctk.CTkFont(size=12), text_color=T["text"],
                         wraplength=880, justify="left").pack(anchor="w", padx=20, pady=(0, 16))

        # Action buttons
        btn_row = ctk.CTkFrame(results_scroll, fg_color="transparent")
        btn_row.pack(pady=16)

        def _open_report():
            import subprocess, sys
            try:
                if sys.platform == "win32":
                    os.startfile(report_path)
                elif sys.platform == "darwin":
                    subprocess.call(["open", report_path])
                else:
                    subprocess.call(["xdg-open", report_path])
            except Exception as e:
                messagebox.showinfo("Report", f"Saved at:\n{report_path}")

        ctk.CTkButton(btn_row, text="📄  Open PDF Report",
                      width=200, height=44,
                      fg_color=T["accent"], hover_color="#5248d4",
                      font=ctk.CTkFont(size=13, weight="bold"),
                      command=_open_report).pack(side="left", padx=8)

        ctk.CTkButton(btn_row, text="📋  Session History",
                      width=180, height=44,
                      fg_color=T["card"], hover_color=T["border"],
                      font=ctk.CTkFont(size=13),
                      command=lambda: show_page("history")).pack(side="left", padx=8)

        ctk.CTkButton(btn_row, text="↩  New Exam",
                      width=140, height=44,
                      fg_color=T["green"], hover_color="#00a854",
                      font=ctk.CTkFont(size=13, weight="bold"),
                      command=_restart).pack(side="left", padx=8)

        ctk.CTkLabel(results_scroll,
                     text=f"Report saved to: {report_path}",
                     font=ctk.CTkFont(size=10), text_color=T["subtext"]).pack(pady=(0, 30))

    def _restart():
        sid_entry.delete(0, "end")
        eid_entry.delete(0, "end")
        show_page("login")

    # ══════════════════════════════════════════════════════════
    # PAGE 5 — HISTORY
    # ══════════════════════════════════════════════════════════
    history_page = ctk.CTkFrame(container, fg_color=T["bg"])
    pages["history"] = history_page

    ctk.CTkLabel(history_page, text="Exam Session History",
                 font=ctk.CTkFont("Georgia", 22, "bold"),
                 text_color=T["accent"]).pack(anchor="w", padx=24, pady=(20, 4))

    ctk.CTkButton(history_page, text="← Back to Login",
                  width=160, height=36,
                  fg_color=T["card"], hover_color=T["border"],
                  font=ctk.CTkFont(size=12),
                  command=lambda: show_page("login")).pack(anchor="w", padx=24, pady=(0, 8))

    hist_scroll_f = ctk.CTkScrollableFrame(history_page, fg_color="transparent")
    hist_scroll_f.pack(fill="both", expand=True, padx=24, pady=(0, 16))

    def load_history():
        for w in hist_scroll_f.winfo_children():
            w.destroy()
        sessions = get_exam_sessions(100)
        if not sessions:
            ctk.CTkLabel(hist_scroll_f, text="No exam sessions recorded yet.",
                         font=ctk.CTkFont(size=14), text_color=T["subtext"]).pack(pady=40)
            return
        hcols = [("Student ID", 120), ("Exam ID", 120), ("Date", 110),
                 ("Duration", 90), ("Risk Level", 100), ("Score", 80), ("Violations", 100)]
        hdr = ctk.CTkFrame(hist_scroll_f, fg_color=T["panel"], corner_radius=10)
        hdr.pack(fill="x", pady=(0, 4))
        for col, w in hcols:
            ctk.CTkLabel(hdr, text=col, width=w,
                         font=ctk.CTkFont(size=11, weight="bold"),
                         text_color=T["subtext"], anchor="w").pack(side="left", padx=8, pady=8)
        for s in sessions:
            row = ctk.CTkFrame(hist_scroll_f, fg_color=T["card"], corner_radius=8)
            row.pack(fill="x", pady=2)
            rc2 = (T["red"] if s["risk_level"] == "High"
                   else T["orange"] if s["risk_level"] == "Medium"
                   else T["green"])
            tv = (s["face_missing_count"] + s["window_switch_count"] +
                  s["looking_away_count"] + s["multiple_faces_count"] +
                  s["inactivity_count"])
            for val, w, col2 in [
                (s["student_id"],        120, T["text"]),
                (s["exam_id"],           120, T["text"]),
                (s["created_at"][:10],   110, T["subtext"]),
                (f"{s['duration_mins']}m", 90, T["text"]),
                (s["risk_level"],         100, rc2),
                (str(s["risk_score"]),     80, rc2),
                (str(tv),                 100, T["red"] if tv > 0 else T["green"]),
            ]:
                ctk.CTkLabel(row, text=val, width=w,
                             font=ctk.CTkFont(size=11),
                             text_color=col2, anchor="w").pack(side="left", padx=8, pady=6)

    # ── Close handler ─────────────────────────────────────────
    def _on_close():
        state["exam_active"] = False
        stop_camera_preview()
        if mon_after[0]:
            root.after_cancel(mon_after[0])
        tracker.stop()
        cam.release()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", _on_close)

    show_page("login")
    root.mainloop()
