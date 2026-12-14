import subprocess
import json
import time
import re
import csv
import os
import random
from datetime import datetime, timedelta
from experience_filter import is_valid_fresher_job
from otp_helper import solve_chrome_tab_otp
import chrome_tab_manager
import config

APPLIED_CSV = config.APPLIED_CSV
CANONICAL_CSV = config.CANONICAL_CSV
TARGET_TOTAL = config.TARGET_TOTAL
MAX_NK_TODAY = 150
TAB_IDX = 8
FAILED_FILE = '/tmp/failed_naukri_jobs.json'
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

CITY_ROLES = [
    "it-jobs-in-bengaluru",
    "it-jobs-in-hyderabad",
    "it-jobs-in-pune",
    "it-jobs-in-chennai",
    "it-jobs-in-mumbai",
    "remote-it-jobs",
    "startup-jobs"
]

HIGH_VOLUME_FEEDS = [
    "developer-jobs",
    "react-jobs",
    "cloud-jobs",
    "it-jobs",
    "software-jobs",
    "software-developer-jobs",
    "software-engineer-jobs",
    "web-developer-jobs",
    "frontend-jobs",
    "full-stack-jobs",
    "python-jobs",
    "java-jobs",
    "qa-jobs",
    "testing-jobs",
    "data-analyst-jobs",
    "ai-jobs",
    "flutter-jobs",
    "android-jobs",
    "node-jobs",
    "internship-jobs",
    "trainee-jobs",
    "fresher-jobs",
    "graduate-engineer-trainee-jobs",
    "backend-developer-jobs",
    "react-js-jobs",
    "machine-learning-jobs",
    "sdet-jobs",
    "software-trainee-jobs",
    "bangalore-fresher-jobs",
    "full-stack-developer-jobs",
    "junior-developer-jobs",
    "associate-software-engineer-jobs",
    "mern-stack-jobs",
    "golang-jobs",
    "devops-engineer-jobs",
    "cyber-security-jobs",
    "data-science-jobs",
    "remote-software-developer-jobs"
]

QUERIES = []
# Prioritize top tech hubs first with 5-page pagination for recent (<48h) jobs
for role in CITY_ROLES:
    QUERIES.append(f"https://www.naukri.com/{role}?experience=0&jobAge=2")
    for page in range(2, 6):
        QUERIES.append(f"https://www.naukri.com/{role}-{page}?experience=0&jobAge=2")

for role in HIGH_VOLUME_FEEDS:
    QUERIES.append(f"https://www.naukri.com/{role}?experience=0&jobAge=2")
    for page in range(2, 5):
        QUERIES.append(f"https://www.naukri.com/{role}-{page}?experience=0&jobAge=2")

MNC_BLACKLIST = [
    'google', 'amazon', 'microsoft', 'apple', 'meta', 'palantir', 'stripe', 'cisco',
    'amd', 'texas instruments', 'accenture', 'deloitte', 'qualcomm', 'wipro', 'infosys',
    'tcs', 'tata consultancy', 'cognizant', 'capgemini', 'ey', 'ernst & young', 'kpmg',
    'pwc', 'hdfc', 'icici', 'abb', 'arrow electronics', 'okta', 'teradata', 'ibm', 'oracle',
    'sap', 'intel', 'nvidia', 'salesforce', 'rubrik', 'hitachi', 'hcl', 'hcltech', 'hclsoftware',
    'tech mahindra', 'lti', 'ltimindtree', 'mphasis', 'hexaware', 'genpact', 'mindtree', 
    'birlasoft', 'zensar', 'kpith', 'cyient', 'ntt', 'globallogic', 'sopra steria', 'virtusa',
    'cgi', 'dxc', 'atos', 'nagarro', 'sonata software', 'persistent systems', 'sandvik',
    'associative', 'ongc', 'oil and natural gas', 'iocl', 'hpcl', 'bpcl', 'gail', 'bhel', 'ntpc', 'sail'
]

SENIOR_BLACKLIST = [
    'senior', 'sr.', 'sr ', 'lead', 'principal', 'staff', 'director', 
    'manager', 'head of', 'architect', 'expert', '3+ year', '4+ year', 
    '5+ year', 'sde 2', 'sde 3', 'sde2', 'sde3', 'sde ii', 'sde iii',
    'level 2', 'level 3', 'l2', 'l3'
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
    'pharma', 'pharmacy', 'spinning', 'textile', 'bakery', 'restaurant', 'food', 'f&b', 'production', 
    'manufacturing', 'chemical', 'biotech', 'civil', 'mechanical', 'electrical', 'telecom', 'field role', 'supervisor',
    'solar', 'energy', 'power', 'hvac', 'marine', 'construction', 'site', 'plant', 'structural', 'piping', 'welding',
    'automobile', 'automotive', 'battery', 'safety officer',
    'chemist', 'chemistry', 'laboratory', 'lab tech', 'lab testing', 'air testing', 'water testing', 'food testing', 'environmental', 'clinical', 'ndt', 'qc', 'qa qc', 'qa/qc',
    'geology', 'geologist', 'microbiologist', 'pathology', 'paramedical', 'nursing', 'nurse',
    'offshore', 'rig', 'drilling', 'refinery'
]

TECH_ALLOWLIST = [
    'software', 'developer', 'sde', 'full stack', 'fullstack', 
    'frontend', 'front end', 'backend', 'back end', 'web dev', 'web app', 'android', 'ios',
    'react', 'python', 'java', 'node', 'django', 'golang', 'c++', 'c#', '.net', 'sql',
    'machine learning', 'artificial intelligence', 'data analyst', 'data engineer',
    'data scientist', 'qa', 'sdet', 'test engineer', 'automation test', 'programmer', 
    'cloud', 'devops', 'cyber', 'software engineer', 'systems engineer', 'infrastructure engineer',
    'network engineer', 'security engineer', 'solutions engineer', 'application engineer'
]

GENERIC_COMPANIES = {'confidential', 'companynameconfidential', 'techstartup', 'companyname', 'clientof', 'hiringfor'}

def get_stats():
    applied = set()
    total = 0
    nk_today_count = 0
    today_str = datetime.now().strftime("%Y-%m-%d")
    recent_companies = set()
    cutoff_date = datetime.now() - timedelta(days=7)
    if os.path.exists(APPLIED_CSV):
        with open(APPLIED_CSV, 'r', encoding='utf-8') as f:
            for r in csv.reader(f):
                if len(r) >= 6 and r[5].strip() == 'applied':
                    total += 1
                    u = r[3].strip()
                    applied.add(u)
                    m = re.search(r'-(\d{10,14})$', u)
                    if m: applied.add(m.group(1))
                    if r[0].strip().startswith(today_str) and 'naukri.com' in u:
                        nk_today_count += 1
                    try:
                        app_date = datetime.strptime(r[0].strip(), "%Y-%m-%d")
                        if app_date >= cutoff_date:
                            c_name = re.sub(r'[^a-z0-9]', '', r[1].strip().lower())
                            if c_name and c_name not in GENERIC_COMPANIES:
                                recent_companies.add(c_name)
                    except Exception:
                        pass
    return applied, nk_today_count, total, recent_companies

def run_js(js_code):
    return chrome_tab_manager.run_tab_js(TAB_IDX, js_code)

CHATBOT_SOLVER_JS = r"""
(() => {
    const C = __CANDIDATE_JSON__;
    try {
        const drawer = document.querySelector('.chatbot_Drawer, .chatbot_right, [class*="chatbot_Drawer"], [class*="chatbotDrawer"]');
        if (!drawer || drawer.offsetWidth < 200 || drawer.offsetHeight < 200) {
            return JSON.stringify({ hasDrawer: false });
        }

        const fullText = drawer.innerText.toLowerCase();
        const msgItems = Array.from(drawer.querySelectorAll('ul li, .msg, .message, div[class*="message"]'));
        const activeText = (msgItems.length > 0 ? msgItems[msgItems.length - 1].innerText.toLowerCase() : fullText);

        const triggerSend = () => {
            setTimeout(() => {
                const sendBtn = drawer.querySelector('.send:not(.disabled) .sendMsg') || 
                                drawer.querySelector('.send:not(.disabled)') || 
                                drawer.querySelector('.sendMsg') ||
                                Array.from(drawer.querySelectorAll('button, div, span, a')).find(b => {
                                    const t = (b.innerText || '').trim().toLowerCase();
                                    return (t === 'save' || t === 'submit' || t.includes('save') || t.includes('submit')) && !b.disabled && !b.className.includes('disabled');
                                });
                if (sendBtn) sendBtn.click();
                const sendParent = drawer.querySelector('.send');
                if (sendParent) sendParent.click();
            }, 300);
        };

        const clickOption = (el) => {
            if (!el) return;
            const inp = (el.tagName === 'INPUT' ? el : el.querySelector('input')) || 
                        (el.getAttribute('for') ? document.getElementById(el.getAttribute('for')) : null);
            if (inp) {
                inp.checked = true;
                inp.dispatchEvent(new Event('input', { bubbles: true }));
                inp.dispatchEvent(new Event('change', { bubbles: true }));
            }
            el.click();
            const sendDisabled = drawer.querySelector('.send.disabled');
            if (sendDisabled) {
                sendDisabled.classList.remove('disabled');
            }
            const directSend = drawer.querySelector('.sendMsg') || 
                               drawer.querySelector('.send:not(.disabled)') || 
                               drawer.querySelector('.send') ||
                               Array.from(drawer.querySelectorAll('button, div, span, a')).find(b => {
                                   const t = (b.innerText || '').trim().toLowerCase();
                                   return t === 'save' || t === 'submit';
                               });
            if (directSend) directSend.click();
            triggerSend();
        };

        // 1. Radio buttons or Checkboxes in active question
        const allOptionContainers = Array.from(drawer.querySelectorAll('.ssrc__radio-btn-container, .singleselect-radiobutton, .multiselect-checkbox, .ssrc__checkbox-btn-container, fieldset, [class*="radio"], [class*="checkbox"], .multicheckboxes-container, .multiselectcheckboxes'));
        const activeContainer = (allOptionContainers.length > 0 ? allOptionContainers[allOptionContainers.length - 1] : (msgItems.length > 0 ? msgItems[msgItems.length - 1] : drawer));
        const options = Array.from(activeContainer.querySelectorAll('label, .ssrc__label, .mcc__label, input[type="radio"], input[type="checkbox"], input.mcc__checkbox'));
        if (options.length > 0) {
            let targetOpt = options.find(r => {
                const t = (r.innerText || r.value || r.id || '').trim().toLowerCase();
                return t.includes("above 75") || t.includes("above 80") || t.includes("yes") || t.includes("immediate") || t.includes("2026") || t.includes("full time") || t.includes("speak and write");
            });
            if (!targetOpt) targetOpt = options[0];
            clickOption(targetOpt);
            return JSON.stringify({ hasDrawer: true, action: "CLICKED_OPTION_" + (targetOpt.innerText || targetOpt.value || targetOpt.id || '').trim() });
        }

        // 1b. Generic chips/pills/buttons in message container
        const anyChips = Array.from(activeContainer.querySelectorAll('.chatbot_Chip, .botChip, .chipItem, .quick-reply, .chatbot_List li, .chip, .pill, [class*="chip"], [class*="pill"], [class*="Option"], .mcc__label')).filter(el => {
            const t = (el.innerText || '').trim();
            return t.length > 0 && t.length < 50 && !['save', 'submit', 'send', 'close'].includes(t.toLowerCase());
        });
        if (anyChips.length > 0) {
            let targetChip = anyChips.find(r => {
                const t = (r.innerText || '').trim().toLowerCase();
                return t === "1" || t === "0" || t.includes("yes") || t.includes("immediate") || t.includes("2026") || t.includes("bengaluru") || t.includes("above 75");
            }) || anyChips[0];
            clickOption(targetChip);
            return JSON.stringify({ hasDrawer: true, action: "CLICKED_CHIP_" + targetChip.innerText.trim() });
        }

        // 2. Currently working -> No
        if (activeText.includes("currently working")) {
            const noOpt = Array.from(drawer.querySelectorAll('span, button, label, div')).find(s => s.innerText.trim().toLowerCase() === "no");
            if (noOpt) {
                noOpt.click();
                triggerSend();
                return JSON.stringify({ hasDrawer: true, action: "CLICKED_NO_CURRENTLY_WORKING" });
            }
        }

        // 3. Location / Relocate chips or labels
        if (activeText.includes("residing in") || activeText.includes("relocate") || activeText.includes("location") || activeText.includes("preferred city")) {
            const blrOpt = Array.from(drawer.querySelectorAll('.mcc__label, .chatbot_Chip, label, span, div, button')).find(s => {
                const t = (s.innerText || '').trim().toLowerCase();
                return t === "bengaluru" || t === "bangalore" || t === "yes" || t === "hyderabad" || t === "pune";
            });
            if (blrOpt) {
                blrOpt.click();
                triggerSend();
                return JSON.stringify({ hasDrawer: true, action: "CLICKED_LOCATION" });
            }
        }

        // 4. Text input
        const area = drawer.querySelector('.textArea[contenteditable="true"], textarea, input[type="text"]');
        if (area && area.offsetWidth > 0 && area.offsetHeight > 0) {
            let val = C.experience_years || "1";
            if (activeText.includes("expected ctc") || activeText.includes("expected salary") || activeText.includes("expected compensation")) {
                val = activeText.includes("lacs") || activeText.includes("lpa") ? C.expected_ctc_lpa : C.expected_ctc_inr;
            } else if (activeText.includes("current ctc") || activeText.includes("current salary")) {
                val = C.current_ctc_inr;
            } else if (activeText.includes("notice")) {
                val = C.notice_period_days;
            } else if (activeText.includes("experience") || activeText.includes("years")) {
                val = C.experience_years;
            } else if (activeText.includes("location") || activeText.includes("city")) {
                val = C.city;
            } else if (activeText.includes("github") || activeText.includes("portfolio")) {
                val = C.github_url;
            } else if (activeText.includes("linkedin")) {
                val = C.linkedin_url;
            } else {
                val = "Yes";
            }

            area.focus();
            if (area.isContentEditable) {
                area.innerText = val;
            } else {
                area.value = val;
            }
            area.dispatchEvent(new Event('input', { bubbles: true }));
            triggerSend();
            return JSON.stringify({ hasDrawer: true, action: "TYPED_AND_SENT_" + val });
        }

        // 5. Plain submit/save/apply button inside drawer
        const subBtn = drawer.querySelector('.send:not(.disabled) .sendMsg, .send:not(.disabled), button.save, button.submit');
        if (subBtn) {
            subBtn.click();
            return JSON.stringify({ hasDrawer: true, action: "CLICKED_SUBMIT" });
        }

        return JSON.stringify({ hasDrawer: true, action: "WAITING_DRAWER" });
    } catch(e) {
        return JSON.stringify({ hasDrawer: false, error: e.toString() });
    }
})()
""".replace("__CANDIDATE_JSON__", json.dumps(C))

def handle_chatbot_loop():
    last_action = None
    repeat_cnt = 0
    for attempt in range(15):
        raw = run_js(CHATBOT_SOLVER_JS)
        try:
            res = json.loads(raw)
        except:
            res = {}

        if not res.get('hasDrawer'):
            return True

        action = res.get('action')
        print(f"    [Chatbot step {attempt+1}] {action}")
        if action == last_action:
            repeat_cnt += 1
            if repeat_cnt >= 2:
                # Break out of stuck chatbot prompt instead of burning 15 steps
                return False
        else:
            last_action = action
            repeat_cnt = 0
        time.sleep(1.2)

    return False

def apply_candidate(cand):
    company = cand['company']
    title = cand['title']
    url = cand['url']

    applied_ids, nk_today_count, total, recent_companies = get_stats()
    comp_clean = re.sub(r'[^a-z0-9]', '', company.lower().strip())
    if comp_clean and comp_clean not in GENERIC_COMPANIES and comp_clean in recent_companies:
        print(f"[SKIP-7DAY-COMPANY-LIMIT] Already applied to '{company}' in past 7 days.")
        return False
    m = re.search(r'-(\d{10,14})$', url)
    jid = m.group(1) if m else ""

    failed_jobs = get_failed_jobs()
    if url in applied_ids or (jid and jid in applied_ids) or url in failed_jobs or (jid and jid in failed_jobs):
        return False

    if nk_today_count >= MAX_NK_TODAY or total >= TARGET_TOTAL:
        return False

    print(f"\n==========================================")
    print(f"Applying to [{company}] {title}")
    print(f"URL: {url}")
    print(f"Naukri Today: {nk_today_count} / {MAX_NK_TODAY} | Total Applied: {total} / {TARGET_TOTAL}")
    print(f"==========================================")

    # Navigate
    chrome_tab_manager.set_tab_url(TAB_IDX, url)
    time.sleep(3.5)

    # Check captcha (strict for real challenges, ignore invisible aframe telemetry)
    has_captcha = run_js('''
    (() => {
        const text = (document.body.innerText || "").toLowerCase();
        const hasInteractiveFrame = Array.from(document.querySelectorAll("iframe")).some(f => {
            const s = (f.src || "").toLowerCase();
            return s.includes("recaptcha/api2/bframe") || s.includes("hcaptcha.com/box") || s.includes("challenges.cloudflare.com");
        });
        const hasBlockText = text.includes("i am not a robot") || 
                             text.includes("verify you are human") || 
                             text.includes("complete the security check") ||
                             text.includes("ray id");
        return (hasInteractiveFrame || hasBlockText) ? "CAPTCHA" : "OK";
    })()
    ''')
    if has_captcha == "CAPTCHA":
        print("[CAPTCHA] Robot / Captcha check detected on Naukri. Skipping immediately in 0 seconds per user instruction.")
        return False

    # Verify full JD text before clicking Apply (unpaid / >2 YOE check)
    jd_text = run_js("(() => (document.querySelector('.styles_job-desc-container__txpYf, .jd-container, section[class*=\"job-desc\"]')?.innerText || document.body.innerText || '').slice(0, 4000))()")
    if jd_text:
        jd_ok, jd_reason = is_valid_fresher_job(title, cand.get('exp', ''), url, body_text=jd_text, company_name=company, salary_str=cand.get('sal', ''))
        if not jd_ok:
            print(f"[SKIP-JD-FILTER] [{company}] {title}: {jd_reason}")
            record_failed_job(url, jid)
            return False

    # Check apply button
    check_btn_js = """
    (() => {
        const text = document.body.innerText.toLowerCase();
        if (text.includes("you have already applied") || text.includes("already applied to this job")) {
            return JSON.stringify({ status: "ALREADY_APPLIED" });
        }

        let applyBtn = document.querySelector('button#apply-button, button.apply-button');
        if (!applyBtn) {
            if (document.querySelector('button#company-site-button, button.company-site-button')) {
                return JSON.stringify({ status: "COMPANY_SITE_EXTERNAL" });
            }
            return JSON.stringify({ status: "NO_APPLY_BUTTON" });
        }

        const btnText = (applyBtn.innerText || '').trim();

        applyBtn.scrollIntoView({ behavior: 'instant', block: 'center' });
        ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click'].forEach(evt => {
            applyBtn.dispatchEvent(new MouseEvent(evt, { bubbles: true, cancelable: true, view: window }));
        });
        applyBtn.click();
        return JSON.stringify({ status: "CLICKED_APPLY", text: btnText });
    })()
    """
    raw_btn = run_js(check_btn_js)
    try: btn_info = json.loads(raw_btn)
    except: btn_info = {}

    st = btn_info.get('status')
    if st == "ALREADY_APPLIED":
        print("Already applied previously.")
        return False
    elif st != "CLICKED_APPLY":
        print(f"Apply button status: {st}. Skipping.")
        record_failed_job(url, jid)
        return False

    print("Clicked Apply. Checking for chatbot / drawer questions...")
    time.sleep(2.0)

    handle_chatbot_loop()
    time.sleep(1.5)
    solve_chrome_tab_otp(TAB_IDX, "Naukri")
    time.sleep(1.0)

    # Verification
    verify_js = """
    (() => {
        const text = document.body.innerText.toLowerCase();
        const url = window.location.href.toLowerCase();
        const success = text.includes("successfully applied") || 
                        text.includes("applied successfully") || 
                        text.includes("application sent") || 
                        text.includes("already applied") || 
                        text.includes("you have applied") ||
                        text.includes("applied on") ||
                        text.includes("applied to") ||
                        url.includes("saveapply") ||
                        url.includes("applyconfirmation") ||
                        document.title.toLowerCase().includes("apply confirmation") ||
                        document.querySelector('.apply-message, .applied-message, .already-applied, [class*="apply-success"]') !== null;
        return JSON.stringify({ confirmed: success });
    })()
    """
    raw_ver = run_js(verify_js)
    try: vinfo = json.loads(raw_ver)
    except: vinfo = {}

    if vinfo.get('confirmed'):
        today = datetime.now().strftime("%Y-%m-%d")
        with open(APPLIED_CSV, 'a', encoding='utf-8', newline='') as f:
            writer = csv.writer(f)
            writer.writerow([today, company, title, url, 95.0, "applied", "naukri_direct_applied"])
        try:
            with open(CANONICAL_CSV, 'a', encoding='utf-8', newline='') as f:
                writer = csv.writer(f)
                writer.writerow([today, company, title, url, 95.0, "applied", "naukri_direct_applied"])
        except Exception:
            pass
        applied_ids, nk_today_count, total, _ = get_stats()
        print(f"\n>>> SUCCESS! Logged [{company} - {title}] in applied.csv! Total: {total} / {TARGET_TOTAL} <<<\n")
        return True
    else:
        print("Application confirmation receipt not detected.")
        record_failed_job(url, jid)
        return False

def scan_query(query_url, applied_ids, seen_urls):
    chrome_tab_manager.set_tab_url(TAB_IDX, query_url)
    time.sleep(3.5)

    bot_check = run_js("(() => (document.body.innerText || '').toLowerCase().includes('let us know you') || (document.body.innerText || '').toLowerCase().includes('verify you are human'))()")
    if bot_check == "true":
        print("⚠️ [Naukri] Cloudflare / Bot Verification detected on page. Skipping Naukri stage.")
        return "BOT_CHALLENGE"

    scrape_cards_js = """
    (() => {
        const cards = Array.from(document.querySelectorAll('.srp-jobtuple-wrapper, .cust-job-tuple, .jobTuple'));
        return JSON.stringify(cards.map(c => {
            const titleEl = c.querySelector('a.title');
            const compEl = c.querySelector('a.comp-name, .subTitle');
            const expEl = c.querySelector('.exp-wrap, .experience');
            const salEl = c.querySelector('.sal-wrap, .salary');
            const locEl = c.querySelector('.loc-wrap, .location');
            const dateEl = c.querySelector('[class*="job-post-day"], [class*="date"]');
            return {
                title: titleEl ? titleEl.innerText.trim() : "",
                url: titleEl ? titleEl.href : "",
                company: compEl ? compEl.innerText.trim() : "",
                exp: expEl ? expEl.innerText.trim() : "",
                sal: salEl ? salEl.innerText.trim() : "",
                loc: locEl ? locEl.innerText.trim() : "",
                date: dateEl ? dateEl.innerText.trim() : ""
            };
        }));
    })()
    """
    raw = run_js(scrape_cards_js)
    try:
        items = json.loads(raw)
        if isinstance(items, str):
            items = json.loads(items)
        if not isinstance(items, list):
            items = []
    except:
        items = []

    valid = []
    for it in items:
        if not isinstance(it, dict):
            continue
        u = it.get('url', '')
        if not u or u in seen_urls: continue
        seen_urls.add(u)

        m = re.search(r'-(\d{10,14})$', u)
        jid = m.group(1) if m else ""
        if not jid or jid in applied_ids or u in applied_ids:
            continue

        comp_lower = it['company'].lower()
        title_lower = it['title'].lower()
        exp_str = it['exp']

        # Strict fresher validation (Bottom limit = 0, Upper limit <= 2, Posted <= 48 hours, Not unpaid)
        is_fresher, reason = is_valid_fresher_job(it['title'], exp_str, u, it.get('date', ''), company_name=it['company'], salary_str=it.get('sal', ''))
        if not is_fresher:
            continue

        if any(mnc in comp_lower for mnc in MNC_BLACKLIST): continue
        if any(sb in title_lower for sb in SENIOR_BLACKLIST): continue
        if any(db in title_lower for db in DOMAIN_BLACKLIST): continue
        if any(db in comp_lower for db in DOMAIN_BLACKLIST): continue
        if not any(ta in title_lower for ta in TECH_ALLOWLIST): continue

        valid.append(it)
    return valid

QUERY_COOLDOWN_FILE = '/tmp/naukri_query_cooldown.json'

def load_query_cooldown():
    if os.path.exists(QUERY_COOLDOWN_FILE):
        try:
            with open(QUERY_COOLDOWN_FILE, 'r') as f:
                return json.load(f)
        except Exception:
            pass
    return {}

def save_query_cooldown(cd):
    try:
        with open(QUERY_COOLDOWN_FILE, 'w') as f:
            json.dump(cd, f)
    except Exception:
        pass

def main():
    start_ts = time.time()
    applied_ids, nk_today_count, total, _ = get_stats()
    print("=== Naukri Strict Fast Runner Started ===")
    print(f"Current Cumulative Applied: {total} / {TARGET_TOTAL}")
    print(f"Naukri Count Today: {nk_today_count} / {MAX_NK_TODAY}")

    seen_urls = set()
    cooldowns = load_query_cooldown()
    now_ts = time.time()
    active_queries = [q for q in QUERIES if now_ts - cooldowns.get(q, 0) > 900]
    if not active_queries:
        active_queries = list(QUERIES)
    active_queries.sort(key=lambda q: cooldowns.get(q, 0))
    print(f"Active uncooled Naukri queries: {len(active_queries)} / {len(QUERIES)}")

    for q in active_queries:
        if time.time() - start_ts > 68:
            print("Reached 68s soft rotation budget for Naukri; exiting cleanly.")
            break
        applied_ids, nk_today_count, total, _ = get_stats()
        if nk_today_count >= MAX_NK_TODAY or total >= TARGET_TOTAL:
            print(f"Target reached! nk_today: {nk_today_count}, total: {total}")
            break

        print(f"\nScanning query: {q}")
        candidates = scan_query(q, applied_ids, seen_urls)
        if candidates == "BOT_CHALLENGE":
            print("⚠️ [Naukri] Bot challenge encountered; advancing orchestrator to next platform.")
            break
        print(f"Found {len(candidates)} strictly qualified candidates.")

        added_here = 0
        for c in candidates:
            if time.time() - start_ts > 68:
                print("Reached 68s soft rotation budget for Naukri; exiting cleanly.")
                break
            applied_ids, nk_today_count, total, _ = get_stats()
            if nk_today_count >= MAX_NK_TODAY or total >= TARGET_TOTAL:
                print(f"Target reached! nk_today: {nk_today_count}, total: {total}")
                return

            applied_ok = apply_candidate(c)
            if applied_ok:
                added_here += 1
                time.sleep(1.2)
        if added_here == 0:
            cooldowns[q] = time.time()
            save_query_cooldown(cooldowns)

    applied_ids, nk_today_count, total, _ = get_stats()
    print(f"\n==========================================")
    print(f"Naukri Fast Runner Completed.")
    print(f"Naukri Today Submissions: {nk_today_count}")
    print(f"Grand Total Applied: {total} / {TARGET_TOTAL}")
    print(f"==========================================\n")

if __name__ == '__main__':
    main()
