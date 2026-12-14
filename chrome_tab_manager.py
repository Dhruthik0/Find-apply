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

def _osa_str(s):
    """Quote a Python string as an AppleScript string literal."""
    return '"' + str(s).replace('\\', '\\\\').replace('"', '\\"') + '"'


def _chrome_pid():
    try:
        out = subprocess.run(['pgrep', '-x', 'Google Chrome'], capture_output=True, text=True, timeout=5).stdout.split()
        return out[0] if out else ""
    except Exception:
        return ""


def check_window(wid):
    """'VALID', 'TOO_FEW_TABS', 'NOT_FOUND', or 'UNKNOWN' (osascript slow/failed: don't recreate)."""
    if not wid:
        return "NOT_FOUND"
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
        res = subprocess.run(['osascript', '-e', ascript], capture_output=True, text=True, timeout=10)
        out = res.stdout.strip()
        return out if out in ("VALID", "TOO_FEW_TABS", "NOT_FOUND") else "UNKNOWN"
    except Exception:
        return "UNKNOWN"


def _top_up_tabs(wid):
    ascript = f'''
    tell application "Google Chrome"
        repeat while (count of tabs of window id {wid}) < 10
            make new tab at end of tabs of window id {wid} with properties {{URL:"about:blank"}}
        end repeat
    end tell
    '''
    subprocess.run(['osascript', '-e', ascript], capture_output=True, text=True, timeout=15)


def create_job_window():
    urls_str = "{" + ", ".join(_osa_str(u) for u in INITIAL_URLS) + "}"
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
        wid = int(res.stdout.strip())
        with open(WINDOW_ID_FILE, 'w') as f:
            f.write(f"{wid} {_chrome_pid()}")
        print(f"[ChromeManager] Created dedicated Job Automation Window ID: {wid}")
        time.sleep(2)
        return wid
    except Exception as e:
        print(f"[ChromeManager] Error creating job window: {e}")
        return None


_WID = None  # cached for this process: avoids an extra osascript round-trip on every call


def get_job_window_id():
    global _WID
    if _WID:
        return _WID
    wid, saved_pid = None, ""
    try:
        with open(WINDOW_ID_FILE, 'r') as f:
            parts = f.read().split()
        if parts and parts[0].isdigit():
            wid = int(parts[0])
            saved_pid = parts[1] if len(parts) > 1 else ""
    except Exception:
        pass

    # Window ids restart when Chrome restarts, so an old id could point at one of your own windows.
    if wid and saved_pid and saved_pid != _chrome_pid():
        wid = None
    state = check_window(wid) if wid else "NOT_FOUND"
    if state == "TOO_FEW_TABS":
        _top_up_tabs(wid)
        state = "VALID"
    if state in ("VALID", "UNKNOWN"):
        _WID = wid
        return wid
    _WID = create_job_window()
    return _WID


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
            set URL to {_osa_str(url)}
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
            return (URL as text) & linefeed & (title as text)
        end tell
    end tell
    '''
    try:
        res = subprocess.run(['osascript', '-e', ascript], capture_output=True, text=True, timeout=5)
        url, _, title = res.stdout.rstrip("\n").partition("\n")
        return (title.strip(), url.strip())
    except Exception:
        return ("", "")

if __name__ == '__main__':
    wid = get_job_window_id()
    print(f"Verified Job Window ID: {wid}")
    for i in range(1, 11):
        t, u = get_tab_info(i)
        print(f"Tab {i}: {t[:40]} ({u[:50]})")
