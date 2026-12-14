#!/usr/bin/env python3
import subprocess
import json
import re
import time
from datetime import datetime

import config

GMAIL_BIN = config.AUTOMATION.get('gmail_cli', ['gmail'])
CANDIDATE_EMAIL = config.CANDIDATE.get('email', 'your configured Gmail')

_AUTH_MISSING = False

def get_latest_otp(service_name=None, max_age_minutes=5):
    """
    Scans configured Gmail for recent OTP, verification code, or security code emails.
    Returns (code, message_id, subject) or None if not found.
    """
    global _AUTH_MISSING
    if _AUTH_MISSING:
        return None
    query = f'newer_than:{max_age_minutes}m ("security code" OR "verification code" OR "OTP" OR "confirmation code" OR "login code" OR "one-time password" OR "passcode")'
    if service_name:
        query += f' {service_name}'

    try:
        proc = subprocess.run(
            GMAIL_BIN + ['readonly', 'search', query, '--max', '5', '--json'],
            capture_output=True, text=True, timeout=15
        )
        if proc.returncode != 0:
            err_msg = (proc.stderr or proc.stdout or '').strip()
            if 'needs authentication' in err_msg.lower() or 'not signed in' in err_msg.lower():
                _AUTH_MISSING = True
                print("[OTP Helper] Gmail plugin not signed in; skipping OTP polling.")
            else:
                print(f"[OTP Helper] Error checking Gmail: {err_msg or proc.returncode}")
            return None
        items = json.loads(proc.stdout or '[]')
        if not items:
            return None

        # Sort items by id/order and check latest
        for item in items[:3]:
            latest_id = item['id']
            msg_out = subprocess.check_output(
                GMAIL_BIN + ['readonly', 'get', latest_id],
                stderr=subprocess.DEVNULL
            ).decode('utf-8', errors='ignore')

            # 1. Check for prominent <h1>/<h2>/<h3>/<strong>/<b> tags with 4-8 digits
            m = re.search(r'<(?:h1|h2|h3|strong|b)[^>]*>\s*([A-Z0-9]{4,8})\s*</(?:h1|h2|h3|strong|b)>', msg_out, re.IGNORECASE)
            if m:
                code = m.group(1).strip()
                if not (len(code) == 4 and code.startswith('202')): # avoid year false positives
                    return code, latest_id, "Found in header/bold tag"

            # 2. Check for explicit phrases: 'code is 123456', 'security code: 123456', 'otp is 123456', etc.
            m = re.search(
                r'(?:security code|verification code|confirmation code|your code is|otp is|use code|one-time password|passcode)[:\s]*([A-Z0-9]{4,8})\b',
                msg_out,
                re.IGNORECASE
            )
            if m:
                return m.group(1).strip(), latest_id, "Found via phrase match"

            # 3. Check for standalone 4 to 8 digit numbers surrounded by whitespace/tags
            digits = re.findall(r'(?:>|\s|\b)(\d{4,8})(?:<|\s|\b)', msg_out)
            if digits:
                for d in digits:
                    if len(d) in (4, 5, 6, 7, 8) and not (len(d) == 4 and d.startswith('202')):
                        return d, latest_id, "Found standalone digits"

    except Exception as e:
        print(f"[OTP Helper] Error checking Gmail: {e}")

    return None

def wait_for_otp(service_name=None, timeout_seconds=40, poll_interval=3):
    """
    Polls Gmail for a fresh OTP email arriving within timeout_seconds.
    First tries with service_name, then falls back to any service.
    """
    start = time.time()
    print(f"[OTP Helper] Scanning {CANDIDATE_EMAIL} for OTP ({service_name or 'any service'})...")
    while time.time() - start < timeout_seconds:
        # Check specific service
        if service_name:
            res = get_latest_otp(service_name=service_name, max_age_minutes=3)
            if _AUTH_MISSING:
                return None
            if res:
                code, mid, method = res
                print(f"[OTP Helper] Found OTP: {code} from {service_name} (msg: {mid}, {method})")
                return code

        # Check general
        res = get_latest_otp(service_name=None, max_age_minutes=3)
        if _AUTH_MISSING:
            return None
        if res:
            code, mid, method = res
            print(f"[OTP Helper] Found OTP: {code} (msg: {mid}, {method})")
            return code

        time.sleep(poll_interval)

    print("[OTP Helper] No fresh OTP email arrived within timeout.")
    return None

def solve_chrome_tab_otp(tab_idx, service_name=None):
    """
    Checks if Google Chrome Tab `tab_idx` is prompting for an OTP / verification code.
    If so, fetches the latest code from Gmail and enters it automatically.
    """
    inspect_js = '''
    (() => {
        const text = (document.body.innerText || "").toLowerCase();
        const hasPrompt = text.includes("verification code") || 
                           text.includes("security code") || 
                           text.includes("enter code") || 
                           text.includes("enter otp") || 
                           text.includes("verify otp") || 
                           text.includes("one-time password");
        const inp = document.querySelector('input[name*="code" i], input[id*="code" i], input[placeholder*="code" i], input[name*="otp" i], input[id*="otp" i], input[placeholder*="otp" i], input[autocomplete="one-time-code"]');
        return JSON.stringify({ hasPrompt: hasPrompt, hasInput: !!inp });
    })()
    '''
    try:
        import chrome_tab_manager
        raw = chrome_tab_manager.run_tab_js(tab_idx, inspect_js)
        data = json.loads(raw) if raw else {}
        if data.get('hasPrompt') and data.get('hasInput'):
            print(f"🔒 [Tab {tab_idx}] OTP / Security code prompt detected on page! Fetching code from {CANDIDATE_EMAIL}...")
            time.sleep(3)
            otp = wait_for_otp(service_name=service_name, timeout_seconds=35)
            if otp:
                fill_js = f'''
                (() => {{
                    const inp = document.querySelector('input[name*="code" i], input[id*="code" i], input[placeholder*="code" i], input[name*="otp" i], input[id*="otp" i], input[placeholder*="otp" i], input[autocomplete="one-time-code"]');
                    if (inp) {{
                        inp.focus();
                        inp.value = "{otp}";
                        inp.dispatchEvent(new Event('input', {{ bubbles: true }}));
                        inp.dispatchEvent(new Event('change', {{ bubbles: true }}));
                    }}
                    const btn = Array.from(document.querySelectorAll("button, input[type='submit']")).find(b => 
                        b.offsetWidth > 0 && /submit|verify|confirm|continue|proceed/i.test(b.innerText || b.value || "")
                    );
                    if (btn) {{
                        btn.click();
                        return "CLICKED_SUBMIT";
                    }}
                    return "FILLED";
                }})()
                '''
                chrome_tab_manager.run_tab_js(tab_idx, fill_js)
                print(f"🔑 [Tab {tab_idx}] Successfully entered OTP {otp} and submitted!")
                time.sleep(3.0)
                return True
    except Exception as e:
        print(f"[OTP Tab Helper] Error: {e}")

    return False

if __name__ == '__main__':
    res = get_latest_otp(max_age_minutes=30)
    print("Latest OTP test result:", res)
