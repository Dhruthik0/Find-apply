#!/usr/bin/env python3
import csv
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime

try:
    sys.stdout.reconfigure(line_buffering=True)
except Exception:
    pass

import config

APPLIED_CSV = config.APPLIED_CSV
CANONICAL_CSV = config.CANONICAL_CSV
TARGET_TOTAL = config.TARGET_TOTAL

STAGES = [
    ('Wellfound', config.script_path('run_wellfound_today.py'), 240),
    ('Harvester', config.script_path('harvest_ashby_and_greenhouse.py'), 150),
    ('Ashby', config.script_path('run_ashby_today.py'), 240),
    ('Greenhouse', config.script_path('apply_vetted_greenhouse.py'), 180),
    ('Lever', config.script_path('lever_batch16_runner.py'), 150),
    ('Workable', config.script_path('run_workable_today.py'), 150),
    ('Unstop', config.script_path('unstop_perfect_harvester.py'), 120),
    ('Internshala', config.script_path('run_internshala_today.py'), 150),
    ('Foundit', config.script_path('run_foundit_today.py'), 70),
    ('Naukri', config.script_path('run_naukri_today.py'), 75),
    ('LinkedIn', config.script_path('linkedin_fast_batch15.py'), 175),
]


def count_applied():
    count = 0
    if os.path.exists(APPLIED_CSV):
        with open(APPLIED_CSV, 'r', encoding='utf-8', errors='ignore') as f:
            for r in csv.reader(f):
                if len(r) >= 6 and r[5].strip() == 'applied':
                    count += 1
    return count


def main():
    print("=" * 70)
    print("🚀 TURBO MASTER JOB ORCHESTRATOR TO 3,000 APPLIED JOBS")
    print("🎯 Strict Filters: 0-2 YOE | Tech Roles Only | Paid Only | <=48h Recency")
    print("🛡️ Company Filter: Big Famous MNCs Skipped (Targeting Startups & SMEs)")
    print(f"⏰ Start Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)

    try:
        import chrome_tab_manager
        wid = chrome_tab_manager.get_job_window_id()
        print(f"🖥️ Connected to Dedicated Chrome Job Window ID: {wid}")
    except Exception as e:
        print(f"⚠️ Warning initializing Chrome Window: {e}")

    round_num = 1
    last_harvest_ts = 0
    while True:
        total = count_applied()
        remaining = TARGET_TOTAL - total
        print(f"\n{'#'*70}")
        print(f" ROUND {round_num} | Current Applied: {total} / {TARGET_TOTAL} | Remaining: {remaining}")
        print(f"{'#'*70}\n")

        if total >= TARGET_TOTAL:
            print("\n🎉🎉🎉 GRAND MILESTONE REACHED: 3,000 APPLIED JOBS! 🎉🎉🎉")
            break

        for name, script_path, stage_timeout in STAGES:
            total = count_applied()
            if total >= TARGET_TOTAL:
                break

            if name == 'Harvester':
                if time.time() - last_harvest_ts < 720:
                    continue
                last_harvest_ts = time.time()
            if name == 'LinkedIn':
                pause_file = config.LINKEDIN_PAUSE_FILE
                if os.path.exists(pause_file):
                    try:
                        if time.time() < float(open(pause_file).read().strip()):
                            continue
                    except Exception:
                        pass

            print(f"\n>>> [Stage: {name}] Invoking {os.path.basename(script_path)} (timeout {stage_timeout}s)...")
            try:
                subprocess.run([sys.executable, '-u', script_path], timeout=stage_timeout)
            except subprocess.TimeoutExpired:
                print(f"⚠️ Stage {name} reached rotation limit ({stage_timeout}s); advancing to next platform.")
            except Exception as e:
                print(f"⚠️ Stage {name} encountered error: {e}")

            new_total = count_applied()
            diff = new_total - total
            print(f">>> [Stage: {name}] Finished. Batch Added: +{diff}. Cumulative Total: {new_total} / {TARGET_TOTAL}\n")
            try:
                shutil.copyfile(APPLIED_CSV, CANONICAL_CSV)
            except Exception:
                pass
            time.sleep(2)

        round_num += 1
        time.sleep(3)


if __name__ == '__main__':
    main()
