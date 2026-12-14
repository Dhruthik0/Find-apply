#!/usr/bin/env python3
import base64
import csv
import json
import os
import re
import shutil
import time
from datetime import datetime, timedelta
from experience_filter import is_valid_fresher_job, is_big_famous_company
import chrome_tab_manager
import config

RESUME_PATH = config.RESUME_PATH
APPLIED_CSV = config.APPLIED_CSV
CANONICAL_CSV = config.CANONICAL_CSV
QUEUE_FILE = '/tmp/vetted_workable_today.json'
FAILED_FILE = '/tmp/failed_workable_jobs.json'

TARGET_TOTAL = config.TARGET_TOTAL
MAX_WORKABLE_TODAY = 150
TAB_IDX = 8
GENERIC_COMPANIES = {'confidential', 'companynameconfidential', 'techstartup', 'companyname', 'clientof', 'hiringfor'}
C = config.CANDIDATE

PDF_B64 = ""
if os.path.exists(RESUME_PATH):
    with open(RESUME_PATH, 'rb') as f:
        PDF_B64 = base64.b64encode(f.read()).decode('utf-8')
else:
    print(f"[Workable] Warning: resume not found at {RESUME_PATH}")


def load_failed():
    if os.path.exists(FAILED_FILE):
        try:
            with open(FAILED_FILE, 'r', encoding='utf-8') as f:
                return set(json.load(f))
        except Exception:
            pass
    return set()


FAILED_JOBS = load_failed()


def record_failed(val):
    if val:
        FAILED_JOBS.add(val)
        try:
            with open(FAILED_FILE, 'w', encoding='utf-8') as f:
                json.dump(list(FAILED_JOBS), f)
        except Exception:
            pass


def run_js(js_code, timeout=25):
    return chrome_tab_manager.run_tab_js(TAB_IDX, js_code, timeout=timeout)


def get_stats():
    if not os.path.exists(APPLIED_CSV):
        return set(), 0, 0, set()
    today_str = datetime.now().strftime("%Y-%m-%d")
    cutoff_date = datetime.now() - timedelta(days=7)
    with open(APPLIED_CSV, 'r', encoding='utf-8', errors='ignore') as f:
        rows = [r for r in csv.reader(f) if len(r) >= 6 and r[5].strip() == 'applied']
    total_applied = len(rows)
    today_wk = sum(
        1 for r in rows
        if r[0].strip().startswith(today_str) and ('workable.com' in r[3] or 'workable' in (r[6] if len(r) > 6 else '').lower())
    )
    applied_urls = set()
    recent_companies = set()
    for r in rows:
        u = r[3].strip().rstrip('/')
        applied_urls.add(u)
        applied_urls.add(u.replace('/apply', ''))
        m = re.search(r'/j/([A-Z0-9]+)', u, re.IGNORECASE)
        if m:
            applied_urls.add(m.group(1).upper())
        applied_urls.add(f"{r[1].strip().lower()}--{r[2].strip().lower()}")
        try:
            app_date = datetime.strptime(r[0].strip(), "%Y-%m-%d")
            if app_date >= cutoff_date:
                c_name = re.sub(r'[^a-z0-9]', '', r[1].strip().lower())
                if c_name and c_name not in GENERIC_COMPANIES:
                    recent_companies.add(c_name)
        except Exception:
            pass
    return applied_urls, today_wk, total_applied, recent_companies


def process_job(job):
    company = job.get('company', 'Tech Startup')
    title = job.get('title', 'Software Engineer')
    url = (job.get('url') or '').split('?')[0].rstrip('/')
    if not url:
        return False

    apply_url = url if url.endswith('/apply') else f"{url}/apply/"
    base_url = re.sub(r'/apply/?$', '', url)
    shortcode = job.get('shortcode', '')

    print(f"\n==========================================")
    print(f"[{datetime.now().strftime('%H:%M:%S')}] Applying on Workable: [{company}] {title}")
    print(f"URL: {apply_url}")
    print(f"==========================================")

    chrome_tab_manager.set_tab_url(TAB_IDX, apply_url)
    for _ in range(10):
        time.sleep(0.5)
        ready = run_js("document.readyState === 'complete' && (!!document.querySelector('input#firstname, form') || (document.body.innerText||'').length > 200)")
        if ready == "true" or ready is True:
            break
    time.sleep(1.2)

    chk = run_js(r'''
    (() => {
        const text = (document.body.innerText || "").toLowerCase();
        const hasCaptcha = text.includes("verify you are human") ||
                           Array.from(document.querySelectorAll("iframe")).some(f => /recaptcha\/api2\/bframe|hcaptcha\.com\/box|challenges\.cloudflare\.com/i.test(f.src || ""));
        const hasForm = !!document.querySelector("input#firstname, input[name='email'], form");
        const already = text.includes("already applied") || text.includes("you have already submitted");
        return JSON.stringify({ hasCaptcha, hasForm, already, snippet: text.slice(0, 4500) });
    })()
    ''')
    try:
        pstate = json.loads(chk)
        if isinstance(pstate, str):
            pstate = json.loads(pstate)
    except Exception:
        pstate = {}

    if pstate.get('hasCaptcha'):
        print(f"  [CAPTCHA] Bot check detected on {apply_url}. Skipping immediately.")
        record_failed(base_url)
        if shortcode:
            record_failed(shortcode)
        return False

    if pstate.get('already') or not pstate.get('hasForm'):
        print("  -> Already applied or no Workable form found. Skipping.")
        record_failed(base_url)
        if shortcode:
            record_failed(shortcode)
        return False

    jd_text = pstate.get('snippet', '')
    if jd_text:
        jd_ok, jd_reason = is_valid_fresher_job(title, "", base_url, "", body_text=jd_text, company_name=company)
        if not jd_ok:
            print(f"  [SKIP-WORKABLE-JD] [{company}] {title}: {jd_reason}")
            record_failed(base_url)
            if shortcode:
                record_failed(shortcode)
            return False

    fill_js = f'''
    (() => {{
        function setVal(el, val) {{
            if (!el) return;
            el.focus();
            const proto = el instanceof HTMLTextAreaElement ? window.HTMLTextAreaElement.prototype : window.HTMLInputElement.prototype;
            const setter = Object.getOwnPropertyDescriptor(proto, "value")?.set;
            if (setter) setter.call(el, val);
            else el.value = val;
            el.dispatchEvent(new Event("input", {{ bubbles: true }}));
            el.dispatchEvent(new Event("change", {{ bubbles: true }}));
        }}

        setVal(document.querySelector("#firstname, input[name='firstname']"), {json.dumps(C['first_name'])});
        setVal(document.querySelector("#lastname, input[name='lastname']"), {json.dumps(C['last_name'])});
        setVal(document.querySelector("#email, input[name='email']"), {json.dumps(C['email'])});
        setVal(document.querySelector("#input_phone, input[name='phone'], input[type='tel']"), {json.dumps(C['phone'])});
        setVal(document.querySelector("#address, input[name='address']"), {json.dumps(C['address'])});
        setVal(document.querySelector("#city, input[name='city']"), {json.dumps(C['city'])});
        setVal(document.querySelector("#postcode, input[name='postcode']"), {json.dumps(C['postcode'])});
        setVal(document.querySelector("#country, input[name='country']"), {json.dumps(C['country'])});
        setVal(document.querySelector("#headline, input[name='headline']"), {json.dumps(C['headline'])});

        const summary = document.querySelector("#summary, textarea[name='summary']");
        if (summary && !summary.value) {{
            setVal(summary, {json.dumps(C['summary'])});
        }}
        const cover = document.querySelector("#cover_letter, textarea[name='cover_letter']");
        if (cover && !cover.value) {{
            setVal(cover, {json.dumps(C['cover_letter'])});
        }}

        // Attach Resume PDF to required or resume file inputs
        try {{
            const byteCharacters = atob("{PDF_B64}");
            const byteNumbers = new Array(byteCharacters.length);
            for (let i = 0; i < byteCharacters.length; i++) byteNumbers[i] = byteCharacters.charCodeAt(i);
            const blob = new Blob([new Uint8Array(byteNumbers)], {{ type: "application/pdf" }});
            const file = new File([blob], {json.dumps(C['resume_upload_name'])}, {{ type: "application/pdf" }});
            const dt = new DataTransfer();
            dt.items.add(file);
            const fileInputs = Array.from(document.querySelectorAll("input[type='file']"));
            fileInputs.forEach((inp, idx) => {{
                if (inp.required || idx === fileInputs.length - 1) {{
                    inp.files = dt.files;
                    inp.dispatchEvent(new Event("change", {{ bubbles: true }}));
                    inp.dispatchEvent(new Event("input", {{ bubbles: true }}));
                }}
            }});
        }} catch(e) {{}}

        // Custom text/number/url fields & QA_*/CA_* questions (walk up ancestors to locate label)
        document.querySelectorAll("input[type='text'], input[type='url'], input[type='number'], textarea").forEach(inp => {{
            if (inp.value && inp.value.trim()) return;
            if (inp.getAttribute("role") === "combobox") return;
            const id = (inp.id || "").toLowerCase();
            if (["firstname","lastname","email","address","city","postcode","country","headline","summary","cover_letter"].includes(id)) return;
            let p = inp.parentElement;
            let ctx = inp.placeholder || "";
            for (let k = 0; k < 5 && p; k++) {{
                const t = (p.innerText || "").trim();
                if (t.length > 8 && t.length < 350) {{ ctx = t; break; }}
                p = p.parentElement;
            }}
            ctx = ctx.toLowerCase();
            if (ctx.includes("linkedin")) setVal(inp, {json.dumps(C['linkedin_url'])});
            else if (ctx.includes("github") || ctx.includes("portfolio") || ctx.includes("website") || inp.type === "url") setVal(inp, {json.dumps(C['github_url'])});
            else if (ctx.includes("city") || ctx.includes("residence") || ctx.includes("location") || ctx.includes("country")) setVal(inp, {json.dumps(C['location'])});
            else if (ctx.includes("current salary") || ctx.includes("current ctc")) setVal(inp, {json.dumps(C['current_ctc_inr'])});
            else if (ctx.includes("salary") || ctx.includes("ctc") || ctx.includes("compensation")) setVal(inp, {json.dumps(C['expected_ctc_inr'])});
            else if (ctx.includes("experience") || ctx.includes("years") || inp.type === "number") setVal(inp, {json.dumps(C['experience_years'])});
            else if (ctx.includes("notice")) setVal(inp, {json.dumps(C['notice_period_text'])});
            else if (inp.required) setVal(inp, "Yes");
        }});

        // Radio groups
        const rNames = new Set();
        document.querySelectorAll("input[type='radio']").forEach(r => {{ if (r.name) rNames.add(r.name); }});
        rNames.forEach(name => {{
            const grp = Array.from(document.querySelectorAll(`input[type='radio'][name="${{CSS.escape(name)}}"]`));
            if (!grp.some(r => r.checked)) {{
                const qText = (grp[0].closest("div[role='group'], fieldset, section, div")?.innerText || "").toLowerCase();
                let pick = null;
                if (qText.includes("sponsor") || qText.includes("visa") || qText.includes("require work authorization")) {{
                    pick = grp.find(r => /^no\b/i.test((r.closest("label")?.innerText || r.value || "").trim()));
                }} else if (qText.includes("gender") || qText.includes("race") || qText.includes("ethnicity") || qText.includes("veteran") || qText.includes("disability")) {{
                    pick = grp.find(r => /decline|prefer not|rather not|do not wish|male|asian/i.test((r.closest("label")?.innerText || r.value || "").trim()));
                }} else {{
                    pick = grp.find(r => /^yes\b/i.test((r.closest("label")?.innerText || r.value || "").trim()));
                }}
                (pick || grp[0]).click();
            }}
        }});

        // Checkboxes (required privacy / consent / gdpr)
        document.querySelectorAll("input[type='checkbox']").forEach(cb => {{
            if (!cb.checked && (cb.required || cb.name === "gdpr" || /agree|consent|privacy|terms|confirm|gdpr/i.test(cb.closest("label, div")?.innerText || ""))) {{
                cb.click();
            }}
        }});

        // Selects
        document.querySelectorAll("select").forEach(sel => {{
            if ((!sel.value || sel.selectedIndex <= 0) && sel.options.length > 1) {{
                sel.selectedIndex = 1;
                sel.dispatchEvent(new Event("change", {{ bubbles: true }}));
            }}
        }});
        return "FILLED";
    }})()
    '''
    run_js(fill_js)
    time.sleep(1.0)

    # Resolve Workable React combobox dropdowns (role="combobox", e.g., CA_* notice period / right-to-work)
    cb_ids_raw = run_js(r'''
    (() => {
        return JSON.stringify(
            Array.from(document.querySelectorAll('input[role="combobox"]'))
                .filter(el => el.offsetHeight > 0 && (!el.value || !el.value.trim()))
                .map(el => el.id || el.getAttribute('aria-controls') || '')
                .filter(Boolean)
        );
    })()
    ''')
    try:
        cb_ids = json.loads(cb_ids_raw)
        if isinstance(cb_ids, str):
            cb_ids = json.loads(cb_ids)
    except Exception:
        cb_ids = []

    for cid in cb_ids[:6]:
        run_js(f'''
        (() => {{
            const cb = document.getElementById({json.dumps(cid)});
            if (cb) {{
                cb.scrollIntoView({{ behavior: "instant", block: "center" }});
                cb.click();
            }}
        }})()
        ''')
        time.sleep(0.45)
        run_js(f'''
        (() => {{
            const cb = document.getElementById({json.dumps(cid)});
            if (!cb) return "NO_CB";
            let p = cb.parentElement;
            let ctx = "";
            for (let k = 0; k < 5 && p; k++) {{
                const t = (p.innerText || "").trim();
                if (t.length > 8 && t.length < 350) {{ ctx = t.toLowerCase(); break; }}
                p = p.parentElement;
            }}
            const ctrlId = cb.getAttribute("aria-controls");
            const listbox = (ctrlId ? document.getElementById(ctrlId) : null) ||
                            Array.from(document.querySelectorAll('[role="listbox"]')).find(lb => lb.offsetHeight > 0 && !lb.innerText.includes("(+91)"));
            if (!listbox) return "NO_LB";
            const opts = Array.from(listbox.querySelectorAll('[role="option"], li, div')).filter(o => o.offsetHeight > 0 && (o.innerText || "").trim().length > 0);
            if (!opts.length) return "NO_OPTS";
            let pick = null;
            if (ctx.includes("notice")) {{
                pick = opts.find(o => /immediate|none|0|less than|1 week|2 week|1 month/i.test(o.innerText));
            }} else if (ctx.includes("right-to-work") || ctx.includes("visa") || ctx.includes("sponsor")) {{
                pick = opts.find(o => /require.*sponsorship|need.*visa|no\\b/i.test(o.innerText)) || opts.find(o => /yes/i.test(o.innerText));
            }} else if (ctx.includes("country") || ctx.includes("location")) {{
                pick = opts.find(o => /india/i.test(o.innerText));
            }}
            (pick || opts[0]).click();
            return "PICKED";
        }})()
        ''')
        time.sleep(0.35)

    time.sleep(1.0)

    print("  -> Clicking Submit application...")
    run_js(r'''
    (() => {
        const btn = document.querySelector('button[data-ui="apply-button"]') ||
                    Array.from(document.querySelectorAll('button[type="submit"], button')).find(b => /submit application/i.test((b.innerText||"").trim()));
        if (btn && !btn.disabled) {
            btn.scrollIntoView({ behavior: "instant", block: "center" });
            btn.click();
            return "CLICKED";
        }
        return "NO_BTN";
    })()
    ''')
    time.sleep(4.5)

    ver_raw = run_js(r'''
    (() => {
        const url = window.location.href.toLowerCase();
        const text = (document.body.innerText || "").toLowerCase();
        const confirmed = url.includes("submitted") ||
                          url.includes("thank") ||
                          text.includes("application has been submitted") ||
                          text.includes("your application was sent") ||
                          text.includes("thank you for applying") ||
                          text.includes("we've received your application") ||
                          text.includes("we have received your application") ||
                          text.includes("application received");
        const err = Array.from(document.querySelectorAll('[role="alert"], [class*="error" i]'))
            .filter(e => e.offsetHeight > 0).map(e => (e.innerText||"").trim()).filter(Boolean).slice(0, 3).join(" | ");
        return JSON.stringify({ confirmed, url, err });
    })()
    ''')
    try:
        vinfo = json.loads(ver_raw)
        if isinstance(vinfo, str):
            vinfo = json.loads(vinfo)
    except Exception:
        vinfo = {}

    if vinfo.get('confirmed'):
        today_str = datetime.now().strftime("%Y-%m-%d")
        with open(APPLIED_CSV, 'a', encoding='utf-8', newline='') as f:
            csv.writer(f).writerow([today_str, company, title, base_url, 95.0, "applied", "workable_direct_applied"])
        try:
            shutil.copy2(APPLIED_CSV, CANONICAL_CSV)
        except Exception:
            pass
        _, today_wk, total_applied, _ = get_stats()
        print(f"  >>> SUCCESS: [{company} - {title}] LOGGED in applied.csv! Workable Today: {today_wk} | Total: {total_applied} / {TARGET_TOTAL} <<<")
        return True
    else:
        print(f"  -> Submission verification failed (err={vinfo.get('err')}). URL: {vinfo.get('url')}")
        record_failed(base_url)
        if shortcode:
            record_failed(shortcode)
        return False


def main():
    applied_urls, today_wk, total_applied, recent_companies = get_stats()
    print("==================================================")
    print("WORKABLE STARTUP APPLY RUNNER (Tab 8)")
    print(f"Current Applied: {total_applied} / {TARGET_TOTAL} | Workable Today: {today_wk} / {MAX_WORKABLE_TODAY}")
    print("==================================================")

    if not os.path.exists(QUEUE_FILE):
        print(f"Queue file {QUEUE_FILE} not found.")
        return

    with open(QUEUE_FILE, 'r', encoding='utf-8') as f:
        queue = json.load(f)

    actionable = []
    for j in queue:
        u = (j.get('url') or '').split('?')[0].rstrip('/')
        sc = (j.get('shortcode') or '').upper()
        comp = j.get('company', '')
        title = j.get('title', '')
        ct = f"{comp.strip().lower()}--{title.strip().lower()}"
        if is_big_famous_company(comp)[0]:
            continue
        if u in applied_urls or (sc and sc in applied_urls) or ct in applied_urls or u in FAILED_JOBS or (sc and sc in FAILED_JOBS):
            continue
        actionable.append(j)

    print(f"Actionable Workable startup jobs: {len(actionable)} (out of {len(queue)})")
    for job in actionable:
        applied_urls, today_wk, total_applied, recent_companies = get_stats()
        if today_wk >= MAX_WORKABLE_TODAY or total_applied >= TARGET_TOTAL:
            break
        comp = job.get('company', '')
        comp_clean = re.sub(r'[^a-z0-9]', '', comp.lower().strip())
        if comp_clean and comp_clean not in GENERIC_COMPANIES and comp_clean in recent_companies:
            print(f"[SKIP-7DAY-COMPANY-LIMIT] Already applied to '{comp}' in past 7 days.")
            continue
        process_job(job)
        time.sleep(1.0)


if __name__ == '__main__':
    main()
