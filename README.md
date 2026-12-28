# AI-Based Online Exam Proctoring System

Converted from: Smart Study – Student Focus Analyzer

---

## Project Structure

```
exam_proctor/
├── main.py                      ← Entry point (changed to launch exam_app)
├── requirements.txt             ← Updated dependencies
├── evidence/                    ← Violation screenshots saved here
├── reports/                     ← PDF exam integrity reports saved here
├── data/                        ← SQLite database (study.db)
│
├── core/
│   ├── camera.py                ← UNCHANGED – OpenCV camera wrapper
│   ├── face_detector.py         ← EXTENDED – now detects multiple faces (face_count)
│   ├── activity_tracker.py      ← UNCHANGED – pynput keyboard/mouse tracking
│   ├── window_tracker.py        ← UNCHANGED – pygetwindow active window check
│   ├── proctor_engine.py        ← NEW – replaces focus_engine; tracks violations + risk score
│   ├── database.py              ← EXTENDED – added exam_sessions table + save/get helpers
│   ├── ai_coach.py              ← EXTENDED – added generate_exam_summary() for Gemini
│   ├── report_generator.py      ← EXTENDED – added generate_exam_report() with evidence images
│   └── focus_engine.py          ← KEPT (original, not used by exam app)
│
└── ui/
    ├── exam_app.py              ← NEW – full 4-screen exam UI
    └── dashboard.py             ← KEPT (original study dashboard, not used by exam app)
```

---

## How to Run

```bash
pip install -r requirements.txt
python main.py
```

---

## Screens

1. **Login** – Enter Student ID and Exam ID
2. **Camera Check** – Live preview; exam cannot start without a detected face
3. **Exam Interface** – 8 questions (MCQ + short answer), 30-minute timer, live proctoring badge
4. **Results** – Violation summary, risk level, AI analysis, evidence thumbnails, PDF report

---

## Risk Score Formula

```
risk = (face_missing × 10) + (window_switch × 5) + (looking_away × 3)
     + (multiple_faces × 15) + (inactivity × 2)

0–19  → Low Risk   (green)
20–49 → Medium Risk (amber)
50+   → High Risk   (red)
```

---

## Evidence Screenshots

Saved automatically to `evidence/` on every violation event:

```
evidence/
  violation_face_missing_10_25_01.png
  violation_window_switch_10_31_15.png
  violation_multi_face_10_45_30.png
```

---

## Gemini AI Integration

Add your API key to the database settings:

```python
from core.database import set_setting
set_setting('gemini_api_key', 'YOUR_KEY_HERE')
```

Or set it in the original dashboard's Settings panel.

---

## Module Change Summary

| Module               | Status    | Change                                      |
|----------------------|-----------|---------------------------------------------|
| camera.py            | UNCHANGED | No changes needed                           |
| face_detector.py     | EXTENDED  | max_num_faces=4; returns face_count         |
| activity_tracker.py  | UNCHANGED | No changes needed                           |
| window_tracker.py    | UNCHANGED | No changes needed                           |
| focus_engine.py      | KEPT      | Original preserved; superseded by proctor  |
| proctor_engine.py    | NEW       | Violation tracking + risk score + evidence  |
| database.py          | EXTENDED  | Added exam_sessions table                   |
| ai_coach.py          | EXTENDED  | Added generate_exam_summary()               |
| report_generator.py  | EXTENDED  | Added generate_exam_report() with images    |
| ui/exam_app.py       | NEW       | Full 4-screen exam proctoring UI            |
| main.py              | MODIFIED  | Now launches exam_app instead of dashboard  |
