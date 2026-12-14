#!/usr/bin/env python3
import csv
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta

import config

APPLIED_CSV = config.APPLIED_CSV
HISTORY_FILE = config.HISTORY_FILE
ORCHESTRATOR_SCRIPT = config.script_path('orchestrator_to_3000.py')
LOG_FILE = config.LOG_FILE
TARGET_TOTAL = config.TARGET_TOTAL

def get_applied_count():
    count = 0
    if os.path.exists(APPLIED_CSV):
        with open(APPLIED_CSV, 'r', encoding='utf-8', errors='ignore') as f:
            for r in csv.reader(f):
                if len(r) >= 6 and r[5].strip() == 'applied':
                    count += 1
    return count

def check_orchestrator_running():
    try:
        res = subprocess.run(['pgrep', '-f', r'[Pp]ython.*orchestrator_to_3000\.py'], capture_output=True, text=True)
        pids = [p.strip() for p in res.stdout.split() if p.strip()]
        # Filter out current process PID
        my_pid = str(os.getpid())
        pids = [p for p in pids if p != my_pid]
        return len(pids) > 0, pids
    except Exception:
        return False, []

def restart_orchestrator():
    print("Restarting orchestrator_to_3000.py in background...")
    # A runner left over from a dead orchestrator would drive the same Chrome tab as the new one.
    from orchestrator_to_3000 import STAGES
    for _, script, _ in STAGES:
        subprocess.run(['pkill', '-TERM', '-f', script])
    time.sleep(2)
    with open(LOG_FILE, 'a') as log:
        proc = subprocess.Popen([sys.executable, '-u', ORCHESTRATOR_SCRIPT], stdin=subprocess.DEVNULL,
                                stdout=log, stderr=subprocess.STDOUT, cwd=config.BASE_DIR, start_new_session=True)
    print(f"Launched new orchestrator PID: {proc.pid}")
    return proc.pid

def run_health_check():
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    current_count = get_applied_count()
    remaining = TARGET_TOTAL - current_count
    
    # Load history
    history = []
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, 'r', encoding='utf-8') as f:
                history = json.load(f)
        except Exception:
            history = []

    last_record = history[-1] if history else None
    diff_last_check = current_count - last_record['count'] if last_record else 0
    
    is_running, pids = check_orchestrator_running()
    action = "NONE"

    if current_count >= TARGET_TOTAL:
        status_msg = f"TARGET REACHED: {current_count} >= {TARGET_TOTAL}"
    elif not is_running:
        status_msg = "ORCHESTRATOR_STALLED_OR_DOWN: Restarting now"
        new_pid = restart_orchestrator()
        action = f"RESTARTED (PID: {new_pid})"
        is_running = True
        pids = [str(new_pid)]
    else:
        status_msg = "ORCHESTRATOR_ACTIVE"

    report = {
        "timestamp": now_str,
        "count": current_count,
        "target": TARGET_TOTAL,
        "remaining": remaining,
        "diff_from_last": diff_last_check,
        "is_running": is_running,
        "pids": pids,
        "status": status_msg,
        "action": action
    }

    history.append(report)
    # Keep last 100 history records
    history = history[-100:]
    with open(HISTORY_FILE, 'w', encoding='utf-8') as f:
        json.dump(history, f, indent=2)

    return report

if __name__ == '__main__':
    rep = run_health_check()
    print("=" * 60)
    print("⏱️  HOURLY AUTOMATED HEALTH CHECK REPORT")
    print("=" * 60)
    print(f"Timestamp:       {rep['timestamp']}")
    print(f"Applied Count:   {rep['count']} / {rep['target']} (Remaining: {rep['remaining']})")
    print(f"Velocity:        +{rep['diff_from_last']} applications since last check")
    print(f"Orchestrator:    {'RUNNING (PID: ' + ', '.join(rep['pids']) + ')' if rep['is_running'] else 'STOPPED'}")
    print(f"Status:          {rep['status']}")
    print(f"Action Taken:    {rep['action']}")
    print("=" * 60)
