class FocusEngine:
    def __init__(self):
        self.reset()

    def evaluate(self, activity_active, window_active,
                 face_present=None, looking_center=None, head_turn=None):
        frame_score = 0
        self.total_frames += 1

        # --- ACTIVITY (always tracked) ---
        if activity_active:
            frame_score += 3
            self.activity_active_frames += 1
        else:
            frame_score -= 3

        # --- WINDOW (always tracked) ---
        if window_active:
            frame_score += 2
            self.window_active_frames += 1
        else:
            frame_score -= 2

        # --- CAMERA SIGNALS (optional) ---
        if face_present is not None:
            if face_present:
                frame_score += 2
                self.face_frames += 1
            else:
                frame_score -= 4

        if looking_center is not None:
            if looking_center:
                frame_score += 2
                self.eye_center_frames += 1
            else:
                frame_score -= 2

        if head_turn is not None:
            if head_turn:
                frame_score -= 2
                self.head_turn_frames += 1

        self.score += frame_score
        self.history.append(frame_score)

        if frame_score >= 5:
            return "Focused", "#00d26a"
        elif frame_score >= 1:
            return "Moderate", "#f5a623"
        else:
            return "Distracted", "#ff4757"

    def get_focus_percentage(self):
        if not self.history:
            return 0
        positive = sum(1 for h in self.history if h > 0)
        return int((positive / len(self.history)) * 100)

    def get_detailed_stats(self):
        if self.total_frames == 0:
            return {}
        stats = {
            "Activity Active %": int((self.activity_active_frames / self.total_frames) * 100),
            "Window Active %": int((self.window_active_frames / self.total_frames) * 100),
        }
        if self.face_frames > 0 or self.total_frames > 0:
            stats["Face Presence %"] = int((self.face_frames / self.total_frames) * 100)
            stats["Eye Alignment %"] = int((self.eye_center_frames / self.total_frames) * 100)
            stats["Head Stability %"] = int(
                ((self.total_frames - self.head_turn_frames) / self.total_frames) * 100
            )
        return stats

    def reset(self):
        self.score = 0
        self.history = []
        self.total_frames = 0
        self.face_frames = 0
        self.eye_center_frames = 0
        self.head_turn_frames = 0
        self.window_active_frames = 0
        self.activity_active_frames = 0
