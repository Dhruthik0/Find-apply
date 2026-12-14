#!/usr/bin/env python3
import subprocess
import time
import json
import csv
import re
import os
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from experience_filter import is_valid_fresher_job, DOMAIN_BLACKLIST
from otp_helper import solve_chrome_tab_otp
import chrome_tab_manager
import config

APPLIED_CSV = config.APPLIED_CSV
CANONICAL_CSV = config.CANONICAL_CSV
TARGET_TOTAL = config.TARGET_TOTAL
MAX_UNSTOP_TODAY = 350
TAB_IDX = 5
FAILED_FILE = '/tmp/failed_unstop_jobs.json'
C = config.CANDIDATE

def get_failed_jobs():
    if os.path.exists(FAILED_FILE):
        try:
            with open(FAILED_FILE) as f:
                return set(json.load(f))
        except Exception:
            return set()
    return set()

def record_failed_job(u, jid=""):
    failed = get_failed_jobs()
    if u: failed.add(u)
    if jid: failed.add(jid)
    try:
        with open(FAILED_FILE, 'w') as f:
            json.dump(list(failed), f)
    except Exception:
        pass

PAGES = [
    'https://unstop.com/job/fresher-jobs?usertype=fresher&fresherPassingOutYear=2026&oppstatus=open',
    'https://unstop.com/jobs/web-developer?oppstatus=open',
    'https://unstop.com/jobs/software-developer?oppstatus=open',
    'https://unstop.com/jobs/python-developer?oppstatus=open',
    'https://unstop.com/jobs/frontend-developer?oppstatus=open',
    'https://unstop.com/jobs/backend-developer?oppstatus=open',
    'https://unstop.com/jobs/full-stack-developer?oppstatus=open',
    'https://unstop.com/jobs/data-scientist?oppstatus=open',
    'https://unstop.com/jobs/data-analyst?oppstatus=open',
    'https://unstop.com/jobs/ai-engineer?oppstatus=open',
    'https://unstop.com/jobs/qa-engineer?oppstatus=open',
    'https://unstop.com/internship/web-development?oppstatus=open',
    'https://unstop.com/internship/data-science?oppstatus=open',
    'https://unstop.com/internship/python-development?oppstatus=open',
    'https://unstop.com/internship/backend-development?oppstatus=open',
    'https://unstop.com/internship/frontend-development?oppstatus=open',
    'https://unstop.com/internship/full-stack-development?oppstatus=open',
    'https://unstop.com/internship/machine-learning?oppstatus=open',
    'https://unstop.com/internship/artificial-intelligence?oppstatus=open',
    'https://unstop.com/internship/software-testing?oppstatus=open',
    'https://unstop.com/internship/cloud-computing?oppstatus=open',
    'https://unstop.com/internship/cyber-security?oppstatus=open',
    'https://unstop.com/internship/mobile-app-development?oppstatus=open',
    'https://unstop.com/internship/devops?oppstatus=open'
]

ALLOWED_TECH = [
    'software', 'developer', 'engineer', 'sde', 'full stack', 'fullstack', 
    'frontend', 'front end', 'backend', 'back end', 'web developer', 'web development',
    'android', 'react', 'python', 'java developer', 'java development', 'node', 'django', 'golang',
    'machine learning', 'artificial intelligence', 'data analyst', 'data engineer',
    'data scientist', 'qa', 'testing', 'tester', 'sdet', 'programmer', 'cloud', 'devops', 'cyber',
    'ai', 'flutter', 'application developer', 'app development', 'mobile development'
]

MNC_BLACKLIST = [
    'google', 'amazon', 'microsoft', 'apple', 'meta', 'palantir', 'stripe', 'cisco',
    'amd', 'texas instruments', 'accenture', 'deloitte', 'qualcomm', 'wipro', 'infosys',
    'tcs', 'tata consultancy', 'cognizant', 'capgemini', 'ey', 'ernst & young', 'kpmg',
    'pwc', 'hdfc', 'icici', 'abb', 'arrow electronics', 'okta', 'teradata', 'ibm', 'oracle',
    'sap', 'intel', 'nvidia', 'salesforce', 'rubrik', 'hitachi', 'hcl', 'hcltech', 'hclsoftware',
    'tech mahindra', 'ltimindtree', 'mphasis', 'hexaware', 'genpact', 'mindtree', 
    'birlasoft', 'zensar', 'kpith', 'cyient', 'ntt', 'globallogic', 'sopra steria', 'virtusa',
    'cgi', 'dxc', 'atos', 'nagarro', 'sonata software', 'persistent systems', 'sandvik', 'reliance',
    'eaton', 'flextronics', 'honeywell', 'bharat electronics', 'ge healthcare', 'hsbc', 'bata'
]

DOMAIN_BLACKLIST = [
    'marketing', 'sales', 'growth', 'seo', 'content', 'telecall', 
    'customer success', 'customer support', 'recruiter', 'hr', 
    'mechanical', 'civil', 'designer', 'product manager', 'technical support',
    'non voice', 'voice process', 'bpo', 'telecaller', 'taxation', 'account',
    'auditor', 'audit', 'buyer', 'residential', 'market research', 'finance',
    'trainer', 'operations associate', 'teaching', 'mentor', 'commissioning',
    'hardware', 'electrical', 'petrochem', 'petroleum', 'metallurgy', 'det trainee',
    'jewellery', 'jewelry', 'gems', 'gemology', 'gold star', 'relationship', 'counselor',
    'consultant', 'officer', 'executive', 'insurance', 'loan', 'credit', 'branch', 'data entry',
    'media', 'video', 'graphic', 'social media', 'outreach', 'counselling'
]

SENIOR_BLACKLIST = [
    'senior', 'sr.', 'sr ', 'lead', 'principal', 'staff', 'director', 
    'manager', 'head of', 'architect', 'expert', '3+ year', '4+ year', 
    '5+ year', 'sde 2', 'sde 3', 'sde2', 'sde3', 'sde ii', 'sde iii'
]

def run_js(js, timeout=20):
    return chrome_tab_manager.run_tab_js(TAB_IDX, js, timeout=timeout)

def navigate(url):
    chrome_tab_manager.set_tab_url(TAB_IDX, url)
    time.sleep(3.5)

GENERIC_COMPANIES = {'confidential', 'companynameconfidential', 'techstartup', 'companyname', 'clientof', 'hiringfor'}

def get_stats():
    applied_urls = set()
    total_applied = 0
    today_unstop = 0
    today_str = datetime.now().strftime("%Y-%m-%d")
    recent_companies = set()
    cutoff_date = datetime.now() - timedelta(days=7)
    if os.path.exists(APPLIED_CSV):
        with open(APPLIED_CSV, 'r', encoding='utf-8', errors='ignore') as f:
            for r in csv.reader(f):
                if len(r) >= 6 and r[5].strip() == 'applied':
                    total_applied += 1
                    u = r[3].strip().rstrip('/')
                    applied_urls.add(u)
                    m = re.search(r'-(\d+)$', u)
                    if m: applied_urls.add(m.group(1))
                    if r[0].strip().startswith(today_str) and ('unstop.com' in u or 'unstop' in r[6].lower()):
                        today_unstop += 1
                    try:
                        app_date = datetime.strptime(r[0].strip(), "%Y-%m-%d")
                        if app_date >= cutoff_date:
                            c_name = re.sub(r'[^a-z0-9]', '', r[1].strip().lower())
                            if c_name and c_name not in GENERIC_COMPANIES:
                                recent_companies.add(c_name)
                    except Exception:
                        pass
    return applied_urls, today_unstop, total_applied, recent_companies

def solve_unstop_form():
    base_js = r'''(() => {
        const C = __CANDIDATE_JSON__;
        const clickInput = (inp) => {
            if (!inp) return;
            const lbl = inp.id ? document.querySelector('label[for="' + inp.id + '"]') : null;
            if (lbl) lbl.click();
            else {
                const wrap = inp.closest('mat-radio-button, mat-checkbox, un-radio, un-checkbox') || inp.parentElement;
                if (wrap) wrap.click();
                else inp.click();
            }
            inp.checked = true;
            inp.dispatchEvent(new Event('change', { bubbles: true }));
        };

        const setNativeVal = (el, val) => {
            if (!el) return;
            el.focus();
            el.dispatchEvent(new Event('focus', { bubbles: true }));
            const valueSetter = Object.getOwnPropertyDescriptor(el, 'value')?.set ||
                                Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), 'value')?.set;
            if (valueSetter) valueSetter.call(el, val);
            else el.value = val;
            el.dispatchEvent(new Event('input', { bubbles: true }));
            el.dispatchEvent(new Event('change', { bubbles: true }));
            el.dispatchEvent(new Event('blur', { bubbles: true }));
        };

        // 1. Gender M
        const genderM = document.querySelector('input[name="user_gender"][value="M"]');
        if (genderM) clickInput(genderM);

        // 2. User Type: Fresher (5) or Student (1)
        const fresherInp = document.querySelector('input[name="user_type"][value="5"]:not(:disabled)');
        const studentInp = document.querySelector('input[name="user_type"][value="1"]:not(:disabled)');
        if (fresherInp) clickInput(fresherInp);
        else if (studentInp) clickInput(studentInp);

        // 3. Passout year
        const gradYear = C.graduation_year || '2026';
        const p2026 = document.querySelector(`input[name="passout_year"][value="${gradYear}"]:not(:disabled)`) || 
                      document.querySelector('input[name="passout_year"]:not(:disabled)');
        if (p2026) clickInput(p2026);

        // 4. Acceptance checkbox
        const accInp = document.getElementById('acceptance-input') || document.querySelector('input[name="acceptance"]');
        if (accInp && !accInp.checked) clickInput(accInp);

        // 5. City (leave autocomplete click to Python if empty)
        const cityInput = document.getElementById('cities_input') || document.querySelector('input[name="player_location"]');
        if (cityInput && cityInput.value && cityInput.value.toLowerCase().includes('undefined')) {
            setNativeVal(cityInput, '');
        }

        // 6. Name: Ensure proper Title Case
        const fnInput = document.getElementById('player_firstname');
        if (fnInput && C.first_name && fnInput.value.toUpperCase() === C.first_name.toUpperCase()) setNativeVal(fnInput, C.first_name);

        // 7. Screening inputs
        const textInputs = Array.from(document.querySelectorAll('input[type="text"]:not([id*="mat-input"]), textarea'));
        textInputs.forEach(ti => {
            if (ti.id === 'player_firstname' || ti.id === 'player_name_last' || ti.id.includes('organisation') || ti.id === 'cities_input') return;
            let p = ti;
            for (let i = 0; i < 5 && p; i++) {
                p = p.parentElement;
                if (p && p.innerText && p.innerText.includes('*')) break;
            }
            let txt = p ? p.innerText.toLowerCase() : '';
            let ans = 'Yes';
            if (txt.includes('about yourself') || txt.includes('why') || txt.includes('describe')) {
                ans = C.cover_letter;
            } else if (txt.includes('timeline') || txt.includes('available')) ans = C.notice_period_text;
            else if (txt.includes('notice')) ans = C.notice_period_text;
            else if (txt.includes('compensation') || txt.includes('ctc') || txt.includes('salary') || txt.includes('stipend')) ans = C.expected_stipend_inr;
            else if (txt.includes('experience') || txt.includes('years')) ans = C.experience_years;
            else if (txt.includes('portfolio') || txt.includes('github') || txt.includes('link') || txt.includes('samples')) ans = C.github_url;
            else if (txt.includes('qualification') || txt.includes('degree')) ans = C.degree + ' ' + C.major;

            setNativeVal(ti, ans);
        });

        return 'BASE_SOLVED';
    })()'''
    run_js(base_js.replace("__CANDIDATE_JSON__", json.dumps(C)))
    time.sleep(0.8)

    # Fill Location autocomplete if empty
    has_empty_loc = run_js('(() => { const el = document.querySelector("#cities_input, input[name=\'player_location\']"); return el && el.offsetWidth > 0 && !el.value.trim() ? "EMPTY" : "OK"; })()')
    if has_empty_loc == "EMPTY":
        run_js('''(() => {
            const loc = document.querySelector('#cities_input, input[name="player_location"]');
            if (loc) {
                loc.focus();
                const ns = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
                ns.call(loc, 'Bengaluru');
                loc.dispatchEvent(new Event('input', {bubbles:true}));
                loc.dispatchEvent(new KeyboardEvent('keyup', {bubbles:true, key:'u'}));
            }
        })()''')
        time.sleep(1.2)
        run_js('''(() => {
            const opt = Array.from(document.querySelectorAll('mat-option, .mat-mdc-option')).find(x => x.offsetWidth > 0 && /bengaluru|bangalore/i.test(x.innerText || ''));
            if (opt) opt.click();
        })()''')
        time.sleep(0.5)

    # Handle mat-select dropdowns
    for _ in range(4):
        sel_js = r'''(() => {
            const selects = Array.from(document.querySelectorAll('mat-select')).filter(s => {
                const t = (s.innerText || '').trim();
                return !t || t.toLowerCase().includes('select');
            });
            if (selects.length === 0) return 'NO_EMPTY';
            const s = selects[0];
            const trig = s.querySelector('.mat-mdc-select-trigger') || s;
            trig.click();
            return 'OPENED_' + s.id;
        })()'''
        res_sel = run_js(sel_js)
        if res_sel == 'NO_EMPTY': break
        time.sleep(0.5)

        pick_js = r'''(() => {
            const opts = Array.from(document.querySelectorAll('mat-option, .mat-mdc-option'));
            const target = opts.find(o => {
                const t = o.innerText.toLowerCase();
                return !t.includes('select') && (t.includes('engineering') || t.includes('b.tech') || t.includes('yes') || t.includes('bangalore') || t.includes('bengaluru') || t.includes('gurgaon') || t.includes('remote') || t.includes('pune'));
            }) || opts.find(o => !o.innerText.toLowerCase().includes('select'));
            if (target) {
                target.click();
                return 'PICKED_' + target.innerText.trim();
            }
            return 'NO_TARGET';
        })()'''
        run_js(pick_js)
        time.sleep(0.5)

    # Click Submit / Next
    submit_js = r'''(() => {
        const btn = document.querySelector('[class*="extended_form_submit"], button.btn_min_width.right_icon') || 
                    Array.from(document.querySelectorAll('button')).find(b => {
                        const t = (b.innerText || '').trim().toLowerCase();
                        return (t === 'submit' || t === 'confirm' || t === 'save' || t === 'next') && b.offsetWidth > 0;
                    });
        if (btn) {
            btn.click();
            return 'CLICKED_' + btn.innerText.trim();
        }
        return 'NO_BTN';
    })()'''
    run_js(submit_js)
    time.sleep(3.5)

def apply_candidate(c):
    url = c['url']
    company = c['company'] or 'Tech Startup'
    title = c['title'] or 'Software Engineer'

    applied_urls, today_unstop, total, recent_companies = get_stats()
    comp_clean = re.sub(r'[^a-z0-9]', '', company.lower().strip())
    if comp_clean and comp_clean not in GENERIC_COMPANIES and comp_clean in recent_companies:
        print(f"[SKIP-7DAY-COMPANY-LIMIT] Already applied to '{company}' in past 7 days.")
        return False
    m = re.search(r'-(\d+)$', url)
    jid = m.group(1) if m else url
    failed_jobs = get_failed_jobs()
    if jid in applied_urls or url in applied_urls or jid in failed_jobs or url in failed_jobs:
        return False
    if today_unstop >= MAX_UNSTOP_TODAY or total >= TARGET_TOTAL:
        return False

    print(f"\n==========================================")
    print(f"Applying to [{company}] {title}")
    print(f"URL: {url}")
    print(f"Unstop Today: {today_unstop} / {MAX_UNSTOP_TODAY} | Total Applied: {total} / {TARGET_TOTAL}")
    print(f"==========================================")

    navigate(url)

    # Verify detail page recency, unpaid/salary, and experience before clicking Apply
    detail_raw = run_js(r'''(() => {
        const text = (document.body.innerText || '');
        const lines = text.split('\n').map(l => l.trim()).filter(Boolean);
        const dateLine = lines.find(l => /(?:posted|updated)\s*(?:on|:)?\s*(?:today|yesterday|just now|\d+\s*(?:hours?|days?|mins?)|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec))/i.test(l)) || '';
        return JSON.stringify({ dateLine: dateLine, snippet: text.slice(0, 4000) });
    })()''')
    try:
        dinfo = json.loads(detail_raw)
        if isinstance(dinfo, str): dinfo = json.loads(dinfo)
    except Exception:
        dinfo = {}
    if dinfo.get('snippet'):
        ok_detail, reason_detail = is_valid_fresher_job(title, c.get('exp', ''), url, dinfo.get('dateLine', '') or c.get('date', ''), body_text=dinfo['snippet'], company_name=company, salary_str=c.get('sal', ''))
        if not ok_detail:
            print(f"[SKIP-UNSTOP-DETAIL] [{company}] {title}: {reason_detail}")
            record_failed_job(url, jid)
            return False

    btn_info_js = r'''(() => {
        const text = document.body.innerText;
        const isAlreadyApplied = text.includes("Already Registered") || text.includes("Registered") || text.includes("Application Submitted");
        const btn = document.getElementById("un-register-btn") || Array.from(document.querySelectorAll("button, a, div")).find(b => {
            const t = (b.innerText || '').trim();
            return t === "Quick Apply" || t === "Register" || t === "Apply";
        });
        return JSON.stringify({
            hasBtn: !!btn,
            btnText: btn ? btn.innerText.trim() : '',
            isAlreadyApplied: isAlreadyApplied
        });
    })()'''
    raw_binfo = run_js(btn_info_js)
    try: binfo = json.loads(raw_binfo)
    except: binfo = {}

    if binfo.get('isAlreadyApplied'):
        print("Already applied previously.")
        record_failed_job(url, jid)
        return False
    if not binfo.get('hasBtn'):
        print("No apply button found.")
        record_failed_job(url, jid)
        return False

    btn_text = binfo.get('btnText')
    if btn_text != 'Quick Apply' and btn_text != 'Register':
        print(f"Button is '{btn_text}' (external site). Skipping.")
        record_failed_job(url, jid)
        return False

    # Captcha check (strict for real challenges, ignore invisible aframe telemetry)
    captcha_chk = run_js(r'''(() => {
        const text = (document.body.innerText || '').toLowerCase();
        const hasInteractiveFrame = Array.from(document.querySelectorAll("iframe")).some(f => {
            const s = (f.src || "").toLowerCase();
            return s.includes("recaptcha/api2/bframe") || s.includes("hcaptcha.com/box") || s.includes("challenges.cloudflare.com");
        });
        const hasBlockText = text.includes("i am not a robot") || 
                             text.includes("verify you are human") || 
                             text.includes("complete the security check") ||
                             text.includes("ray id");
        return (hasInteractiveFrame || hasBlockText) ? "CAPTCHA" : "OK";
    })()''')
    if captcha_chk == "CAPTCHA":
        print("[CAPTCHA] Robot / Captcha check detected on Unstop. Skipping immediately in 0 seconds per user instruction.")
        return False

    # Click Apply
    print(f"Clicking Apply button ('{btn_text}')...")
    run_js(r'''(() => {
        const btn = document.getElementById("un-register-btn") || Array.from(document.querySelectorAll("button, a, div")).find(b => {
            const t = (b.innerText || '').trim();
            return t === "Quick Apply" || t === "Register";
        });
        if (btn) btn.click();
    })()''')
    time.sleep(2.5)

    # Check required file
    req_file = run_js(r'''(() => {
        const fileInputs = Array.from(document.querySelectorAll('input[type="file"]'));
        const req = fileInputs.some(f => {
            let p = f.parentElement;
            while (p && !p.innerText.includes('*') && p !== document.body) p = p.parentElement;
            return f.required || (p && p.innerText.includes('*'));
        });
        return req ? 'REQ_FILE' : 'NO_REQ_FILE';
    })()''')
    if req_file == 'REQ_FILE':
        print("Requires cover letter file upload. Skipping.")
        record_failed_job(url, jid)
        return False

    # Check form state
    state_js = r'''(() => {
        const text = (document.body.innerText || '').toLowerCase();
        const curUrl = window.location.href;
        const isBlocked = text.includes('unfortunately, you cannot apply') || 
                          text.includes('not from the location') || 
                          text.includes('you are not eligible') ||
                          text.includes('do not match the following eligibility');
        const isSuccess = curUrl.includes('/register/success') || text.includes('registration successful') || text.includes('application submitted') || text.includes('thank you for applying');
        const hasForm = curUrl.includes('/register') || !!document.getElementById('acceptance-input') || !!document.getElementById('player_firstname');
        return JSON.stringify({ isSuccess: isSuccess, hasForm: hasForm, isBlocked: isBlocked });
    })()'''
    raw_st = run_js(state_js)
    try: st_info = json.loads(raw_st)
    except: st_info = {}

    if st_info.get('isBlocked'):
        print("[INELIGIBLE] Location or eligibility restriction detected on Unstop. Skipping immediately.")
        record_failed_job(url, jid)
        return False

    if st_info.get('hasForm') and not st_info.get('isSuccess'):
        print("Solving registration form...")
        for step in range(3):
            solve_unstop_form()
            time.sleep(2.0)
            solve_chrome_tab_otp(TAB_IDX, "Unstop")
            chk_done = run_js(r'''(() => {
                const text = document.body.innerText;
                const curUrl = window.location.href;
                return (curUrl.includes('/register/success') || text.includes('Registration Successful') || text.includes('Application Submitted') || text.includes('Registered')) ? 'DONE' : 'NOT_DONE';
            })()''')
            if chk_done == 'DONE':
                break

    # Verification
    verify_js = r'''(() => {
        const text = document.body.innerText;
        const curUrl = window.location.href;
        const isSuccess = curUrl.includes('/register/success') || 
                          text.includes('Registration Successful') || 
                          text.includes('Application Submitted') ||
                          text.includes('Thank you for applying') ||
                          text.includes('Registered') ||
                          text.includes('Successfully Applied') ||
                          text.includes('successfully applied');
        return JSON.stringify({ success: isSuccess, url: curUrl });
    })()'''
    raw_v = run_js(verify_js)
    try: vinfo = json.loads(raw_v)
    except: vinfo = {}

    if vinfo.get('success'):
        today_str = datetime.now().strftime('%Y-%m-%d')
        with open(APPLIED_CSV, 'a', encoding='utf-8', newline='') as f:
            csv.writer(f).writerow([today_str, company, title, url, 95.0, 'applied', 'unstop_direct_applied'])
        try:
            with open(CANONICAL_CSV, 'a', encoding='utf-8', newline='') as f:
                csv.writer(f).writerow([today_str, company, title, url, 95.0, 'applied', 'unstop_direct_applied'])
        except Exception:
            pass
        applied_urls, today_unstop, total, _ = get_stats()
        print(f"\n>>> SUCCESS! Logged [{company} - {title}] in applied.csv! Total: {total} / {TARGET_TOTAL} | Unstop: {today_unstop} / {MAX_UNSTOP_TODAY} <<<\n")
        return True
    else:
        print("Application confirmation receipt not detected.")
        record_failed_job(url, jid)
        return False

def collect_cards_from_page():
    # Dynamic scroll to load multiple batches of cards
    for _ in range(5):
        run_js("window.scrollTo(0, document.body.scrollHeight);")
        time.sleep(1.0)

    js = r'''(() => {
        try {
            const cards = Array.from(document.querySelectorAll('a'))
                .filter(a => a.href.includes('/internships/') || a.href.includes('/jobs/'))
                .map(a => {
                    const lines = a.innerText.split(String.fromCharCode(10)).map(s => s.trim()).filter(Boolean);
                    const dateLine = lines.find(l => /posted|days? ago|today|yesterday|hours? ago|just now/i.test(l)) || "";
                    const expLine = lines.find(l => /prior experience|\d+\s*-\s*\d+\s*year|fresher/i.test(l)) || "";
                    const salLine = lines.find(l => /lpa|stipend|unpaid|\/month|l\s*-\s*\d+/i.test(l)) || "";
                    return {
                        url: a.href,
                        title: lines[0] || '',
                        company: lines[1] || '',
                        date: dateLine,
                        exp: expLine,
                        sal: salLine
                    };
                }).filter(x => x.title.length > 3 && !x.url.includes('/category/'));
            return JSON.stringify(cards);
        } catch(e) {
            return '[]';
        }
    })()'''
    raw = run_js(js)
    try:
        data = json.loads(raw)
        if isinstance(data, str):
            data = json.loads(data)
        if isinstance(data, list):
            return [x for x in data if isinstance(x, dict)]
        return []
    except:
        return []

def fetch_api_candidates():
    endpoints = [
        f"https://unstop.com/api/public/opportunity/search-result?opportunity={opp}&per_page=50&page={pg}&oppstatus=open"
        for opp in ("internships", "jobs")
        for pg in range(1, 14)
    ]

    def fetch_one(u):
        try:
            req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
            data = json.loads(urllib.request.urlopen(req, timeout=8).read().decode("utf-8", "ignore"))
            return data.get("data", {}).get("data", []) or []
        except Exception:
            return []

    out = []
    with ThreadPoolExecutor(max_workers=8) as ex:
        for rows in ex.map(fetch_one, endpoints):
            for r in rows:
                title = (r.get("title") or "").strip()
                comp = ((r.get("organisation") or {}).get("name") or "").strip()
                seo = (r.get("seo_url") or "").strip()
                url = seo if seo.startswith("http") else ("https://unstop.com/" + seo.lstrip("/"))
                upd = r.get("updated_at") or ""
                jd_obj = r.get("jobDetail") or {}
                jtype = (jd_obj.get("type") or "").lower()
                locs = [str(l).lower() for l in (jd_obj.get("locations") or [])]
                # Skip strict in-office non-Bangalore cities that reject Bengaluru applicants
                if jtype == "in_office" and locs and not any(k in l for l in locs for k in ("bangalore", "bengaluru", "remote", "hybrid", "india", "anywhere")):
                    continue
                min_s = jd_obj.get("min_salary")
                max_s = jd_obj.get("max_salary")
                sal_str = f"₹{min_s}-{max_s}" if (min_s or max_s) else ""
                if min_s == 0 and (max_s is None or max_s == 0):
                    sal_str = "Unpaid"
                jd_txt = json.dumps(jd_obj)
                ok, _ = is_valid_fresher_job(title, "", url, upd, jd_txt, comp, sal_str)
                if ok:
                    out.append({
                        "url": url,
                        "title": title,
                        "company": comp,
                        "date": upd,
                        "exp": "",
                        "sal": sal_str,
                    })
    return out


def main():
    applied_urls, today_unstop, total, _ = get_stats()
    print("=== Unstop Perfect Harvester Started ===")
    print(f"Current Cumulative Applied: {total} / {TARGET_TOTAL}")
    print(f"Unstop Count Today: {today_unstop} / {MAX_UNSTOP_TODAY}")
    print(f"Target Remaining: {TARGET_TOTAL - total}")

    seen_urls = set()

    api_ok = False
    try:
        api_cands = fetch_api_candidates()
        api_ok = True
    except Exception:
        api_cands = []
    print(f"Unstop JSON API discovered {len(api_cands)} strictly qualified <=48h IT candidates.")

    def try_candidates(cards):
        for c in cards:
            applied_urls, today_unstop, total, _ = get_stats()
            if total >= TARGET_TOTAL:
                print(f"\n🎉 GRAND TARGET OF {TARGET_TOTAL} CERTIFIED APPLICATIONS REACHED! 🎉\n")
                return True
            if today_unstop >= MAX_UNSTOP_TODAY:
                print(f"\nDaily Unstop limit of {MAX_UNSTOP_TODAY} reached!\n")
                return True

            if not isinstance(c, dict) or 'url' not in c:
                continue

            u = c['url'].rstrip('/')
            t = c.get('title', '').lower()
            comp = c.get('company', '').lower()
            m = re.search(r'-(\d+)$', u)
            jid = m.group(1) if m else u

            failed_jobs = get_failed_jobs()
            if jid in applied_urls or u in applied_urls or u in seen_urls or jid in failed_jobs or u in failed_jobs:
                continue
            seen_urls.add(u)

            is_fresher, reason = is_valid_fresher_job(c['title'], c.get('exp', ''), u, c.get('date', ''), company_name=c.get('company', ''), salary_str=c.get('sal', ''))
            if not is_fresher:
                continue
            if any(re.search(r'\b' + re.escape(mnc) + r'\b', comp) if len(mnc) <= 4 else mnc in comp for mnc in MNC_BLACKLIST): continue
            if any(re.search(r'\b' + re.escape(sb) + r'\b', t) for sb in SENIOR_BLACKLIST): continue
            if any(re.search(r'\b' + re.escape(db) + r'\b', t) for db in DOMAIN_BLACKLIST) or any(re.search(r'\b' + re.escape(db) + r'\b', comp) for db in DOMAIN_BLACKLIST): continue
            if not any(at in t for at in ALLOWED_TECH): continue

            ok = apply_candidate(c)
            time.sleep(1.5 if ok else 0.8)
        return False

    if try_candidates(api_cands):
        return

    if not api_ok:
        for p in PAGES[:3]:
            applied_urls, today_unstop, total, _ = get_stats()
            if total >= TARGET_TOTAL or today_unstop >= MAX_UNSTOP_TODAY:
                break

            print(f"\nScanning Category Page: {p}")
            navigate(p)
            time.sleep(2.0)
            cards = collect_cards_from_page()
            print(f"Found {len(cards)} cards on page.")
            if try_candidates(cards):
                return

    applied_urls, today_unstop, total, _ = get_stats()
    print("==========================================")
    print(f"Harvester Finished. Total Applied: {total} / {TARGET_TOTAL}")
    print(f"Unstop Today: {today_unstop} / {MAX_UNSTOP_TODAY}")
    print("==========================================")

if __name__ == '__main__':
    main()
