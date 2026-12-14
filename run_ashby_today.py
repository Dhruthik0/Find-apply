#!/usr/bin/env python3
import subprocess
import time
import json
import os
import csv
import base64
import re
from datetime import datetime, timedelta
from experience_filter import is_valid_fresher_job, DOMAIN_BLACKLIST, STRICT_SENIOR_BLACKLIST
from otp_helper import solve_chrome_tab_otp
import chrome_tab_manager
import config

RESUME_PATH = config.RESUME_PATH
APPLIED_CSV = config.APPLIED_CSV
CANONICAL_CSV = config.CANONICAL_CSV
QUEUE_FILE = '/tmp/vetted_ashby_today.json'
TARGET_TOTAL = config.TARGET_TOTAL
MAX_ASHBY_TODAY = 150
TAB_IDX = 4
C = config.CANDIDATE

SENIOR_BLACKLIST = STRICT_SENIOR_BLACKLIST + [
    '3+ year', '4+ year', '5+ year', '6+ year', '7+ year', '8+ year'
]

PDF_B64 = ""
if os.path.exists(RESUME_PATH):
    with open(RESUME_PATH, 'rb') as f:
        PDF_B64 = base64.b64encode(f.read()).decode('utf-8')
else:
    print(f"[Ashby] Warning: resume not found at {RESUME_PATH}")

GENERIC_COMPANIES = {'confidential', 'companynameconfidential', 'techstartup', 'companyname', 'clientof', 'hiringfor'}
FAILED_FILE = '/tmp/failed_ashby_jobs.json'

def get_failed_jobs():
    if os.path.exists(FAILED_FILE):
        try:
            with open(FAILED_FILE) as f:
                return set(json.load(f))
        except:
            return set()
    return set()

def record_failed_job(u, jid=""):
    failed = get_failed_jobs()
    if u: failed.add(u)
    if jid: failed.add(jid)
    try:
        with open(FAILED_FILE, 'w') as f:
            json.dump(list(failed), f)
    except:
        pass

def get_stats():
    applied = set()
    total_applied = 0
    today_ashby = 0
    today_str = datetime.now().strftime("%Y-%m-%d")
    recent_companies = set()
    cutoff_date = datetime.now() - timedelta(days=7)
    if os.path.exists(APPLIED_CSV):
        with open(APPLIED_CSV, 'r', encoding='utf-8', errors='ignore') as f:
            for r in csv.reader(f):
                if len(r) >= 6 and r[5].strip() == 'applied':
                    total_applied += 1
                    u = r[3].strip()
                    applied.add(u)
                    m = re.search(r'([a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12})', u)
                    if m:
                        applied.add(m.group(1))
                    if r[0].strip().startswith(today_str) and 'ashbyhq.com' in u:
                        today_ashby += 1
                    try:
                        app_date = datetime.strptime(r[0].strip(), "%Y-%m-%d")
                        if app_date >= cutoff_date:
                            c_name = re.sub(r'[^a-z0-9]', '', r[1].strip().lower())
                            if c_name and c_name not in GENERIC_COMPANIES:
                                recent_companies.add(c_name)
                    except Exception:
                        pass
    return applied, total_applied, today_ashby, recent_companies

def run_chrome_js(js_code):
    return chrome_tab_manager.run_tab_js(TAB_IDX, js_code)

def apply_ashby_job(job):
    company = job['company']
    title = job['title']
    url = job['url'].rstrip('/')
    apply_url = url if url.endswith('/application') else f"{url}/application"
    jid = job.get('id', '')

    # Strict fresher validation (0 or 1 year experience ONLY)
    is_fresher, reason = is_valid_fresher_job(title, "", apply_url, company_name=company)
    if not is_fresher:
        print(f"[REJECT-NON-FRESHER] [{company}] {title}: {reason}")
        return False

    t_low = title.lower()
    if any(re.search(r'\b' + re.escape(s) + r'\b', t_low) for s in SENIOR_BLACKLIST):
        print(f"[SKIP-SENIOR] [{company}] {title}")
        return False
    if any(re.search(r'\b' + re.escape(d) + r'\b', t_low) for d in DOMAIN_BLACKLIST):
        print(f"[SKIP-DOMAIN] [{company}] {title}")
        return False

    applied, total_applied, today_ashby, recent_companies = get_stats()
    comp_clean = re.sub(r'[^a-z0-9]', '', company.lower().strip())
    if comp_clean and comp_clean not in GENERIC_COMPANIES and comp_clean in recent_companies:
        print(f"[SKIP-7DAY-COMPANY-LIMIT] Already applied to '{company}' in past 7 days.")
        return False

    if apply_url in applied or url in applied or jid in applied:
        print(f"[SKIP] Already applied: [{company}] {title}")
        return False

    if today_ashby >= MAX_ASHBY_TODAY:
        print(f"[CAP] Ashby daily limit ({MAX_ASHBY_TODAY}) reached!")
        return False

    if total_applied >= TARGET_TOTAL:
        print(f"[TARGET] Grand target {TARGET_TOTAL} reached!")
        return False

    print(f"\n==========================================")
    print(f"[{datetime.now().strftime('%H:%M:%S')}] Applying to: [{company}] {title}")
    print(f"URL: {apply_url}")
    print(f"Ashby Today: {today_ashby} / {MAX_ASHBY_TODAY} | Total Applied: {total_applied} / {TARGET_TOTAL}")
    print(f"==========================================")

    # Navigate
    chrome_tab_manager.set_tab_url(TAB_IDX, apply_url)
    # Wait up to 12s for form inputs to actually exist
    for _ in range(12):
        m_check = run_chrome_js("(() => !!document.getElementById('_systemfield_name') || !!document.querySelector('input[name*=\"name\" i], input[type=\"email\"]'))()")
        if m_check == "true":
            break
        time.sleep(1.0)
    time.sleep(1.5)

    # Check captcha or closed
    inspect_raw = run_chrome_js(r'''
    (() => {
        const bodyText = (document.body.innerText || '').toLowerCase();
        const hasInteractiveCaptcha = Array.from(document.querySelectorAll("iframe")).some(f => {
            const src = (f.src || "").toLowerCase();
            return src.includes("recaptcha/api2/bframe") || src.includes("hcaptcha.com/box") || src.includes("challenges.cloudflare.com");
        }) || bodyText.includes("i am not a robot") || bodyText.includes("verify you are human") || bodyText.includes("complete the security check");

        const isNotFound = bodyText.includes('page not found') || bodyText.includes('the page you requested was not found');
        const hasForm = !isNotFound && !!document.querySelector('form, [class*="application-form"], #_systemfield_name, .ashby-application-form-field-entry, [class*="jobPostingForm"], button.ashby-application-form-submit-button, input[type="file"]');
        const isClosed = bodyText.includes('no longer accepting applications') || bodyText.includes('this job is closed');
        const alreadyApplied = bodyText.includes('you have already applied') || bodyText.includes('application submitted') || bodyText.includes('application success');
        return JSON.stringify({
            hasCaptcha: hasInteractiveCaptcha,
            hasForm: hasForm,
            isClosed: isClosed,
            isNotFound: isNotFound,
            alreadyApplied: alreadyApplied
        });
    })()
    ''')
    try:
        pdict = json.loads(inspect_raw)
    except:
        pdict = {}

    if pdict.get('hasCaptcha'):
        print("  -> Captcha detected. Skipping immediately.")
        record_failed_job(apply_url, jid)
        return False
    if pdict.get('isNotFound'):
        print("  -> Page not found (404). Skipping immediately.")
        record_failed_job(apply_url, jid)
        return False
    if pdict.get('isClosed'):
        print("  -> Job is closed. Skipping.")
        record_failed_job(apply_url, jid)
        return False
    if pdict.get('alreadyApplied'):
        print("  -> Already applied previously. Skipping.")
        record_failed_job(apply_url, jid)
        return False
    if not pdict.get('hasForm'):
        print("  -> No application form found. Skipping.")
        record_failed_job(apply_url, jid)
        return False

    # Autofill fields
    fill_js = r'''
    (() => {
        const C = __CANDIDATE_JSON__;
        function setVal(el, val) {
            if (!el) return;
            el.focus();
            const nativeSetter = Object.getOwnPropertyDescriptor(
                el instanceof HTMLTextAreaElement ? window.HTMLTextAreaElement.prototype : window.HTMLInputElement.prototype,
                "value"
            )?.set;
            if (nativeSetter) nativeSetter.call(el, val);
            else el.value = val;
            el.dispatchEvent(new Event('input', { bubbles: true }));
            el.dispatchEvent(new Event('change', { bubbles: true }));
            el.blur();
        }

        const nameInp = document.getElementById('_systemfield_name') || document.querySelector('input[name*="name"]:not([name*="first"]):not([name*="last"])');
        if (nameInp) setVal(nameInp, C.full_name);
        const firstInp = document.querySelector('input[name*="first" i], input[placeholder*="first" i]');
        if (firstInp) setVal(firstInp, C.first_name);
        const lastInp = document.querySelector('input[name*="last" i], input[placeholder*="last" i]');
        if (lastInp) setVal(lastInp, C.last_name);
        const emailInp = document.getElementById('_systemfield_email') || document.querySelector('input[type="email"], input[name*="email" i]');
        if (emailInp) setVal(emailInp, C.email);
        const phoneInp = document.getElementById('_systemfield_phone') || document.querySelector('input[type="tel"], input[name*="phone" i]');
        if (phoneInp) setVal(phoneInp, C.phone);

        // Iterate through all field entries
        document.querySelectorAll('.ashby-application-form-field-entry, fieldset, div[class*="field"]').forEach(entry => {
            const heading = (entry.innerText.split('\n')[0] || '').toLowerCase();
            const textInp = entry.querySelector('input:not([type="checkbox"]):not([type="radio"]):not([type="file"]):not([type="submit"]):not([type="button"]):not(.ashby-application-form-input-autocomplete):not([role="combobox"]), textarea');
            
            if (textInp) {
                if (textInp.classList.contains('ashby-application-form-input-date') || (textInp.placeholder || '').toLowerCase().includes('date') || heading.includes('date') || heading.includes('graduat')) {
                    setVal(textInp, C.graduation_date);
                } else if (heading.includes('name')) setVal(textInp, C.full_name);
                else if (heading.includes('email')) setVal(textInp, C.email);
                else if (heading.includes('phone')) setVal(textInp, C.phone);
                else if (heading.includes('linkedin')) setVal(textInp, C.linkedin_url);
                else if (heading.includes('github')) setVal(textInp, C.github_url);
                else if (heading.includes('website') || heading.includes('portfolio') || heading.includes('url') || heading.includes('link') || heading.includes('exercise') || heading.includes('project') || textInp.type === 'url') setVal(textInp, C.portfolio_url || C.github_url);
                else if (heading.includes('school') || heading.includes('university') || heading.includes('college')) setVal(textInp, C.university);
                else if (heading.includes('degree')) setVal(textInp, C.degree);
                else if (heading.includes('major') || heading.includes('discipline') || heading.includes('study')) setVal(textInp, C.major);
                else if (heading.includes('hear') || heading.includes('source') || heading.includes('referral')) setVal(textInp, C.referral_source);
                else if (heading.includes('company')) setVal(textInp, C.current_company);
                else if (heading.includes('notice')) setVal(textInp, C.notice_period_days);
                else if (heading.includes('salary') || heading.includes('ctc') || heading.includes('compensation')) setVal(textInp, C.expected_ctc_inr);
                else if (heading.includes('experience') || heading.includes('years') || textInp.type === 'number') setVal(textInp, C.experience_years);
                else if (heading.includes('city') || heading.includes('location') || heading.includes('located') || heading.includes('based') || heading.includes('working from') || heading.includes('country')) setVal(textInp, C.location);
                else if (textInp.tagName.toLowerCase() === 'textarea') {
                    setVal(textInp, C.summary);
                } else if (!textInp.value) {
                    if (textInp.type === 'url') setVal(textInp, C.github_url);
                    else if (textInp.type === 'number') setVal(textInp, '0');
                    else setVal(textInp, 'Fresher / Open to Opportunities');
                }
            }

            // Button choices (e.g. Yes/No pills)
            const buttons = Array.from(entry.querySelectorAll('button'));
            if (buttons.length > 0) {
                let choiceBtn = null;
                if (heading.includes('sponsor') || heading.includes('visa')) {
                    choiceBtn = entry.querySelector('button[data-option="no"]') || buttons.find(b => b.innerText.trim().toLowerCase() === 'no');
                } else if (heading.includes('authorized') || heading.includes('eligible') || heading.includes('legally')) {
                    choiceBtn = entry.querySelector('button[data-option="yes"]') || buttons.find(b => b.innerText.trim().toLowerCase() === 'yes');
                } else {
                    choiceBtn = entry.querySelector('button[data-option="yes"]') || buttons.find(b => b.innerText.trim().toLowerCase() === 'yes') || buttons[0];
                }
                if (choiceBtn) {
                    choiceBtn.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }));
                    choiceBtn.dispatchEvent(new MouseEvent('mouseup', { bubbles: true }));
                    choiceBtn.dispatchEvent(new MouseEvent('click', { bubbles: true }));
                    choiceBtn.click();
                }
            }

            // Select elements
            const selectEl = entry.querySelector('select');
            if (selectEl && selectEl.options.length > 1) {
                selectEl.selectedIndex = 1;
                selectEl.dispatchEvent(new Event('change', { bubbles: true }));
            }
        });

        // Dedicated Education History Handler
        const eduContainer = document.querySelector('[data-field-path*="education"], [class*="EducationEntry"], .ashby-application-form-input-education-entry');
        if (eduContainer) {
            const schoolInp = eduContainer.querySelector('input[placeholder*="Search schools" i], input[id*="education_history-school" i], .ashby-application-form-input-autocomplete');
            if (schoolInp) {
                schoolInp.focus();
                schoolInp.select();
                try {
                    document.execCommand('selectAll', false, null);
                    document.execCommand('insertText', false, 'Technology');
                } catch(e) {
                    schoolInp.value = 'Technology';
                }
                schoolInp.dispatchEvent(new Event('input', { bubbles: true }));
                schoolInp.dispatchEvent(new Event('change', { bubbles: true }));
            }
            const degreeInp = eduContainer.querySelector('input[id*="education_history-degree" i], input[placeholder*="Bachelor" i]');
            if (degreeInp) setVal(degreeInp, C.degree);
            
            const majorInp = eduContainer.querySelector('input[id*="education_history-major" i], input[placeholder*="Computer Science" i]');
            if (majorInp) setVal(majorInp, C.major);

            const startSelects = eduContainer.querySelectorAll('#_systemfield_education_history-startDate select, [id*="startDate"] select');
            if (startSelects.length >= 2) {
                startSelects[0].value = String(parseInt(C.graduation_start_month || '12', 10));
                startSelects[0].dispatchEvent(new Event('change', { bubbles: true }));
                startSelects[1].value = C.graduation_start_year;
                startSelects[1].dispatchEvent(new Event('change', { bubbles: true }));
            }

            const endSelects = eduContainer.querySelectorAll('#_systemfield_education_history-endDate select, [id*="endDate"] select');
            if (endSelects.length >= 2) {
                endSelects[0].removeAttribute('disabled');
                endSelects[0].value = String(parseInt(C.graduation_end_month || '8', 10));
                endSelects[0].dispatchEvent(new Event('change', { bubbles: true }));
                endSelects[1].removeAttribute('disabled');
                endSelects[1].value = C.graduation_year;
                endSelects[1].dispatchEvent(new Event('change', { bubbles: true }));
            }

            const stillStudentCb = eduContainer.querySelector('input[type="checkbox"][id*="isCurrent" i]');
            if (stillStudentCb && !stillStudentCb.checked) {
                stillStudentCb.click();
                stillStudentCb.checked = true;
                stillStudentCb.dispatchEvent(new Event('change', { bubbles: true }));
            }
        }

        // Dedicated Datepicker inputs handler
        document.querySelectorAll('.ashby-application-form-input-date, input[placeholder*="Pick date" i]').forEach(dInp => {
            setVal(dInp, C.graduation_date);
            dInp.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', keyCode: 13, bubbles: true }));
        });

        // Universal Radio Group Handler: group all radio inputs by name
        const radioGroups = {};
        document.querySelectorAll('input[type="radio"]').forEach(r => {
            const grpName = r.name || 'unnamed_group';
            if (!radioGroups[grpName]) radioGroups[grpName] = [];
            radioGroups[grpName].push(r);
        });
        Object.keys(radioGroups).forEach(name => {
            const list = radioGroups[name];
            if (!list.some(r => r.checked)) {
                const target = list.find(r => r.value === 'given' || (r.value || '').toLowerCase() === 'yes' || r.value === 'true' || r.value === 'notGiven') || list[0];
                if (target) {
                    ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click'].forEach(evt => {
                        target.dispatchEvent(new MouseEvent(evt, { bubbles: true, cancelable: true, view: window }));
                    });
                    target.checked = true;
                    target.dispatchEvent(new Event('change', { bubbles: true }));
                    target.dispatchEvent(new Event('input', { bubbles: true }));
                }
            }
        });

        // Checkbox groups: group by container or name so we only select 1 option per group
        const cbGroups = {};
        document.querySelectorAll('input[type="checkbox"]:not(._input_1svni_78)').forEach(cb => {
            if (cb.closest('.ashby-application-form-input-yesno, [class*="yesno"]')) return;
            const grp = cb.closest('.ashby-application-form-input-checkbox-group, [class*="checkbox-group"], ul, ol, div[role="group"]') || cb.parentElement;
            const key = cb.name || (grp ? (grp.getAttribute('data-field-path') || grp.id || grp.className) : 'misc');
            if (!cbGroups[key]) cbGroups[key] = [];
            cbGroups[key].push(cb);
        });
        Object.keys(cbGroups).forEach(key => {
            const list = cbGroups[key];
            if (!list.some(c => c.checked)) {
                const target = list.find(c => (c.name || '').toLowerCase().includes('he/his') || (c.id || '').toLowerCase().includes('he')) || list[0];
                if (target) {
                    ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click'].forEach(evt => {
                        target.dispatchEvent(new MouseEvent(evt, { bubbles: true, cancelable: true, view: window }));
                    });
                    target.checked = true;
                    target.dispatchEvent(new Event('change', { bubbles: true }));
                    target.dispatchEvent(new Event('input', { bubbles: true }));
                }
            }
        });

        // Standalone checkboxes (agreements, acknowledgements, terms)
        document.querySelectorAll('input[type="checkbox"]:not(._input_1svni_78)').forEach(cb => {
            if (cb.closest('.ashby-application-form-input-yesno, [class*="yesno"]')) return;
            if (!cb.checked) {
                const text = (cb.closest('label')?.innerText || cb.parentElement?.innerText || '').toLowerCase();
                if (text.includes('agree') || text.includes('consent') || text.includes('term') || text.includes('acknowledge') || text.includes('certif')) {
                    cb.click();
                    cb.checked = true;
                    cb.dispatchEvent(new Event('change', { bubbles: true }));
                    cb.dispatchEvent(new Event('input', { bubbles: true }));
                }
            }
        });

        // Dedicated Yes/No pill handler
        document.querySelectorAll('.ashby-application-form-input-yesno, [class*="yesno"]').forEach(yn => {
            const heading = (yn.closest('.ashby-application-form-field-entry')?.innerText || yn.parentElement?.innerText || '').toLowerCase();
            const yesBtn = yn.querySelector('button[data-option="yes"]') || Array.from(yn.querySelectorAll('button')).find(b => b.innerText.trim().toLowerCase() === 'yes');
            const noBtn = yn.querySelector('button[data-option="no"]') || Array.from(yn.querySelectorAll('button')).find(b => b.innerText.trim().toLowerCase() === 'no');
            const targetBtn = (heading.includes('sponsor') || heading.includes('visa')) ? noBtn : yesBtn;
            if (targetBtn) {
                ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click'].forEach(evt => {
                    targetBtn.dispatchEvent(new MouseEvent(evt, { bubbles: true, cancelable: true, view: window }));
                });
                targetBtn.click();
            }
        });

        // All remaining unselected selects
        document.querySelectorAll('select').forEach(sel => {
            if (!sel.disabled && sel.selectedIndex <= 0 && sel.options.length > 1) {
                sel.selectedIndex = 1;
                sel.dispatchEvent(new Event('change', { bubbles: true }));
            }
        });

        // Dismiss cookie banner if present
        const cookieBtn = Array.from(document.querySelectorAll('button')).find(b => {
            const t = (b.innerText||'').trim().toLowerCase();
            return t === 'accept all' || t === 'necessary only';
        });
        if (cookieBtn) cookieBtn.click();

        return 'FILLED_TEXT';
    })()
    '''
    run_chrome_js(fill_js.replace("__CANDIDATE_JSON__", json.dumps(C)))
    time.sleep(0.8)

    # Resolve each Ashby Autocomplete / Combobox sequentially so focus never steals the previous dropdown
    cb_cnt_raw = run_chrome_js("document.querySelectorAll('input.ashby-application-form-input-autocomplete, input[role=\"combobox\"]').length")
    try:
        cb_cnt = int(str(cb_cnt_raw).strip() or "0")
    except Exception:
        cb_cnt = 0

    for cb_idx in range(min(cb_cnt, 8)):
        run_chrome_js(f'''
        (() => {{
            const ac = document.querySelectorAll('input.ashby-application-form-input-autocomplete, input[role="combobox"]')[{cb_idx}];
            if (!ac) return 'MISSING';
            if (ac.value && ac.value.trim().length > 2) return 'ALREADY_SET';
            let p = ac.parentElement;
            let heading = '';
            while (p && p !== document.body) {{
                const h = p.querySelector('label, [class*="heading"], [class*="title"]');
                if (h) {{ heading = h.innerText.toLowerCase(); break; }}
                p = p.parentElement;
            }}
            let query = {json.dumps(C['city'])};
            if (heading.includes('hear') || heading.includes('source') || heading.includes('referral')) {{
                query = 'a';
            }} else if (heading.includes('school') || heading.includes('university') || heading.includes('college')) {{
                query = {json.dumps(C['university'])};
            }} else if (heading.includes('country') || heading.includes('citizenship') || heading.includes('nationality')) {{
                query = {json.dumps(C['country'])};
            }}
            ac.scrollIntoView({{ behavior: 'instant', block: 'center' }});
            ac.focus();
            ac.click();
            try {{
                document.execCommand('selectAll', false, null);
                document.execCommand('insertText', false, query);
            }} catch(e) {{
                const nativeSet = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
                nativeSet.call(ac, query);
            }}
            ac.dispatchEvent(new Event('input', {{ bubbles: true }}));
            ac.dispatchEvent(new Event('change', {{ bubbles: true }}));
            return 'TYPED_' + query;
        }})()
        ''')
        time.sleep(0.95)
        run_chrome_js('''
        (() => {
            const opts = Array.from(document.querySelectorAll('[role="option"], [data-floating-ui-portal] [role="option"], [data-floating-ui-portal] li')).filter(el => el.offsetHeight > 0 && (el.innerText || '').trim().length > 0);
            if (opts.length > 0) {
                const match = opts.find(o => o.innerText.toLowerCase().includes('bengaluru')) ||
                              opts.find(o => o.innerText.trim() === 'India') ||
                              opts.find(o => o.innerText.toLowerCase().includes('india')) ||
                              opts.find(o => o.innerText.toLowerCase().includes('linkedin')) ||
                              opts.find(o => o.innerText.toLowerCase().includes('career')) ||
                              opts.find(o => o.innerText.toLowerCase().includes('online')) ||
                              opts.find(o => o.innerText.toLowerCase().includes('technol')) ||
                              opts.find(o => o.innerText.toLowerCase().includes('institut')) ||
                              opts.find(o => o.innerText.toLowerCase().includes('universit')) ||
                              opts[0];
                if (match) {
                    ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click'].forEach(evt => {
                        match.dispatchEvent(new MouseEvent(evt, { bubbles: true, cancelable: true, view: window }));
                    });
                    match.click();
                    return 'CLICKED_OPTION: ' + match.innerText.trim();
                }
            }
            return 'NO_OPTIONS_OPEN';
        })()
        ''')
        time.sleep(0.4)

    # Attach resume via DataTransfer directly on Ashby file input & dropzone
    attach_js = f'''
    (() => {{
        try {{
            const byteCharacters = atob('{PDF_B64}');
            const byteNumbers = new Array(byteCharacters.length);
            for (let i = 0; i < byteCharacters.length; i++) {{
                byteNumbers[i] = byteCharacters.charCodeAt(i);
            }}
            const byteArray = new Uint8Array(byteNumbers);
            const blob = new Blob([byteArray], {{ type: 'application/pdf' }});
            const file = new File([blob], {json.dumps(C['resume_upload_name'])}, {{ type: 'application/pdf', lastModified: Date.now() }});
            const container = new DataTransfer();
            container.items.add(file);

            const fileInp = document.getElementById('_systemfield_resume') || 
                            document.querySelector('input[type="file"][name*="resume"]') || 
                            Array.from(document.querySelectorAll('input[type="file"]')).pop();
            if (fileInp) {{
                fileInp.files = container.files;
                fileInp.dispatchEvent(new Event('change', {{ bubbles: true }}));
                fileInp.dispatchEvent(new Event('input', {{ bubbles: true }}));
            }}

            const dropzone = fileInp ? (fileInp.closest('div[class*="entry"], .ashby-application-form-field-entry') || fileInp.parentElement) : document.querySelector('[class*="dropzone"]');
            if (dropzone) {{
                ['dragenter', 'dragover', 'drop'].forEach(name => {{
                    dropzone.dispatchEvent(new DragEvent(name, {{
                        bubbles: true,
                        cancelable: true,
                        dataTransfer: container
                    }}));
                }});
            }}
            return 'ATTACHED: ' + {json.dumps(C['resume_upload_name'])};
        }} catch(e) {{
            return 'ERROR: ' + e.toString();
        }}
    }})()
    '''
    run_chrome_js(attach_js)
    time.sleep(1.5)

    # Final sweep: click any remaining open options
    run_chrome_js('''
    (() => {
        const opts = Array.from(document.querySelectorAll('[role="option"], [data-floating-ui-portal] li')).filter(el => (el.innerText || '').trim().length > 0);
        if (opts.length > 0) {
            const match = opts.find(o => o.innerText.trim() === 'India') ||
                          opts.find(o => o.innerText.toLowerCase().includes('india')) ||
                          opts.find(o => o.innerText.toLowerCase().includes('career')) ||
                          opts[0];
            if (match) {
                ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click'].forEach(evt => {
                    match.dispatchEvent(new MouseEvent(evt, { bubbles: true, cancelable: true, view: window }));
                });
                match.click();
            }
        }
    })()
    ''')
    time.sleep(1.0)

    # Human-like pause before submitting to avoid Ashby anti-spam heuristics
    time.sleep(1.5)
    # Submit application
    print("  -> Clicking Submit Application...")
    run_chrome_js('''
    (() => {
        const btn = document.querySelector('.ashby-application-form-submit-button') ||
                    Array.from(document.querySelectorAll('button, input[type="submit"]')).find(b => {
                        const t = (b.innerText || b.value || '').trim().toLowerCase();
                        return (t === 'submit application' || t === 'apply' || t === 'submit') && !b.className.includes('yesno');
                    });
        if (btn) {
            btn.scrollIntoView({ behavior: "smooth", block: "center" });
            ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click'].forEach(evt => {
                btn.dispatchEvent(new MouseEvent(evt, { bubbles: true, cancelable: true, view: window }));
            });
            btn.click();
            return "CLICKED_SUBMIT";
        }
        return "NO_SUBMIT_BUTTON";
    })()
    ''')

    time.sleep(3.0)
    solve_chrome_tab_otp(TAB_IDX, company)

    # Verify confirmation with polling (up to 15s)
    vdict = {}
    for _ in range(12):
        time.sleep(1.0)
        verify_raw = run_chrome_js(r'''
        (() => {
            const rawText = (document.body.innerText || '').toLowerCase();
            const text = rawText.replace(/[\u2018\u2019]/g, "'").replace(/\s+/g, ' ');
            const url = window.location.href.toLowerCase();
            const success = url.includes('/submitted') || 
                            url.includes('/confirmation') || 
                            url.includes('/success') ||
                            text.includes('application was successfully submitted') || 
                            text.includes('application submitted') || 
                            text.includes('application success') ||
                            text.includes('thank you for submitting') ||
                            text.includes('thanks for submitting') ||
                            text.includes('thank you for applying') || 
                            text.includes('thanks for applying') || 
                            text.includes('thank you for your interest') ||
                            text.includes('we have received your application') ||
                            text.includes("we've received your") ||
                            text.includes('application received') ||
                            text.includes('your application has been submitted') ||
                            text.includes("we will contact you") ||
                            text.includes("we'll contact you");
            const isLoading = !!document.querySelector('._loading_zyh3g_82, [class*="loading"], [aria-busy="true"]');
            return JSON.stringify({
                success: success,
                loading: isLoading,
                snippet: (document.body.innerText || '').slice(0, 200).split('\n').join(' ')
            });
        })()
        ''')
        try:
            vdict = json.loads(verify_raw)
            if vdict.get('success'):
                break
        except:
            pass

    if vdict.get('success'):
        today = datetime.now().strftime("%Y-%m-%d")
        with open(APPLIED_CSV, 'a', encoding='utf-8', newline='') as f:
            writer = csv.writer(f)
            writer.writerow([today, company, title, apply_url, 98.0, "applied", "ashby_direct_applied"])
        try:
            with open(CANONICAL_CSV, 'a', encoding='utf-8', newline='') as f:
                writer = csv.writer(f)
                writer.writerow([today, company, title, apply_url, 98.0, "applied", "ashby_direct_applied"])
        except Exception:
            pass
        applied, total_applied, today_ashby, _ = get_stats()
        print(f"  >>> SUCCESS: [{company} - {title}] LOGGED in applied.csv! Cumulative Total: {total_applied} / {TARGET_TOTAL} <<<")
        return True
    else:
        err_msg = ""
        try:
            err_msg = run_chrome_js(r'''
            (() => {
                return JSON.stringify(Array.from(document.querySelectorAll('[role="alert"], .ashby-application-form-error, [class*="error" i], [class*="Error" i]')).map(a => (a.innerText || '').trim()).filter(Boolean).slice(0, 5));
            })()
            ''')
        except:
            pass
        print(f"  -> Submission verification failed. Snippet: {vdict.get('snippet', '')} | Errors: {err_msg}")
        record_failed_job(apply_url, jid)
        return False

def main():
    applied, total_applied, today_ashby, _ = get_stats()
    print("==================================================")
    print("ASHBY BATCH 15 MASTER RUNNER (0-2 YOE Tech Startups)")
    print(f"Current Cumulative Applied: {total_applied} / {TARGET_TOTAL}")
    print(f"Ashby Applied Today: {today_ashby} / {MAX_ASHBY_TODAY}")
    print(f"Remaining to Target: {TARGET_TOTAL - total_applied}")
    print("==================================================")

    if total_applied >= TARGET_TOTAL:
        print(f"TARGET {TARGET_TOTAL} ALREADY REACHED!")
        return

    if not os.path.exists(QUEUE_FILE):
        print(f"Queue file {QUEUE_FILE} not found!")
        return

    with open(QUEUE_FILE, 'r', encoding='utf-8') as f:
        queue = json.load(f)

    applied, total_applied, today_ashby, recent_companies = get_stats()
    failed_jobs = get_failed_jobs()
    SKIP_COMPANIES = {'ramp', 'aurelian', 'amplify', 'bland', 'workos', 'render'}
    fresh_jobs = []
    for job in queue:
        comp = job.get('company', '')
        comp_clean = re.sub(r'[^a-z0-9]', '', comp.lower().strip())
        if comp_clean in SKIP_COMPANIES:
            continue
        u = job.get('url', '').rstrip('/')
        apply_u = u if u.endswith('/application') else f"{u}/application"
        jid = job.get('id', '')
        if apply_u in applied or u in applied or jid in applied or apply_u in failed_jobs or u in failed_jobs or (jid and jid in failed_jobs):
            continue
        if comp_clean and comp_clean not in GENERIC_COMPANIES and comp_clean in recent_companies:
            continue
        fresh_jobs.append(job)

    print(f"Actionable fresh Ashby jobs prioritized: {len(fresh_jobs)} (out of {len(queue)})")

    fail_counts = {}
    for job in fresh_jobs:
        applied, total_applied, today_ashby, recent_companies = get_stats()
        if total_applied >= TARGET_TOTAL:
            print(f"\n*** GRAND TARGET {TARGET_TOTAL} HIT! TERMINATING ASHBY RUNNER. ***")
            break
        if today_ashby >= MAX_ASHBY_TODAY:
            print(f"\n*** TODAY'S ASHBY LIMIT ({MAX_ASHBY_TODAY}) REACHED. STOPPING ASHBY RUNNER. ***")
            break

        comp = job.get('company', '')
        comp_clean = re.sub(r'[^a-z0-9]', '', comp.lower().strip())
        if comp_clean and comp_clean not in GENERIC_COMPANIES and comp_clean in recent_companies:
            print(f"[SKIP-7DAY-COMPANY-LIMIT] Already applied to '{comp}' in past 7 days.")
            continue
        if comp_clean and fail_counts.get(comp_clean, 0) >= 2:
            print(f"[SKIP-COMPANY-RETRY-CAP] Skipping remaining roles for '{comp}' after 2 failures in this batch.")
            continue

        success = apply_ashby_job(job)
        if success:
            time.sleep(2.0)
        elif comp_clean:
            fail_counts[comp_clean] = fail_counts.get(comp_clean, 0) + 1

if __name__ == '__main__':
    main()
