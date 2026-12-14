import subprocess
import time
import json
import csv
import base64
import os
import re
from datetime import datetime, timedelta
from experience_filter import is_valid_fresher_job
import chrome_tab_manager
import config

APPLIED_CSV = config.APPLIED_CSV
CANONICAL_CSV = config.CANONICAL_CSV
RESUME_PATH = config.RESUME_PATH
FAILED_FILE = '/tmp/failed_greenhouse_jobs.json'
TARGET_TOTAL = config.TARGET_TOTAL
MAX_GH_TODAY = 250
C = config.CANDIDATE

def load_failed_gh():
    if os.path.exists(FAILED_FILE):
        try:
            with open(FAILED_FILE, 'r', encoding='utf-8') as f:
                return set(json.load(f))
        except Exception:
            pass
    return set()

FAILED_GH_JOBS = load_failed_gh()

def record_failed_gh(val):
    if val:
        FAILED_GH_JOBS.add(val)
        try:
            with open(FAILED_FILE, 'w', encoding='utf-8') as f:
                json.dump(list(FAILED_GH_JOBS), f)
        except Exception:
            pass

PDF_B64 = ""
if os.path.exists(RESUME_PATH):
    with open(RESUME_PATH, 'rb') as f:
        PDF_B64 = base64.b64encode(f.read()).decode('utf-8')
else:
    print(f"[Greenhouse] Warning: resume not found at {RESUME_PATH}")

def run_js(code):
    return chrome_tab_manager.run_tab_js(6, code)

GENERIC_COMPANIES = {'confidential', 'companynameconfidential', 'techstartup', 'companyname', 'clientof', 'hiringfor'}

def get_stats():
    applied = set()
    total = 0
    gh_today = 0
    today_str = datetime.now().strftime("%Y-%m-%d")
    recent_companies = set()
    cutoff_date = datetime.now() - timedelta(days=7)
    if os.path.exists(APPLIED_CSV):
        with open(APPLIED_CSV, 'r', encoding='utf-8', errors='ignore') as f:
            for r in csv.reader(f):
                if len(r) >= 6 and r[5].strip() == 'applied':
                    total += 1
                    u = r[3].strip().rstrip('/')
                    applied.add(u)
                    for m in re.finditer(r'(\d{6,10})', u):
                        applied.add(m.group(1))
                    if r[0].strip().startswith(today_str) and 'greenhouse.io' in u:
                        gh_today += 1
                    try:
                        app_date = datetime.strptime(r[0].strip(), "%Y-%m-%d")
                        if app_date >= cutoff_date:
                            c_name = re.sub(r'[^a-z0-9]', '', r[1].strip().lower())
                            if c_name and c_name not in GENERIC_COMPANIES:
                                recent_companies.add(c_name)
                    except Exception:
                        pass
    return applied, gh_today, total, recent_companies

def apply_job(company, title, url):
    # Strict fresher validation (0 or 1 year experience ONLY)
    is_fresher, reason = is_valid_fresher_job(title, "", url, company_name=company)
    if not is_fresher:
        print(f"[REJECT-NON-FRESHER] [{company}] {title}: {reason}")
        return False

    applied, gh_today, total, recent_companies = get_stats()
    comp_clean = re.sub(r'[^a-z0-9]', '', company.lower().strip())
    if comp_clean and comp_clean not in GENERIC_COMPANIES and comp_clean in recent_companies:
        print(f"[SKIP-7DAY-COMPANY-LIMIT] Already applied to '{company}' in past 7 days.")
        return False

    jids = [m.group(1) for m in re.finditer(r'(\d{6,10})', url)]
    if url in applied or any(j in applied for j in jids):
        print(f"[SKIP] Already applied to {company} - {title} ({url})")
        return False

    if gh_today >= MAX_GH_TODAY:
        print(f"[CAP] Greenhouse daily limit ({MAX_GH_TODAY}) reached!")
        return False

    print(f"\n==========================================")
    print(f"Applying to [{company}] {title}")
    print(f"URL: {url}")
    print(f"GH Today: {gh_today} / {MAX_GH_TODAY} | Total Applied: {total} / {TARGET_TOTAL}")
    print(f"==========================================\n")

    # If company careers page with gh_jid, use universal direct embed form URL
    if "gh_jid=" in url and "greenhouse.io" not in url:
        m = re.search(r'gh_jid=(\d+)', url)
        if m:
            gh_jid = m.group(1)
            url = f"https://boards.greenhouse.io/embed/job_app?for={company}&token={gh_jid}"
            print(f"[REWRITE] Using direct Greenhouse embed URL: {url}")

    # Navigate
    chrome_tab_manager.set_tab_url(6, url)
    time.sleep(7.5)

    # Check if page embeds Greenhouse in an iframe (e.g. Brex, etc.)
    if "greenhouse.io" not in url:
        iframe_src = run_js('''
        (() => {
            const f = document.querySelector('iframe[src*="greenhouse.io/embed/job_app"]');
            return (f && f.src) ? f.src : "";
        })()
        ''')
        if iframe_src and iframe_src.startswith("http") and "doubleclick" not in iframe_src and "adsrvr" not in iframe_src and "googleapis" not in iframe_src:
            print(f"[IFRAME] Found embedded Greenhouse iframe, redirecting to direct application form...")
            chrome_tab_manager.set_tab_url(6, iframe_src)
            time.sleep(6.0)



    # Check captcha
    has_captcha = run_js('''
    (() => {
        const text = (document.body.innerText || "").toLowerCase();
        const hasInteractive = Array.from(document.querySelectorAll("iframe")).some(f => {
            const src = (f.src || "").toLowerCase();
            return src.includes("recaptcha/api2/bframe") || src.includes("hcaptcha.com/box");
        }) || text.includes("i am not a robot") || text.includes("complete the security check");
        return hasInteractive ? "CAPTCHA" : "OK";
    })()
    ''')
    if has_captcha == "CAPTCHA":
        print("[CAPTCHA] Interactive captcha detected! Skipping immediately per user mandate.")
        return False

    page_status = run_js('''
    (() => {
        const text = (document.body.innerText || "").toLowerCase();
        if (text.includes("the page you were looking for doesn't exist") || text.includes("page not found") || text.includes("404")) return "NOT_FOUND";
        if (text.includes("no longer open") || text.includes("has been closed") || text.includes("no longer accepting applications")) return "CLOSED";
        if (!document.querySelector("form, #application_form, #first_name, input[type='file']")) return "NO_FORM";
        return "OK";
    })()
    ''')
    if page_status in ["NOT_FOUND", "CLOSED", "NO_FORM"]:
        print(f"[{page_status}] Job form unavailable. Skipping immediately.")
        return False

    # 1. Fill basic text and links
    fill_basic = f'''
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
            el.blur();
        }}

        setVal(document.getElementById("first_name"), {json.dumps(C['first_name'])});
        setVal(document.getElementById("last_name"), {json.dumps(C['last_name'])});
        setVal(document.getElementById("preferred_name"), {json.dumps(C['preferred_name'])});
        setVal(document.getElementById("email"), {json.dumps(C['email'])});

        // Education fields (only for plain text inputs, NOT comboboxes)
        const schoolInp = document.getElementById("school--0") || document.querySelector("input[id*='school']");
        if (schoolInp && !schoolInp.value && schoolInp.getAttribute("role") !== "combobox" && !schoolInp.classList.contains("select__input")) setVal(schoolInp, {json.dumps(C['university'])});
        const degInp = document.getElementById("degree--0") || document.querySelector("input[id*='degree']");
        if (degInp && !degInp.value && degInp.getAttribute("role") !== "combobox" && !degInp.classList.contains("select__input")) setVal(degInp, {json.dumps(C['degree'])});
        const discInp = document.getElementById("discipline--0") || document.querySelector("input[id*='discipline']");
        if (discInp && !discInp.value && discInp.getAttribute("role") !== "combobox" && !discInp.classList.contains("select__input")) setVal(discInp, {json.dumps(C['major'])});

        // Education year & month fields
        document.querySelectorAll("input").forEach(inp => {{
            if (inp.closest("header, nav, [class*='search'], [id*='search']")) return;
            const pText = (inp.closest("label, .field, div")?.innerText || "").toLowerCase();
            const iid = (inp.id || "").toLowerCase();
            const iname = (inp.name || "").toLowerCase();
            if (inp.classList.contains("select__input")) return;
            if (iid.includes("end-year") || iid.includes("end_year") || iname.includes("end_year") || pText.includes("end date year") || pText.includes("end year") || pText.includes("graduation year")) {{
                setVal(inp, {json.dumps(C['graduation_year'])});
            }} else if (iid.includes("start-year") || iid.includes("start_year") || iname.includes("start_year") || pText.includes("start date year") || pText.includes("start year")) {{
                setVal(inp, {json.dumps(C['graduation_start_year'])});
            }} else if (iid.includes("end-month") || iid.includes("end_month") || iname.includes("end_month") || pText.includes("end date month") || pText.includes("end month")) {{
                setVal(inp, {json.dumps(C['graduation_end_month'])});
            }} else if (iid.includes("start-month") || iid.includes("start_month") || iname.includes("start_month") || pText.includes("start date month") || pText.includes("start month")) {{
                setVal(inp, {json.dumps(C['graduation_start_month'])});
            }}
        }});

        // Scan all text inputs
        document.querySelectorAll("input[type=text], input[type=url], input[type=number], textarea").forEach(inp => {{
            if (inp.closest("header, nav, [class*='search'], [id*='search']") || ["first_name", "last_name", "email", "phone", "country", "candidate-location"].includes(inp.id) || inp.getAttribute("role") === "combobox" || inp.classList.contains("select__input")) return;
            const lblId = inp.getAttribute("aria-labelledby");
            const lblEl = lblId ? document.getElementById(lblId) : null;
            const lbl = (lblEl?.innerText || inp.closest("label")?.innerText || inp.closest(".field, div")?.innerText || "").toLowerCase();

            if (lbl.includes("preferred name")) setVal(inp, {json.dumps(C['preferred_name'])});
            else if (lbl.includes("linkedin")) setVal(inp, {json.dumps(C['linkedin_url'])});
            else if (lbl.includes("github") || lbl.includes("portfolio") || lbl.includes("website") || lbl.includes("other website")) setVal(inp, {json.dumps(C['github_url'])});
            else if (lbl.includes("ctc") || lbl.includes("salary") || lbl.includes("compensation")) setVal(inp, {json.dumps(C['expected_ctc_inr'])});
            else if (lbl.includes("notice") || lbl.includes("start date") || lbl.includes("earliest") || lbl.includes("available to start")) setVal(inp, {json.dumps(C['notice_period_text'])});
            else if (lbl.includes("employer") || lbl.includes("company")) setVal(inp, {json.dumps(C['current_company'])});
            else if (lbl.includes("title") || lbl.includes("role") || lbl.includes("position")) setVal(inp, {json.dumps(C['current_title'])});
            else if (lbl.includes("hear about") || lbl.includes("source")) setVal(inp, {json.dumps(C['referral_source'])});
            else if (lbl.includes("coding agent") || lbl.includes("agent") || lbl.includes("llm") || lbl.includes("ai tool")) setVal(inp, {json.dumps(C['ai_tools_answer'])});
            else if (lbl.includes("excite") || lbl.includes("why do you want") || lbl.includes("why are you interested") || lbl.includes("why join")) setVal(inp, {json.dumps(C['why_join_answer'])});
            else if (inp.tagName.toLowerCase() === "textarea" || inp.required || lbl.includes("*")) {{
                if (inp.type === "number" || lbl.includes("years") || lbl.includes("how many") || lbl.includes("gpa")) {{
                    setVal(inp, {json.dumps(C['experience_years'])});
                }} else {{
                    setVal(inp, {json.dumps(C['summary'])});
                }}
            }}
        }});

        // Catch any remaining empty required inputs/textareas
        document.querySelectorAll("textarea, input:not([type=file]):not([type=checkbox]):not([type=radio]):not([type=hidden])").forEach(inp => {{
            if (inp.closest("header, nav, [class*='search'], [id*='search']") || ["first_name", "last_name", "email", "phone", "country", "candidate-location"].includes(inp.id) || inp.getAttribute("role") === "combobox" || inp.classList.contains("select__input")) return;
            const iid = (inp.id || "").toLowerCase();
            const iname = (inp.name || "").toLowerCase();
            if (iid.includes("year") || iname.includes("year")) {{
                setVal(inp, (iid.includes("start") || iname.includes("start")) ? {json.dumps(C['graduation_start_year'])} : {json.dumps(C['graduation_year'])});
                return;
            }}
            if (iid.includes("month") || iname.includes("month")) {{
                setVal(inp, (iid.includes("start") || iname.includes("start")) ? {json.dumps(C['graduation_start_month'])} : {json.dumps(C['graduation_end_month'])});
                return;
            }}
            if (!inp.value || inp.value.trim() === "") {{
                const pText = inp.closest(".field, div")?.innerText || "";
                const req = inp.required || inp.getAttribute("aria-required") === "true" || pText.includes("*");
                if (req) {{
                    if (inp.type === "number" || pText.toLowerCase().includes("years") || pText.toLowerCase().includes("experience")) {{
                        setVal(inp, "1");
                    }} else {{
                        setVal(inp, "Experienced in Full Stack development, Python, React, TypeScript, and AI systems. Available immediately.");
                    }}
                }}
            }}
        }});

        // Native <select> elements
        document.querySelectorAll("select").forEach(sel => {{
            if (sel.options.length <= 1) return;
            const pText = (sel.closest(".field, label, div")?.innerText || "").toLowerCase();
            let chosenIdx = 1;
            if (pText.includes("right to work") || pText.includes("authorized") || pText.includes("eligible")) {{
                const yesIdx = Array.from(sel.options).findIndex(o => /^yes/i.test(o.text.trim()));
                if (yesIdx > 0) chosenIdx = yesIdx;
            }} else if (pText.includes("sponsor") || pText.includes("visa") || pText.includes("disability") || pText.includes("hispanic") || pText.includes("veteran")) {{
                const noIdx = Array.from(sel.options).findIndex(o => /^no/i.test(o.text.trim()) || /not a/i.test(o.text.trim()));
                if (noIdx > 0) chosenIdx = noIdx;
            }} else if (pText.includes("year") || pText.includes("experience")) {{
                const expIdx = Array.from(sel.options).findIndex(o => /1|0-1|1-2|entry|junior|fresher/i.test(o.text.trim()));
                if (expIdx > 0) chosenIdx = expIdx;
            }} else if (pText.includes("gender")) {{
                const mIdx = Array.from(sel.options).findIndex(o => /^male/i.test(o.text.trim()));
                if (mIdx > 0) chosenIdx = mIdx;
            }}
            sel.selectedIndex = chosenIdx;
            sel.dispatchEvent(new Event("change", {{ bubbles: true }}));
            sel.dispatchEvent(new Event("input", {{ bubbles: true }}));
        }});

        // Checkboxes
        document.querySelectorAll("input[type=checkbox]").forEach(cb => {{
            if (!cb.checked) {{
                cb.click();
                cb.checked = true;
                cb.dispatchEvent(new Event("change", {{ bubbles: true }}));
            }}
        }});

        // Resume file
        const fileInp = document.getElementById("resume") || document.querySelector("input[type=file]");
        if (fileInp && (!fileInp.files || fileInp.files.length === 0)) {{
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
            }} catch(e) {{}}
        }}

        // Cover Letter file & text
        const clInp = document.getElementById("cover_letter") || document.querySelector("input[id*='cover_letter']");
        if (clInp && (!clInp.files || clInp.files.length === 0)) {{
            try {{
                const byteCharacters = atob("{PDF_B64}");
                const byteNumbers = new Array(byteCharacters.length);
                for (let i = 0; i < byteCharacters.length; i++) {{
                    byteNumbers[i] = byteCharacters.charCodeAt(i);
                }}
                const byteArray = new Uint8Array(byteNumbers);
                const blob = new Blob([byteArray], {{ type: "application/pdf" }});
                const file = new File([blob], {json.dumps(C['cover_letter_upload_name'])}, {{ type: "application/pdf" }});
                const container = new DataTransfer();
                container.items.add(file);
                clInp.files = container.files;
                clInp.dispatchEvent(new Event("change", {{ bubbles: true }}));
                clInp.dispatchEvent(new Event("input", {{ bubbles: true }}));
            }} catch(e) {{}}
        }}

        // Any other file inputs (e.g. transcript)
        document.querySelectorAll("input[type=file]").forEach(finp => {{
            if (!finp.files || finp.files.length === 0) {{
                try {{
                    const byteCharacters = atob("{PDF_B64}");
                    const byteNumbers = new Array(byteCharacters.length);
                    for (let i = 0; i < byteCharacters.length; i++) {{
                        byteNumbers[i] = byteCharacters.charCodeAt(i);
                    }}
                    const byteArray = new Uint8Array(byteNumbers);
                    const blob = new Blob([byteArray], {{ type: "application/pdf" }});
                    const file = new File([blob], {json.dumps(C['transcript_upload_name'])}, {{ type: "application/pdf" }});
                    const container = new DataTransfer();
                    container.items.add(file);
                    finp.files = container.files;
                    finp.dispatchEvent(new Event("change", {{ bubbles: true }}));
                    finp.dispatchEvent(new Event("input", {{ bubbles: true }}));
                }} catch(e) {{}}
            }}
        }});
        return "BASIC_DONE";
    }})()
    '''
    run_js(fill_basic)
    time.sleep(1.0)

    # 2. Country India
    run_js('''
    (() => {
        const cInp = document.getElementById("country");
        if (cInp) {
            const control = cInp.closest('[class*="control"]');
            if (control) {
                control.dispatchEvent(new MouseEvent("mousedown", { button: 0, bubbles: true, cancelable: true }));
                control.dispatchEvent(new MouseEvent("mouseup", { button: 0, bubbles: true, cancelable: true }));
                control.dispatchEvent(new MouseEvent("click", { button: 0, bubbles: true, cancelable: true }));
            }
            cInp.focus();
            const nativeSetter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value")?.set;
            if (nativeSetter) nativeSetter.call(cInp, "India");
            else cInp.value = "India";
            cInp.dispatchEvent(new Event("input", { bubbles: true }));
            cInp.dispatchEvent(new Event("change", { bubbles: true }));
        }
    })()
    ''')
    time.sleep(1.0)
    run_js('''
    (() => {
        const listbox = document.getElementById("react-select-country-listbox") || document.querySelector(".select__menu");
        const opts = listbox ? Array.from(listbox.querySelectorAll('.select__option, [role="option"]')) : Array.from(document.querySelectorAll('div[id*="country-option"]'));
        const opt = opts.find(o => o.innerText.includes("+91") || (o.innerText.startsWith("India") && !o.innerText.includes("Ocean"))) ||
                    document.getElementById("react-select-country-option-101");
        if (opt) {
            opt.dispatchEvent(new MouseEvent("mousedown", { button: 0, bubbles: true, cancelable: true }));
            opt.dispatchEvent(new MouseEvent("mouseup", { button: 0, bubbles: true, cancelable: true }));
            opt.dispatchEvent(new MouseEvent("click", { button: 0, bubbles: true, cancelable: true }));
            opt.click();
        } else {
            const cInp = document.getElementById("country");
            if (cInp) cInp.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", keyCode: 13, which: 13, bubbles: true }));
        }
        const cInp = document.getElementById("country");
        if (cInp) cInp.blur();
    })()
    ''')
    time.sleep(1.0)

    # 3. Phone
    run_js(f'''
    (() => {{
        const p = document.getElementById("phone");
        if (p) {{
            p.focus();
            p.value = {json.dumps(C['phone'])};
            p.dispatchEvent(new Event("input", {{ bubbles: true }}));
            p.dispatchEvent(new Event("change", {{ bubbles: true }}));
            p.blur();
        }}
    }})()
    ''')
    time.sleep(1.0)

    # 4. Location (City)
    run_js('''
    (() => {
        const lInp = document.getElementById("candidate-location");
        if (lInp) {
            const control = lInp.closest('.select__control, [class*="control"]');
            if (control) {
                control.dispatchEvent(new MouseEvent("mousedown", { button: 0, bubbles: true, cancelable: true }));
                control.dispatchEvent(new MouseEvent("mouseup", { button: 0, bubbles: true, cancelable: true }));
                control.dispatchEvent(new MouseEvent("click", { button: 0, bubbles: true, cancelable: true }));
            }
            lInp.focus();
            const nativeSetter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value")?.set;
            if (nativeSetter) nativeSetter.call(lInp, "Bengaluru");
            else lInp.value = "Bengaluru";
            lInp.dispatchEvent(new Event("input", { bubbles: true }));
            lInp.dispatchEvent(new Event("change", { bubbles: true }));
        }
    })()
    ''')
    time.sleep(2.0)
    run_js('''
    (() => {
        const listbox = document.getElementById("react-select-candidate-location-listbox") || document.querySelector(".select__menu");
        const opts = listbox ? Array.from(listbox.querySelectorAll('.select__option, [role="option"]')) : Array.from(document.querySelectorAll('div[id*="candidate-location-option"]'));
        const opt = opts.find(o => o.innerText.includes("Bengaluru")) || opts[0];
        if (opt) {
            opt.dispatchEvent(new MouseEvent("mousedown", { button: 0, bubbles: true, cancelable: true }));
            opt.dispatchEvent(new MouseEvent("mouseup", { button: 0, bubbles: true, cancelable: true }));
            opt.dispatchEvent(new MouseEvent("click", { button: 0, bubbles: true, cancelable: true }));
            opt.click();
        } else {
            const lInp = document.getElementById("candidate-location");
            if (lInp) {
                lInp.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", keyCode: 13, which: 13, bubbles: true }));
            }
        }
        const lInp = document.getElementById("candidate-location");
        if (lInp) lInp.blur();
    })()
    ''')
    time.sleep(1.0)

    # 5. Dropdowns
    # 5. Dropdowns (up to 2 passes to catch conditional fields like race)
    for pass_num in range(2):
        raw_dropdowns = run_js('''
        (() => {
            const form = document.querySelector('form, #application_form, #application') || document;
            const comboboxes = Array.from(form.querySelectorAll('input[role="combobox"]')).filter(i => {
                if (i.id.includes('filter') || ["country", "candidate-location"].includes(i.id)) return false;
                const control = i.closest('.select__control, [class*="control"]');
                const txt = (control?.innerText || "").trim().toLowerCase();
                return !txt || txt.includes("select...") || txt.includes("choose...") || txt.includes("select an option");
            });
            return JSON.stringify(comboboxes.map(i => {
                const lblId = i.getAttribute("aria-labelledby");
                const lblEl = lblId ? document.getElementById(lblId) : null;
                const lbl = (lblEl?.innerText || i.closest("label")?.innerText || i.closest(".field, div")?.innerText || "").trim();
                return { id: i.id, label: lbl };
            }));
        })()
        ''')
        try:
            dropdowns = json.loads(raw_dropdowns)
        except:
            dropdowns = []

        if not dropdowns and pass_num > 0:
            break

        for d in dropdowns:
            lbl = d.get('label', '').lower()
            fid = d.get('id')
            if not fid or fid == "iti-0__search-input": continue

            target_pref = "no"
            if any(w in lbl for w in ["connect with us", "how did you hear", "source", "referral", "hear about", "learn about"]):
                target_pref = "linkedin"
            elif any(w in lbl for w in ["sponsorship", "sponsor", "visa status", "require visa", "need visa", "need sponsorship"]):
                target_pref = "no"
            elif any(w in lbl for w in ["right to work", "authorized to work", "eligible to work", "legal right", "legally authorized", "authorized in the stated", "authorized to work in", "authorized", "authorised", "legally authorised", "authorised to work", "authorisation", "authorization", "work authorization", "authorized to work in the country"]):
                target_pref = "yes"
            elif any(w in lbl for w in ["government", "official", "political", "public sector", "bribe", "corruption", "foreign official"]):
                target_pref = "no"
            elif any(w in lbl for w in ["non-compet", "non compet", "non-solicit", "non solicit"]):
                target_pref = "no"
            elif any(w in lbl for w in ["programming skill", "coding skill", "proficiency", "proficient", "skill in", "familiar with", "knowledge of", "hands-on", "fluent", "english", "speak english", "language", "legal name", "full legal name"]):
                target_pref = "yes"
            elif any(w in lbl for w in ["which of our office", "which office", "office prefer", "preferred office", "office location", "work location", "prefer to work from"]):
                target_pref = "bengaluru"
            elif any(w in lbl for w in ["type of intern", "intern role", "discipline", "area of interest"]):
                target_pref = "software"
            elif any(w in lbl for w in ["consent", "agree", "acknowledg", "read and understand", "understand and agree", "understand", "privacy", "policy", "terms", "confirm", "certify", "declaration", "declare", "bangalore", "bengaluru", "onsite", "travel", "hybrid", "relocate", "relocation", "comfortable", "okay to work", "open to", "in person", " office", "work from office", "available", "availability", "current student"]):
                target_pref = "yes"
            elif "pronoun" in lbl:
                target_pref = "he"
            elif any(w in lbl for w in ["disability", "handicap"]):
                target_pref = "no"
            elif any(w in lbl for w in ["veteran", "military", "armed force"]):
                target_pref = "not a"
            elif "hispanic" in lbl:
                target_pref = "no"
            elif any(w in lbl for w in ["race", "ethnic"]):
                target_pref = "asian"
            elif "gender" in lbl:
                target_pref = "male"
            elif any(w in lbl for w in ["sponsorship", "require sponsor", "visa status", "previously worked", "former employee", "export rule", "worked at", "employed at", "cuba", "iran", "north korea", "syria", "crimea", "sanction", "export control"]):
                target_pref = "no"
            elif any(w in lbl for w in ["government", "official", "political", "lawful permanent resident", "us citizen", "u.s. citizen", "permanent resident", "citizen or lawful"]):
                target_pref = "no"
            elif any(w in lbl for w in ["opt", "stem opt", "practical training"]):
                target_pref = "no"
            elif any(w in lbl for w in ["state", "province"]):
                target_pref = "outside"
            elif any(w in lbl for w in ["do you currently reside", "do you reside", "are you located in", "are you currently located", "are you living in", "currently reside in", "reside in", "living in"]):
                target_pref = "no"
            elif any(w in lbl for w in ["country", "nationality", "citizenship", "where are you currently based", "where are you based", "country of residence"]):
                target_pref = "india"
            elif any(w in lbl for w in ["type of engineering", "most excited", "first choice", "role preference"]):
                target_pref = "software"
            elif any(w in lbl for w in ["programming language", "languages"]):
                target_pref = "python"
            elif any(w in lbl for w in ["experience", "years of", "years of experience"]):
                target_pref = "1"
            elif any(w in lbl for w in ["graduate", "graduation", "grad year"]):
                target_pref = "2026"
            elif any(w in lbl for w in ["month"]):
                target_pref = "august"
            elif any(w in lbl for w in ["year"]) and "experience" not in lbl:
                target_pref = "2026"
            elif any(w in lbl for w in ["discipline", "major", "field of study"]):
                target_pref = "computer"
            elif any(w in lbl for w in ["school", "university", "college"]):
                target_pref = "other"
            elif any(w in lbl for w in ["notice", "earliest", "joining", "start"]):
                target_pref = "immediate"
            elif any(w in lbl for w in ["do you have", "have you", "are you", "will you"]) and any(w in lbl for w in ["degree", "bachelor", "master", "phd", "education"]):
                target_pref = "yes"
            elif any(w in lbl for w in ["education", "degree"]):
                target_pref = "bachelor"
    
            print(f"Dropdown [{fid}] '{lbl[:35]}' -> target: {target_pref}")
            run_js(f'''
            (() => {{
                if (document.activeElement && document.activeElement.tagName === "INPUT") {{
                    document.activeElement.blur();
                }}
                const inp = document.getElementById("{fid}");
                const control = inp ? inp.closest('.select__control, [class*="control"]') : null;
                if (control) {{
                    control.scrollIntoView({{ block: "center" }});
                    const rect = control.getBoundingClientRect();
                    const init = {{ bubbles: true, cancelable: true, view: window, button: 0, clientX: rect.x + rect.width / 2, clientY: rect.y + rect.height / 2 }};
                    control.dispatchEvent(new PointerEvent("pointerdown", init));
                    control.dispatchEvent(new MouseEvent("mousedown", init));
                    control.dispatchEvent(new PointerEvent("pointerup", init));
                    control.dispatchEvent(new MouseEvent("mouseup", init));
                    control.dispatchEvent(new MouseEvent("click", init));
                }}
                if (inp) {{
                    inp.focus();
                    let searchVal = "";
                    const pref = "{target_pref}".toLowerCase();
                    if (pref === "india") searchVal = "India";
    
                    if (searchVal) {{
                        try {{
                            const nativeSetter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value")?.set;
                            if (nativeSetter) nativeSetter.call(inp, searchVal);
                            else inp.value = searchVal;
                            inp.dispatchEvent(new Event("input", {{ bubbles: true }}));
                            setTimeout(() => {{
                                inp.dispatchEvent(new KeyboardEvent("keydown", {{ key: "Enter", keyCode: 13, which: 13, bubbles: true }}));
                                inp.dispatchEvent(new KeyboardEvent("keyup", {{ key: "Enter", keyCode: 13, which: 13, bubbles: true }}));
                            }}, 250);
                        }} catch(e) {{}}
                    }}
                }}
            }})()
            ''')
            time.sleep(1.2)
            run_js(f'''
            (() => {{
                const inp = document.getElementById("{fid}");
                const ariaControls = inp ? inp.getAttribute("aria-controls") : null;
                const fieldEl = inp ? (inp.closest(".field, [class*='field']") || inp.closest(".select__control")?.parentElement) : null;
                const listbox = (ariaControls ? document.getElementById(ariaControls) : null) ||
                                document.getElementById("react-select-{fid}-listbox") || 
                                (fieldEl ? fieldEl.querySelector(".select__menu, [class*='-menu']") : null) ||
                                document.querySelector(".select__menu");
                
                let opts = [];
                if (listbox) {{
                    opts = Array.from(listbox.querySelectorAll('.select__option, [role="option"], [class*="-option"]'));
                }}
                if (opts.length === 0) {{
                    opts = Array.from(document.querySelectorAll('.select__menu .select__option, div[id*="{fid}-option"], [role="option"]'));
                }}
                opts = opts.filter(o => {{
                    const t = (o.innerText || "").trim().toLowerCase();
                    return t && !t.includes("no options") && !t.includes("select...") && !t.includes("choose...") && !t.includes("select an option") && !o.className.includes("iti") && !o.id.includes("iti");
                }});
    
                let target = null;
                const pref = "{target_pref}".toLowerCase();
                if (pref === "yes") {{
                    target = opts.find(o => /(yes|agree|consent|accept|acknowledge|confirm|allow|authorized|eligible|true)/i.test(o.innerText.trim()));
                }} else if (pref === "no") {{
                    target = opts.find(o => /(no|never|decline|not|disagree|refuse|none|neither|don't|do not|false)/i.test(o.innerText.trim()));
                }} else if (pref === "india") {{
                    target = opts.find(o => /india/i.test(o.innerText.trim())) ||
                             opts.find(o => /(other|outside|international|rest of world|none)/i.test(o.innerText.trim()));
                }} else if (pref === "bengaluru") {{
                    target = opts.find(o => /(bengaluru|bangalore|india|remote|cambridge|bristol|london|any)/i.test(o.innerText.trim())) ||
                             opts[0];
                }} else if (pref === "asian") {{
                    target = opts.find(o => /asian|south asian|indian|decline|choose not|two or more|prefer not/i.test(o.innerText.trim()));
                }} else if (pref === "may" || pref === "august") {{
                    target = opts.find(o => /^(08|8|aug|august)/i.test(o.innerText.trim())) ||
                             opts.find(o => /aug/i.test(o.innerText.trim())) ||
                             opts.find(o => /^(05|5|may)/i.test(o.innerText.trim())) ||
                             opts.find(o => /may/i.test(o.innerText.trim())) ||
                             opts[0];
                }} else if (pref === "bachelor") {{
                    target = opts.find(o => /(bachelor|undergraduate|b\.tech|b\.s|b\.e|degree)/i.test(o.innerText.trim())) ||
                             opts.find(o => /other/i.test(o.innerText.trim())) ||
                             opts[0];
                }} else if (pref === "computer") {{
                    target = opts.find(o => /(computer|information|software|tech|engineer|science)/i.test(o.innerText.trim())) ||
                             opts.find(o => /(other|general|business)/i.test(o.innerText.trim())) ||
                             opts[0];
                }} else if (pref === "other") {{
                    target = opts.find(o => /other|not listed|unknown/i.test(o.innerText.trim())) ||
                             opts[0];
                }} else if (pref === "1" || pref === "experience") {{
                    target = opts.find(o => /^(0|1|0-1|1-2|0 - 1|1 - 2|less than|entry|junior|fresher)/i.test(o.innerText.trim())) ||
                             opts.find(o => /(0-1|1-2|0 - 1|1 - 2|less than 1|1 year|entry)/i.test(o.innerText.trim())) ||
                             opts[0];
                }} else {{
                    target = opts.find(o => o.innerText.trim().toLowerCase().startsWith(pref)) ||
                             opts.find(o => o.innerText.trim().toLowerCase().includes(pref));
                }}
                if (!target && opts.length > 0) target = opts[0];
    
                if (target) {{
                    const tRect = target.getBoundingClientRect();
                    const tInit = {{ bubbles: true, cancelable: true, view: window, button: 0, clientX: tRect.x + 10, clientY: tRect.y + 10 }};
                    target.dispatchEvent(new PointerEvent("pointerdown", tInit));
                    target.dispatchEvent(new MouseEvent("mousedown", tInit));
                    target.dispatchEvent(new PointerEvent("pointerup", tInit));
                    target.dispatchEvent(new MouseEvent("mouseup", tInit));
                    target.dispatchEvent(new MouseEvent("click", tInit));
                    target.click();
                }} else if (inp) {{
                    inp.dispatchEvent(new KeyboardEvent("keydown", {{ key: "ArrowDown", code: "ArrowDown", keyCode: 40, which: 40, bubbles: true }}));
                    inp.dispatchEvent(new KeyboardEvent("keydown", {{ key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true }}));
                }}
            }})()
            ''')
            time.sleep(0.4)
    
    # 6. Click Submit
    print("Clicking Submit...")
    run_js('''
    (() => {
        const btn = document.querySelector('.submit_button_container button, #submit_app, button[id*="submit"], button[data-qa="submit-button"]') ||
                    Array.from(document.querySelectorAll('button[type="submit"], input[type="submit"], button')).reverse().find(b => {
                        const t = (b.innerText || b.value || '').trim().toLowerCase();
                        return (t === 'submit' || t === 'submit application' || t === 'apply' || t === 'resubmit') && !b.className.includes('search') && !b.className.includes('filter');
                    });
        if (btn) {
            btn.scrollIntoView({ behavior: "smooth", block: "center" });
            btn.click();
        }
    })()
    ''')
    time.sleep(7.5)

    # 7. Check Confirmation or Security Code Prompt
    chk_js = '''
    (() => {
        const text = (document.body.innerText || "").toLowerCase();
        const url = window.location.href;
        const hasSecurityCode = text.includes("security code") || text.includes("verification code") || text.includes("we sent a code") || text.includes("enter the code") || text.includes("enter code");
        const codeInput = document.querySelector('input[name*="code"], input[id*="code"], input[placeholder*="code"], input[autocomplete="one-time-code"], input[id*="security"]');
        const errs = Array.from(document.querySelectorAll('[class*="error"], [aria-invalid="true"]'))
            .filter(e => !e.closest("header, nav, [class*='search'], [id*='search']"))
            .map(e => e.innerText.trim())
            .filter(t => t && !t.toLowerCase().includes("search for a topic"));
        const isSuccess = url.includes('/confirmation') || 
                          text.includes('thank you for your interest') || 
                          text.includes('application submitted') || 
                          text.includes('application has been received') ||
                          text.includes('thank you for applying') ||
                          text.includes('thanks for applying') ||
                          text.includes('thanks for taking the time') ||
                          text.includes('application received') ||
                          text.includes('successfully submitted');
        return JSON.stringify({
            url: url,
            errors: errs,
            isSuccess: isSuccess,
            hasSecurityCode: hasSecurityCode,
            hasCodeInput: !!codeInput
        });
    })()
    '''
    raw = run_js(chk_js)
    try:
        data = json.loads(raw)
    except:
        data = {}

    if not data.get("isSuccess") and (data.get("hasSecurityCode") or data.get("hasCodeInput")):
        print(f"🔒 Security Code required on page! Fetching OTP from Gmail...")
        time.sleep(5.0)
        from otp_helper import wait_for_otp
        otp = wait_for_otp(service_name=company, timeout_seconds=30)
        if not otp:
            otp = wait_for_otp(service_name=None, timeout_seconds=20)
        if otp:
            print(f"🔑 Entering OTP {otp} into security code input...")
            run_js(f'''
            (() => {{
                const otp = "{otp}".trim();
                // Restore first_name if corrupted
                const fn = document.getElementById('first_name');
                if (fn && fn.value === otp) {{
                    const setVal = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value')?.set;
                    if (setVal) setVal.call(fn, {json.dumps(C['first_name'])});
                    else fn.value = {json.dumps(C['first_name'])};
                    fn.dispatchEvent(new Event('input', {{ bubbles: true }}));
                    fn.dispatchEvent(new Event('change', {{ bubbles: true }}));
                }}

                const secInputs = Array.from(document.querySelectorAll('input[id^="security-input-"]'));
                if (secInputs.length > 0) {{
                    try {{
                        const dt = new DataTransfer();
                        dt.setData('text/plain', otp);
                        secInputs[0].dispatchEvent(new ClipboardEvent('paste', {{ bubbles: true, cancelable: true, clipboardData: dt }}));
                    }} catch(e) {{}}

                    const setVal = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value')?.set;
                    for (let i = 0; i < secInputs.length && i < otp.length; i++) {{
                        const inp = secInputs[i];
                        if (setVal) setVal.call(inp, otp[i]);
                        else inp.value = otp[i];
                        inp.dispatchEvent(new Event('input', {{ bubbles: true }}));
                        inp.dispatchEvent(new Event('change', {{ bubbles: true }}));
                        inp.dispatchEvent(new KeyboardEvent('keydown', {{ key: otp[i], bubbles: true }}));
                        inp.dispatchEvent(new KeyboardEvent('keyup', {{ key: otp[i], bubbles: true }}));
                    }}
                }} else {{
                    const inp = document.querySelector('input[name*="code"], input[id*="code"], input[placeholder*="code"], input[autocomplete="one-time-code"], input[id*="security"]');
                    if (inp) {{
                        const setVal = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value')?.set;
                        if (setVal) setVal.call(inp, otp);
                        else inp.value = otp;
                        inp.dispatchEvent(new Event('input', {{ bubbles: true }}));
                        inp.dispatchEvent(new Event('change', {{ bubbles: true }}));
                    }}
                }}

                setTimeout(() => {{
                    const submitBtn = Array.from(document.querySelectorAll('button')).find(b => 
                        b.offsetWidth > 0 && /submit|verify|resubmit|confirm|continue/i.test(b.innerText) && !b.disabled && !b.className.includes('disabled')
                    ) || Array.from(document.querySelectorAll('button')).find(b => 
                        b.offsetWidth > 0 && /submit|verify|resubmit|confirm|continue/i.test(b.innerText)
                    );
                    if (submitBtn) {{
                        submitBtn.click();
                    }}
                }}, 600);
            }})()
            ''')
            time.sleep(7.0)
            raw = run_js(chk_js)
            try:
                data = json.loads(raw)
            except:
                data = {}

    if data.get("isSuccess"):
        today = datetime.now().strftime("%Y-%m-%d")
        with open(APPLIED_CSV, 'a', encoding='utf-8', newline='') as f:
            writer = csv.writer(f)
            writer.writerow([today, company, title, url, 98.0, "applied", "greenhouse_direct_applied"])
        try:
            with open(CANONICAL_CSV, 'a', encoding='utf-8', newline='') as f:
                writer = csv.writer(f)
                writer.writerow([today, company, title, url, 98.0, "applied", "greenhouse_direct_applied"])
        except:
            pass
        applied, gh_today, total, _ = get_stats()
        print(f"\n>>> SUCCESS! Logged [{company} - {title}] to applied.csv! Cumulative Total: {total} / {TARGET_TOTAL} <<<\n")
        return True
    else:
        print(f"[FAILED] Errors remaining: {data.get('errors')}")
        record_failed_gh(url.rstrip('/'))
        return False

if os.path.exists('/tmp/vetted_greenhouse_today.json'):
    with open('/tmp/vetted_greenhouse_today.json', 'r', encoding='utf-8') as f:
        VETTED_JOBS = json.load(f)
else:
    VETTED_JOBS = []

if __name__ == '__main__':
    print("=== Launching Vetted Greenhouse Batch Runner ===")
    applied, gh_today, total, recent_companies = get_stats()
    print(f"Current Status: {total} / {TARGET_TOTAL} total applied | GH Today: {gh_today} / {MAX_GH_TODAY}")
    fresh_gh = []
    for j in VETTED_JOBS:
        comp_clean = re.sub(r'[^a-z0-9]', '', j.get('company', '').lower().strip())
        u = j.get('url', '').rstrip('/')
        if u in applied or u in FAILED_GH_JOBS:
            continue
        if comp_clean and comp_clean not in GENERIC_COMPANIES and comp_clean in recent_companies:
            continue
        fresh_gh.append(j)

    print(f"Actionable fresh Greenhouse jobs prioritized: {len(fresh_gh)} (out of {len(VETTED_JOBS)})")

    for j in fresh_gh:
        applied, gh_today, total, recent_companies = get_stats()
        if total >= TARGET_TOTAL or gh_today >= MAX_GH_TODAY:
            print("Target reached or GH daily limit reached!")
            break
        comp_clean = re.sub(r'[^a-z0-9]', '', j.get('company', '').lower().strip())
        if comp_clean and comp_clean not in GENERIC_COMPANIES and comp_clean in recent_companies:
            print(f"[SKIP-7DAY-COMPANY-LIMIT] Already applied to '{j.get('company')}' in past 7 days.")
            continue
        success = apply_job(j['company'], j['title'], j['url'])
        if success:
            time.sleep(2.0)
