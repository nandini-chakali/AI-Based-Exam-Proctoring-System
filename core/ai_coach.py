"""
ai_coach.py  (extended for exam proctoring)
Original study-tip logic is kept; adds generate_exam_summary() for proctoring reports.
"""
import threading


class AICoach:
    def __init__(self, api_key=""):
        self.api_key   = api_key
        self.available = False
        self._last_tip = "Exam monitoring is active."
        self._tip_callback = None
        if api_key:
            self._init_gemini()

    def _init_gemini(self):
        try:
            import google.generativeai as genai
            genai.configure(api_key=self.api_key)
            self.model = genai.GenerativeModel("gemini-1.5-flash")
            self.available = True
        except Exception:
            self.available = False

    def set_api_key(self, key):
        self.api_key = key
        self._init_gemini()

    def set_tip_callback(self, cb):
        self._tip_callback = cb

    # ── Original study-tip helper (kept for backwards compat) ─────
    def get_realtime_tip(self, focus_pct, status, subject, session_mins, distraction_count):
        if not self.available:
            return self._fallback_tip(focus_pct, status)
        prompt = (
            f"You are a friendly AI study coach. Student is studying '{subject}' for {session_mins} minutes. "
            f"Current focus: {focus_pct}%, status: {status}, distractions: {distraction_count}. "
            f"Give ONE short (max 20 words), encouraging, actionable tip. No emojis. Be specific."
        )
        threading.Thread(target=self._fetch_tip, args=(prompt,), daemon=True).start()
        return self._last_tip

    def _fetch_tip(self, prompt):
        try:
            response = self.model.generate_content(prompt)
            self._last_tip = response.text.strip()
            if self._tip_callback:
                self._tip_callback(self._last_tip)
        except Exception:
            pass

    def generate_session_report(self, subject, duration_mins, focus_pct, stats, history):
        if not self.available:
            return self._fallback_report(subject, duration_mins, focus_pct, stats)
        prompt = (
            f"Write a brief, encouraging study session report (3-4 sentences) for a student.\n"
            f"Subject: {subject}\nDuration: {duration_mins} minutes\n"
            f"Focus Score: {focus_pct}%\nStats: {stats}\n"
            f"Be specific, motivating, and suggest one improvement. No bullet points."
        )
        try:
            response = self.model.generate_content(prompt)
            return response.text.strip()
        except Exception:
            return self._fallback_report(subject, duration_mins, focus_pct, stats)

    # ── NEW: Exam integrity summary ───────────────────────────────
    def generate_exam_summary(self, student_id, exam_id, duration_mins,
                               violations: dict, risk_level: str) -> str:
        """
        Generate a professional AI summary of the exam integrity session.
        Falls back to a rule-based summary if Gemini is unavailable.
        """
        if not self.available:
            return self._fallback_exam_summary(violations, risk_level, duration_mins)

        prompt = (
            f"You are an exam integrity AI analyst. Write a professional 3-4 sentence summary "
            f"of an online exam proctoring session.\n"
            f"Student: {student_id} | Exam: {exam_id} | Duration: {duration_mins} minutes\n"
            f"Violations detected:\n"
            f"  Face Missing: {violations.get('face_missing', 0)}\n"
            f"  Multiple Faces: {violations.get('multiple_faces', 0)}\n"
            f"  Looking Away: {violations.get('looking_away', 0)}\n"
            f"  Window Switches: {violations.get('window_switch', 0)}\n"
            f"  Inactivity Events: {violations.get('inactivity', 0)}\n"
            f"Overall Risk Level: {risk_level}\n"
            f"Be factual, professional, and objective. Do not accuse. No bullet points."
        )
        try:
            response = self.model.generate_content(prompt)
            return response.text.strip()
        except Exception:
            return self._fallback_exam_summary(violations, risk_level, duration_mins)

    def _fallback_exam_summary(self, violations, risk_level, duration_mins):
        fm  = violations.get('face_missing', 0)
        mf  = violations.get('multiple_faces', 0)
        la  = violations.get('looking_away', 0)
        ws  = violations.get('window_switch', 0)
        ina = violations.get('inactivity', 0)
        total = fm + mf + la + ws + ina

        if total == 0:
            return (f"The student completed the {duration_mins}-minute exam with no detected violations. "
                    f"Camera presence was maintained throughout and no suspicious activity was observed. "
                    f"The session has been assessed as {risk_level} Risk.")
        parts = []
        if fm:   parts.append(f"face was missing {fm} time(s)")
        if mf:   parts.append(f"multiple faces were detected {mf} time(s)")
        if la:   parts.append(f"the student looked away {la} time(s)")
        if ws:   parts.append(f"window switching occurred {ws} time(s)")
        if ina:  parts.append(f"extended inactivity was noted {ina} time(s)")
        summary = ", ".join(parts)
        return (f"During the {duration_mins}-minute exam session, the monitoring system detected "
                f"the following: {summary}. "
                f"The overall integrity assessment is {risk_level} Risk. "
                f"Evidence screenshots have been saved for review.")

    def _fallback_tip(self, focus_pct, status):
        if focus_pct >= 75:
            return "Great focus! Keep this momentum going."
        elif focus_pct >= 50:
            return "You're doing well. Try to minimize distractions."
        return "Take a deep breath and refocus on your material."

    def _fallback_report(self, subject, duration_mins, focus_pct, stats):
        grade = "excellent" if focus_pct >= 75 else "good" if focus_pct >= 50 else "moderate"
        return (
            f"You studied {subject} for {duration_mins} minutes with {grade} focus ({focus_pct}%). "
            f"Your activity level was {stats.get('Activity Active %', 0)}% active. "
            f"{'Great session!' if focus_pct >= 60 else 'Try reducing distractions next time.'}"
        )
