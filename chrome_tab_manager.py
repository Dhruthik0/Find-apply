#!/usr/bin/env python3
import subprocess
import os
import time

WINDOW_ID_FILE = '/tmp/chrome_job_window_id.txt'

INITIAL_URLS = [
    "https://www.linkedin.com/jobs/",       # Tab 1: LinkedIn
    "about:blank",                           # Tab 2: Varoza / Spare
    "https://wellfound.com/jobs",           # Tab 3: Wellfound
    "about:blank",                           # Tab 4: Ashby
    "https://unstop.com/jobs",              # Tab 5: Unstop
    "about:blank",                           # Tab 6: Greenhouse
    "about:blank",                           # Tab 7: Spare
    "https://www.naukri.com/",               # Tab 8: Naukri
    "https://www.foundit.in/",              # Tab 9: Foundit
    "about:blank"                            # Tab 10: Spare
]

def check_window_valid(wid):
    if not wid:
        return False
    ascript = f'''
    tell application "Google Chrome"
        try
            set w to window id {wid}
            set c to count of tabs of w
            if c >= 10 then
                return "VALID"
            else
                return "TOO_FEW_TABS"
            end if
        on error
            return "NOT_FOUND"
        end try
    end tell
    '''
    try:
        res = subprocess.run(['osascript', '-e', ascript], capture_output=True, text=True, timeout=5)
        return res.stdout.strip() == "VALID"
    except Exception:
        return False

def create_job_window():
    urls_str = "{" + ", ".join([f'"{u}"' for u in INITIAL_URLS]) + "}"
    ascript = f'''
    tell application "Google Chrome"
        set jobWin to make new window
        set wid to id of jobWin
        set URL of tab 1 of window id wid to item 1 of {urls_str}
        repeat with i from 2 to 10
            set targetUrl to item i of {urls_str}
            make new tab at end of tabs of window id wid with properties {{URL:targetUrl}}
        end repeat
        return wid
    end tell
    '''
    try:
        res = subprocess.run(['osascript', '-e', ascript], capture_output=True, text=True, timeout=15)
        wid_str = res.stdout.strip()
        wid = int(wid_str)
        with open(WINDOW_ID_FILE, 'w') as f:
            f.write(str(wid))
        print(f"[ChromeManager] Created dedicated Job Automation Window ID: {wid}")
        time.sleep(2)
        return wid
    except Exception as e:
        print(f"[ChromeManager] Error creating job window: {e}")
        return None

def get_job_window_id():
    wid = None
    if os.path.exists(WINDOW_ID_FILE):
        try:
            with open(WINDOW_ID_FILE, 'r') as f:
                content = f.read().strip()
                if content.isdigit():
                    wid = int(content)
        except Exception:
            wid = None

    if wid and check_window_valid(wid):
        return wid

    # Otherwise create fresh window
    return create_job_window()

def run_tab_js(tab_idx, js_code, timeout=30):
    wid = get_job_window_id()
    if not wid:
        return ""
    
    tmp_path = f'/tmp/chrome_tab_{tab_idx}_exec_{os.getpid()}_{time.time_ns()}.js'
    try:
        with open(tmp_path, 'w', encoding='utf-8') as f:
            f.write(js_code)
    except Exception as e:
        print(f"[ChromeManager] Failed writing JS: {e}")
        return ""

    ascript = f'''
    set jsCode to (read POSIX file "{tmp_path}" as «class utf8»)
    tell application "Google Chrome"
        tell tab {tab_idx} of window id {wid}
            set r to execute javascript jsCode
            return r
        end tell
    end tell
    '''
    try:
        res = subprocess.run(['osascript', '-e', ascript], capture_output=True, text=True, timeout=timeout)
        return res.stdout.strip()
    except subprocess.TimeoutExpired:
        print(f"[ChromeManager] Tab {tab_idx} JS execution timed out ({timeout}s)")
        return ""
    except Exception as e:
        print(f"[ChromeManager] Tab {tab_idx} JS error: {e}")
        return ""
    finally:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except Exception:
            pass

def set_tab_url(tab_idx, url, timeout=15):
    wid = get_job_window_id()
    if not wid:
        return False
    ascript = f'''
    tell application "Google Chrome"
        tell tab {tab_idx} of window id {wid}
            set URL to "{url}"
        end tell
    end tell
    '''
    try:
        res = subprocess.run(['osascript', '-e', ascript], capture_output=True, text=True, timeout=timeout)
        return res.returncode == 0
    except Exception as e:
        print(f"[ChromeManager] Failed setting tab {tab_idx} URL: {e}")
        return False

def get_tab_info(tab_idx):
    wid = get_job_window_id()
    if not wid:
        return ("", "")
    ascript = f'''
    tell application "Google Chrome"
        tell tab {tab_idx} of window id {wid}
            return {{title, URL}}
        end tell
    end tell
    '''
    try:
        res = subprocess.run(['osascript', '-e', ascript], capture_output=True, text=True, timeout=5)
        parts = [p.strip() for p in res.stdout.strip().split(", ")]
        if len(parts) >= 2:
            return (parts[0], parts[1])
        return (res.stdout.strip(), "")
    except Exception:
        return ("", "")

if __name__ == '__main__':
    wid = get_job_window_id()
    print(f"Verified Job Window ID: {wid}")
    for i in range(1, 11):
        t, u = get_tab_info(i)
        print(f"Tab {i}: {t[:40]} ({u[:50]})")
