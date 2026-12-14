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

_KEYWORD = re.compile(r'(?:verification|security|confirmation|login|one[- ]time|access)?\s*(?:code|otp|passcode|password|pin)\b', re.I)
_TOKEN = re.compile(r'\b[A-Za-z0-9]{4,8}\b')


def _looks_like_code(tok):
    # a digit, or random-looking mixed case (Greenhouse sends codes like "qXbTzRwa"; words like
    # "Welcome" only have a capital first letter)
    return any(c.isdigit() for c in tok) or (any(c.islower() for c in tok) and any(c.isupper() for c in tok[1:]))


def extract_code(message):
    """The code that follows an OTP keyword (within 60 chars), or None. Requires a digit; skips years."""
    text = re.sub(r'<[^>]+>', ' ', message or '')
    text = re.sub(r'&nbsp;|\s+', ' ', text)
    for kw in _KEYWORD.finditer(text):
        for tok in _TOKEN.finditer(text[kw.end():kw.end() + 60]):
            code = tok.group(0)
            if not _looks_like_code(code):
                continue
            if len(code) == 4 and code.isdigit() and code[:2] in ('19', '20'):
                continue  # a year, not a code
            return code
    return None


def get_latest_otp(service_name=None, since_ts=None):
    """
    Searches Gmail for OTP emails received after `since_ts` (unix seconds; default: 5 minutes ago).
    Returns (code, message_id, subject) or None.
    """
    global _AUTH_MISSING
    if _AUTH_MISSING:
        return None
    since_ts = int(since_ts or time.time() - 300)
    # Gmail's newer_than: has no minutes unit ("5m" means 5 months); after:<unix seconds> is exact.
    query = f'after:{since_ts} ("security code" OR "verification code" OR "OTP" OR "confirmation code" OR "login code" OR "one-time password" OR "passcode")'
    if service_name:
        query += f' {service_name}'

    try:
        proc = subprocess.run(
            GMAIL_BIN + ['readonly', 'search', query, '--max', '3', '--json'],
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
        for item in items[:3]:
            msg_id = item['id']
            msg_out = subprocess.run(
                GMAIL_BIN + ['readonly', 'get', msg_id], capture_output=True, timeout=15
            ).stdout.decode('utf-8', errors='ignore')
            code = extract_code(msg_out)
            if code:
                return code, msg_id, "keyword match"
    except Exception as e:
        print(f"[OTP Helper] Error checking Gmail: {e}")

    return None


def wait_for_otp(service_name=None, timeout_seconds=40, poll_interval=3, since_ts=None):
    """
    Polls Gmail for an OTP email that arrived after `since_ts` (default: 60s before this call).
    With a service_name, only that service's emails are used, so another site's code is never entered.
    """
    since_ts = since_ts or time.time() - 60
    start = time.time()
    print(f"[OTP Helper] Scanning {CANDIDATE_EMAIL} for OTP ({service_name or 'any service'})...")
    while time.time() - start < timeout_seconds:
        res = get_latest_otp(service_name=service_name, since_ts=since_ts)
        if _AUTH_MISSING:
            return None
        if res:
            code, mid, method = res
            print(f"[OTP Helper] Found OTP from {service_name or 'email'} (msg: {mid}, {method})")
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
            since = time.time() - 120  # the email may have been sent when the form was submitted
            time.sleep(3)
            otp = wait_for_otp(service_name=service_name, timeout_seconds=35, since_ts=since)
            if otp:
                fill_js = f'''
                (() => {{
                    const inp = document.querySelector('input[name*="code" i], input[id*="code" i], input[placeholder*="code" i], input[name*="otp" i], input[id*="otp" i], input[placeholder*="otp" i], input[autocomplete="one-time-code"]');
                    if (inp) {{
                        inp.focus();
                        inp.value = {json.dumps(otp)};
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
                print(f"🔑 [Tab {tab_idx}] Entered OTP and clicked submit.")
                time.sleep(3.0)
                return True
    except Exception as e:
        print(f"[OTP Tab Helper] Error: {e}")

    return False

if __name__ == '__main__':
    res = get_latest_otp(since_ts=time.time() - 1800)
    print("Latest OTP test result:", res)
