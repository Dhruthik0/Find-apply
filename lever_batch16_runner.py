#!/usr/bin/env python3
import subprocess
import time
import json
import os
import csv
import re
import base64
import shutil
from datetime import datetime, timedelta
from experience_filter import is_valid_fresher_job, is_big_famous_company
import chrome_tab_manager
import config

RESUME_PATH = config.RESUME_PATH
APPLIED_CSV = config.APPLIED_CSV
CANONICAL_CSV = config.CANONICAL_CSV
QUEUE_FILE = '/tmp/lever_batch16_queue.json'
FAILED_FILE = '/tmp/failed_lever_jobs.json'

TARGET_TOTAL = config.TARGET_TOTAL
MAX_LEVER_TODAY = 150
TAB_IDX = 8
GENERIC_COMPANIES = {'confidential', 'companynameconfidential', 'techstartup', 'companyname', 'clientof', 'hiringfor'}
C = config.CANDIDATE

PDF_B64 = ""
if os.path.exists(RESUME_PATH):
    with open(RESUME_PATH, 'rb') as f:
        PDF_B64 = base64.b64encode(f.read()).decode('utf-8')
else:
    print(f"[Lever] Warning: resume not found at {RESUME_PATH}")

def load_failed():
    if os.path.exists(FAILED_FILE):
        try:
            with open(FAILED_FILE) as f:
                return set(json.load(f))
        except Exception:
            pass
    return set()

FAILED_JOBS = load_failed()

def record_failed(val):
    if val:
        FAILED_JOBS.add(val)
        try:
            with open(FAILED_FILE, 'w') as f:
                json.dump(list(FAILED_JOBS), f)
        except Exception:
            pass

def run_chrome_js(js, timeout=25):
    return chrome_tab_manager.run_tab_js(TAB_IDX, js, timeout=timeout)

def navigate_chrome(url):
    chrome_tab_manager.set_tab_url(TAB_IDX, url)

def reset_browser_tab():
    pass

def get_stats():
    if not os.path.exists(APPLIED_CSV):
        return set(), 0, 0, set()
    today_str = datetime.now().strftime("%Y-%m-%d")
    cutoff_date = datetime.now() - timedelta(days=7)
    with open(APPLIED_CSV, 'r', encoding='utf-8') as f:
        rows = [r for r in csv.reader(f) if len(r) >= 6 and r[5].strip() == 'applied']
    total_applied = len(rows)
    today_lever = sum(1 for r in rows if r[0].strip().startswith(today_str) and ('lever.co' in r[3] or 'lever' in (r[6] if len(r) > 6 else '').lower()))
    applied_urls = set()
    recent_companies = set()
    for r in rows:
        u = r[3].strip().rstrip('/')
        applied_urls.add(u)
        m = re.search(r'([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})', u, re.IGNORECASE)
        if m:
            applied_urls.add(m.group(1).lower())
        try:
            app_date = datetime.strptime(r[0].strip(), "%Y-%m-%d")
            if app_date >= cutoff_date:
                c_name = re.sub(r'[^a-z0-9]', '', r[1].strip().lower())
                if c_name and c_name not in GENERIC_COMPANIES:
                    recent_companies.add(c_name)
        except Exception:
            pass
    return applied_urls, today_lever, total_applied, recent_companies

def process_job(job):
    company = job.get('company', 'Tech Startup')
    title = job.get('title', 'Software Engineer')
    url = job.get('apply_url') or job.get('hosted_url') or ''
    if not url:
        return False

    clean_url = url.split('?')[0].rstrip('/')
    if not clean_url.endswith('/apply'):
        apply_url = clean_url + '/apply'
    else:
        apply_url = clean_url
    hosted_url = clean_url.replace('/apply', '')

    m_uuid = re.search(r'([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})', clean_url, re.IGNORECASE)
    job_id = m_uuid.group(1)[:8] if m_uuid else str(int(time.time()))

    print(f"\n==========================================")
    print(f"[{datetime.now().strftime('%H:%M:%S')}] Navigating to [{company}] {title}...")
    print(f"Apply URL: {apply_url}")
    navigate_chrome(apply_url)
    time.sleep(4.5)

    # Check page state
    chk = run_chrome_js(r'''
    (() => {
        const text = document.body.innerText.toLowerCase();
        const url = window.location.href;
        return JSON.stringify({
            url: url,
            hasForm: !!document.querySelector("form"),
            hasCaptcha: text.includes("verify you are human") || Array.from(document.querySelectorAll("iframe")).some(f => /recaptcha\/api2\/bframe|hcaptcha\.com\/box|challenges\.cloudflare\.com/i.test(f.src || "")),
            hasSubmit: Array.from(document.querySelectorAll("button, input[type=submit]")).some(b => (b.innerText || b.value || "").toLowerCase().includes("submit application")),
            alreadyApplied: url.includes("already-received") || text.includes("already submitted") || text.includes("already applied")
        });
    })()
    ''')
    try:
        pstate = json.loads(chk)
    except:
        pstate = {}

    if pstate.get('alreadyApplied'):
        print(f"Job already applied previously on Lever. Skipping.")
        record_failed(clean_url)
        return False

    if pstate.get('hasCaptcha'):
        print(f"CAPTCHA / bot check detected on Lever {apply_url}. Skipping immediately per user instruction.")
        record_failed(clean_url)
        return False

    if not pstate.get('hasForm') and not pstate.get('hasSubmit'):
        print("No Lever application form found. Skipping.")
        record_failed(clean_url)
        return False

    print(f"Filling application form for [{company}] {title}...")
    fill_js = f'''
    (() => {{
        function setVal(el, val) {{
            if (!el) return;
            el.focus();
            const nativeSetter = Object.getOwnPropertyDescriptor(
                el instanceof HTMLTextAreaElement ? window.HTMLTextAreaElement.prototype : window.HTMLInputElement.prototype,
                "value"
            )?.set;
            if (nativeSetter) nativeSetter.call(el, val);
            else el.value = val;
            el.dispatchEvent(new Event("input", {{ bubbles: true }}));
            el.dispatchEvent(new Event("change", {{ bubbles: true }}));
        }}

        setVal(document.querySelector("input[name='name']"), {json.dumps(C['full_name'])});
        setVal(document.querySelector("input[name='email']"), {json.dumps(C['email'])});
        setVal(document.querySelector("input[name='phone']"), {json.dumps(C['phone'])});
        const locInp = document.querySelector("#location-input, input[name='location']");
        if (locInp) {{
            setVal(locInp, {json.dumps(C['city'])});
            locInp.dispatchEvent(new KeyboardEvent("keydown", {{ key: "a", bubbles: true }}));
            locInp.dispatchEvent(new KeyboardEvent("keyup", {{ key: "a", bubbles: true }}));
        }}
        setVal(document.querySelector("input[name='org']"), {json.dumps(C['current_company'])});
        setVal(document.querySelector("input[name='urls[LinkedIn]']"), {json.dumps(C['linkedin_url'])});
        setVal(document.querySelector("input[name='urls[GitHub]']"), {json.dumps(C['github_url'])});
        setVal(document.querySelector("input[name='urls[Portfolio]']"), {json.dumps(C['portfolio_url'])});

        // Attach Resume via DataTransfer
        const fileInp = document.querySelector("input[type='file'][name='resume']") || document.querySelector("input[type='file']");
        if (fileInp) {{
            try {{
                const byteCharacters = atob("{PDF_B64}");
                const byteNumbers = new Array(byteCharacters.length);
                for (let i = 0; i < byteCharacters.length; i++) {{
                    byteNumbers[i] = byteCharacters.charCodeAt(i);
                }}
                const byteArray = new Uint8Array(byteNumbers);
                const blob = new Blob([byteArray], {{ type: "application/pdf" }});
                const file = new File([blob], {json.dumps(C['resume_upload_name'])}, {{ type: "application/pdf" }});
                const container = new DataTransfer();
                container.items.add(file);
                fileInp.files = container.files;
                fileInp.dispatchEvent(new Event("change", {{ bubbles: true }}));
                fileInp.dispatchEvent(new Event("input", {{ bubbles: true }}));
            }} catch(e) {{
                console.error(e);
            }}
        }}

        // Custom questions
        document.querySelectorAll(".application-question, .custom-question").forEach(q => {{
            const label = (q.innerText || "").toLowerCase();
            const inputs = Array.from(q.querySelectorAll("input[type='text'], textarea"));
            inputs.forEach(inp => {{
                if (label.includes("current ctc") || label.includes("current salary")) setVal(inp, "0 (Fresher)");
                else if (label.includes("expected ctc") || label.includes("expected salary") || label.includes("compensation")) setVal(inp, {json.dumps(C['expected_ctc_display'])});
                else if (label.includes("notice period") || label.includes("notice")) setVal(inp, {json.dumps(C['notice_period_text'])});
                else if (label.includes("work from office") || label.includes("location") || label.includes("comfortable")) setVal(inp, "Yes, comfortable with working in " + {json.dumps(C['city'])} + ".");
                else if (inp.tagName.toLowerCase() === "textarea") {{
                    setVal(inp, {json.dumps(C['summary'])});
                }} else if (!inp.value || inp.value === "") {{
                    setVal(inp, "Yes");
                }}
            }});
        }});

        // Agree to checkboxes
        document.querySelectorAll("input[type='checkbox']").forEach(cb => {{
            if (!cb.checked) {{
                cb.checked = true;
                cb.dispatchEvent(new Event("change", {{ bubbles: true }}));
                cb.click();
            }}
        }});

        // Handle radio groups (including required sponsorship/authorization questions)
        const rNames = new Set();
        document.querySelectorAll("input[type='radio']").forEach(r => {{ if (r.name) rNames.add(r.name); }});
        rNames.forEach(name => {{
            const grp = Array.from(document.querySelectorAll(`input[type='radio'][name="${{CSS.escape(name)}}"]`));
            if (!grp.some(r => r.checked)) {{
                const qText = (grp[0].closest(".application-question, li, div")?.innerText || "").toLowerCase();
                let pick = null;
                if (qText.includes("sponsor") || qText.includes("visa") || qText.includes("require") && qText.includes("work permit")) {{
                    pick = grp.find(r => /^no\b/i.test((r.closest("label")?.innerText || r.value || "").trim()));
                }} else if (qText.includes("gender") || qText.includes("race") || qText.includes("ethnicity") || qText.includes("veteran") || qText.includes("neurodiverse")) {{
                    pick = grp.find(r => /decline|prefer not|rather not|man|male|asian/i.test((r.closest("label")?.innerText || r.value || "").trim()));
                }} else {{
                    pick = grp.find(r => /^yes\b/i.test((r.closest("label")?.innerText || r.value || "").trim()));
                }}
                (pick || grp[0]).click();
            }}
        }});

        // Handle native <select> dropdowns
        document.querySelectorAll("select").forEach(sel => {{
            if ((!sel.value || sel.selectedIndex <= 0) && sel.options.length > 1) {{
                const opts = Array.from(sel.options);
                const pref = opts.find(o => /decline|prefer not|yes|india|male/i.test(o.text)) || opts[1];
                sel.value = pref.value;
                sel.dispatchEvent(new Event("change", {{ bubbles: true }}));
            }}
        }});

        return "FILLED";
    }})()
    '''
    run_chrome_js(fill_js)
    time.sleep(1.5)

    # Select Lever's autocomplete location option so hidden #selected-location is populated
    run_chrome_js(r'''
    (() => {
        const res = document.querySelector(".dropdown-results");
        if (res && res.children.length > 0) {
            const opt = Array.from(res.children).find(el => (el.innerText || "").trim().length > 0) || res.children[0];
            if (opt) {
                ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click'].forEach(evt => {
                    try { opt.dispatchEvent(new MouseEvent(evt, { bubbles: true, cancelable: true, view: window })); } catch(e) {}
                });
                try { opt.click(); } catch(e) {}
                return "PICKED_LOC: " + (opt.innerText || "").trim();
            }
        }
        return "NO_LOC_DROPDOWN";
    })()
    ''')
    time.sleep(0.8)

    # Click Submit Application button
    print(f"Clicking 'SUBMIT APPLICATION' for [{company}] {title}...")
    run_chrome_js('''
    (() => {
        const btn = document.querySelector("#btn-submit") || Array.from(document.querySelectorAll("button, input[type=submit]")).find(b => (b.innerText || b.value || "").toLowerCase().includes("submit application"));
        if (btn && !btn.disabled) {
            btn.scrollIntoView({ behavior: "instant", block: "center" });
            btn.click();
            return "CLICKED_SUBMIT";
        }
        return "NO_SUBMIT_BTN";
    })()
    ''')
    time.sleep(4.0)

    # Verify confirmation receipt
    verify_js = r'''
    (() => {
        const url = window.location.href;
        const text = document.body.innerText.toLowerCase();
        const title = document.title.toLowerCase();
        const err = Array.from(document.querySelectorAll('.error-message, .posting-error, [class*="error"]')).filter(e => e.offsetHeight > 0).map(e => (e.innerText||'').trim()).filter(Boolean).slice(0, 3).join(' | ');
        const hasBotBlock = text.includes("hcaptcha") || text.includes("please verify you are human") ||
                            Array.from(document.querySelectorAll("iframe")).some(f => f.offsetWidth > 50 && /hcaptcha|recaptcha|turnstile/i.test(f.src || ""));
        const confirmed = url.includes("thanks") || 
                          url.includes("already-received") || 
                          text.includes("application was already submitted") || 
                          text.includes("thank you for applying") || 
                          text.includes("your application has been submitted") || 
                          text.includes("we have received your application") || 
                          title.includes("application received") || 
                          title.includes("thank you");
        return JSON.stringify({ confirmed: confirmed, url: url, err: err, hasBotBlock: hasBotBlock });
    })()
    '''
    raw_v = run_chrome_js(verify_js)
    try:
        vinfo = json.loads(raw_v)
    except:
        vinfo = {}

    if vinfo.get('confirmed'):
        today_str = datetime.now().strftime('%Y-%m-%d')
        with open(APPLIED_CSV, 'a', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow([today_str, company, title, hosted_url or clean_url, '95.0', 'applied', 'lever_direct_applied'])
        try:
            shutil.copy2(APPLIED_CSV, CANONICAL_CSV)
        except Exception:
            pass
        print(f"\n>>> SUCCESS: Logged [{company} - {title}] in applied.csv! <<<\n")
        return True
    else:
        print(f"Submission verification failed (bot={vinfo.get('hasBotBlock')}, err={vinfo.get('err')}). URL: {vinfo.get('url')}")
        record_failed(clean_url)
        return False

def main():
    applied_urls, today_lever, total_applied, recent_companies = get_stats()
    print(f"\n{'#'*65}")
    print(f"### LAUNCHING LEVER BATCH 16 RUNNER ###")
    print(f"Current Lever Today: {today_lever} / {MAX_LEVER_TODAY}")
    print(f"Overall Total Verified Applied: {total_applied} / {TARGET_TOTAL}")
    print(f"Remaining Lever Quota Today: {MAX_LEVER_TODAY - today_lever}")
    print(f"{'#'*65}\n")

    if not os.path.exists(QUEUE_FILE):
        print(f"Queue file {QUEUE_FILE} not found.")
        return

    with open(QUEUE_FILE, 'r') as f:
        queue = json.load(f)

    print(f"Loaded {len(queue)} strictly vetted startup IT jobs from queue.")

    for job in queue:
        applied_urls, today_lever, total_applied, recent_companies = get_stats()
        if today_lever >= MAX_LEVER_TODAY or total_applied >= TARGET_TOTAL:
            print(f"Target reached or daily Lever quota reached ({today_lever}/{MAX_LEVER_TODAY})!")
            break

        company = job.get('company', '')
        if is_big_famous_company(company)[0]:
            continue
        comp_clean = re.sub(r'[^a-z0-9]', '', company.lower().strip())
        if comp_clean and comp_clean not in GENERIC_COMPANIES and comp_clean in recent_companies:
            print(f"[SKIP-7DAY-COMPANY-LIMIT] Already applied to '{company}' in past 7 days.")
            continue

        u = job.get('apply_url') or job.get('hosted_url') or ''
        clean_u = u.split('?')[0].rstrip('/')
        m = re.search(r'([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})', u, re.IGNORECASE)
        uuid = m.group(1).lower() if m else ''

        if u in applied_urls or clean_u in applied_urls or uuid in applied_urls or clean_u in FAILED_JOBS:
            continue

        try:
            ok = process_job(job)
            if ok:
                applied_urls, today_lever, total_applied, _ = get_stats()
                print(f"*** PROGRESS: Lever Today: {today_lever}/{MAX_LEVER_TODAY} | Overall Total: {total_applied}/{TARGET_TOTAL} ***")
                time.sleep(2.0)
            else:
                time.sleep(1.0)
        except Exception as e:
            print(f"Error processing job {u}: {e}")
            time.sleep(1.5)

    applied_urls, today_lever, total_applied, _ = get_stats()
    print(f"\n==========================================")
    print(f"Lever Batch 16 Runner Finished.")
    print(f"Lever Applications Today: {today_lever} / {MAX_LEVER_TODAY}")
    print(f"Total Applied in CSV: {total_applied} / {TARGET_TOTAL}")
    print(f"==========================================\n")

if __name__ == '__main__':
    main()
