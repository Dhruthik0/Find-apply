#!/usr/bin/env python3
"""Shared configuration and path loader for job application runners."""
import copy
import json
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.environ.get("JOB_APPLY_CONFIG") or os.path.join(BASE_DIR, "config.json")

DEFAULT_CONFIG = {
    "candidate": {
        "first_name": "YourFirstName",
        "last_name": "YourLastName",
        "full_name": "YourFirstName YourLastName",
        "preferred_name": "YourFirstName",
        "email": "you@example.com",
        "phone": "9999999999",
        "phone_country_code": "+91",
        "address": "Bengaluru",
        "city": "Bengaluru",
        "country": "India",
        "location": "Bengaluru, India",
        "postcode": "560001",
        "linkedin_url": "https://www.linkedin.com/in/your-handle",
        "github_url": "https://github.com/your-handle",
        "portfolio_url": "https://github.com/your-handle",
        "university": "Your University / Institute of Technology",
        "degree": "Bachelor of Engineering",
        "major": "Computer Science & Engineering",
        "graduation_start_year": "2022",
        "graduation_start_month": "12",
        "graduation_year": "2026",
        "graduation_end_month": "08",
        "graduation_date": "08/01/2026",
        "cgpa": "8.5",
        "percentage": "85",
        "experience_years": "1",
        "current_company": "Student / Fresher",
        "current_title": "Software Engineering Intern",
        "headline": "Software Engineer | B.Tech CSE (2026)",
        "summary": (
            "B.Tech Computer Science graduate (Class of 2026) with ~1 year of software "
            "internship experience building Full-Stack, Python, TypeScript, React, Node.js, "
            "and AI systems. Available immediately."
        ),
        "cover_letter": (
            "I am a B.Tech Computer Science & Engineering student (Class of 2026) with "
            "hands-on internship experience in Python, TypeScript, React, Node.js, FastAPI, "
            "SQL, and AI/ML. I am available immediately and excited to contribute to your engineering team."
        ),
        "ai_tools_answer": (
            "I actively use AI coding assistants daily for full-stack engineering, API design, and automated testing."
        ),
        "why_join_answer": (
            "I am excited by your engineering standards, product mission, and the opportunity to build scalable systems."
        ),
        "expected_ctc_inr": "800000",
        "expected_ctc_display": "8,00,000 INR",
        "expected_ctc_lpa": "8",
        "expected_stipend_inr": "15000",
        "current_ctc_inr": "0",
        "notice_period_days": "0",
        "notice_period_text": "Immediate",
        "referral_source": "LinkedIn",
        "gender_preference": "decline",
        "resume_filename": "resume.pdf",
        "resume_upload_name": "Candidate_Resume.pdf",
        "cover_letter_upload_name": "Candidate_Cover_Letter.pdf",
        "transcript_upload_name": "Candidate_Transcript.pdf",
    },
    "automation": {
        "target_total": 3000,
        "gmail_cli": ["gmail"],
        "preferred_cities": ["bengaluru", "bangalore", "remote", "hybrid"],
    },
}


def _deep_merge(base, override):
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config():
    """Load config.json merged over DEFAULT_CONFIG."""
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            user_cfg = json.load(f)
        return _deep_merge(DEFAULT_CONFIG, user_cfg)
    return copy.deepcopy(DEFAULT_CONFIG)


_CFG = load_config()
CANDIDATE = _CFG["candidate"]
AUTOMATION = _CFG["automation"]

APPLIED_CSV = os.path.join(BASE_DIR, "applied.csv")
CANONICAL_CSV = os.path.join(BASE_DIR, "applied_canonical.csv")
EXTRA_BOARDS_FILE = os.path.join(BASE_DIR, "extra_startup_boards.json")
HISTORY_FILE = os.path.join(BASE_DIR, "watchdog_history.json")
LOG_FILE = os.path.join(BASE_DIR, "orchestrator_watchdog.log")
LINKEDIN_PAUSE_FILE = os.path.join(BASE_DIR, ".linkedin_pause_until")
RESUME_PATH = os.path.join(BASE_DIR, CANDIDATE.get("resume_filename", "resume.pdf"))
TARGET_TOTAL = int(AUTOMATION.get("target_total", 3000))


def script_path(filename):
    """Resolve a script path relative to the workspace root."""
    return os.path.join(BASE_DIR, filename)


def require_config():
    """Warn clearly if config.json has not been created yet."""
    if not os.path.exists(CONFIG_PATH):
        print(
            f"[Config] Warning: {CONFIG_PATH} not found. "
            "Copy config.example.json to config.json and fill in your details."
        )
