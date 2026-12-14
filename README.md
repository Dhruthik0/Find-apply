# Autonomous Job Application Automation (macOS + Chrome)

Automated job discovery, strict early-career filtering (`0-2 YOE`, tech roles only, `<=48h` recency, paid only, early-stage startups & product companies), and multi-portal Chrome application runners.

## Prerequisites

- **macOS** (uses `osascript` / AppleScript to drive tabs in Google Chrome)
- **Google Chrome** with **View → Developer → Allow JavaScript from Apple Events** enabled
- **Python 3.10+**

## Setup for a New User

1. **Install Python dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

2. **Create your personal config** (gitignored):
   ```bash
   cp config.example.json config.json
   cp profile.example.md profile.md
   ```
   Edit `config.json` with your name, email, phone, LinkedIn, GitHub, university, graduation year, CTC expectations, and resume upload filename.

3. **Add your resume PDF** (gitignored):
   Place your resume at `resume.pdf` in the repository root (or update `resume_filename` in `config.json`).

4. **Initialize Chrome window & sign into portals**:
   ```bash
   python3 chrome_tab_manager.py
   ```
   This opens a dedicated 10-tab Google Chrome window. Log into your accounts on LinkedIn (Tab 1), Wellfound (Tab 3), Unstop (Tab 5), Naukri (Tab 8), Foundit (Tab 9), and Internshala/Cutshort/Indeed as needed. Direct ATS portals (Ashby, Greenhouse, Lever, Workable) work without portal login.

5. **Run the orchestrator** (or individual platform scripts):
   ```bash
   python3 orchestrator_to_3000.py
   ```
   Individual runners can also be invoked directly:
   - `python3 harvest_ashby_and_greenhouse.py` (populates `/tmp/vetted_*_today.json` queues from `extra_startup_boards.json` + built-in boards)
   - `python3 run_ashby_today.py`
   - `python3 apply_vetted_greenhouse.py`
   - `python3 lever_batch16_runner.py`
   - `python3 run_workable_today.py`
   - `python3 run_wellfound_today.py`
   - `python3 unstop_perfect_harvester.py`
   - `python3 run_internshala_today.py`
   - `python3 run_foundit_today.py`
   - `python3 run_naukri_today.py`
   - `python3 linkedin_fast_batch15.py`
   - `python3 run_cutshort_today.py`
   - `python3 run_indeed_today.py`
   - `python3 watchdog_1hr.py` (health check / auto-restart helper)

## Output & Personal Files (All Gitignored)

- `applied.csv` / `applied_canonical.csv` — Application tracking log (`date,company,title,url,score,status,source`)
- `config.json` & `profile.md` — Your private candidate profile
- `resume.pdf` — Your resume
- `orchestrator_watchdog.log` & `watchdog_history.json` — Runtime logs

## Optional OTP Helper

`otp_helper.py` checks email OTP codes via a configured `gmail` CLI (`automation.gmail_cli` in `config.json`). If not configured or signed in, it skips OTP polling cleanly without blocking.
