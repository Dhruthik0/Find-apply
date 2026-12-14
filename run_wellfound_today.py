#!/usr/bin/env python3
import subprocess
import time
import json
import os
import csv
import re
import shutil
from datetime import datetime, timedelta
from experience_filter import is_valid_fresher_job, is_posted_within_48_hours
import chrome_tab_manager
import config

APPLIED_CSV = config.APPLIED_CSV
CANONICAL_CSV = config.CANONICAL_CSV
TARGET_TOTAL = config.TARGET_TOTAL
MAX_WELLFOUND_TODAY = 200
TAB_IDX = 3
QUERY_COOLDOWN_FILE = '/tmp/wellfound_query_cooldown.json'

QUERIES = [
    "https://wellfound.com/jobs",
]

SENIOR_BLACKLIST = [
    'senior', 'sr.', 'sr ', 'lead', 'principal', 'staff', 'director', 
    'manager', 'head of', 'architect', 'expert', '3+ year', '4+ year', 
    '5+ year', '6+ year', '7+ year', '8+ year', 'sde 2', 'sde 3', 'sde2', 'sde3', 'sde ii', 'sde iii'
]

DOMAIN_BLACKLIST = [
    'marketing', 'sales', 'growth', 'seo', 'content', 'telecall', 
    'customer success', 'customer support', 'recruiter', 'hr', 'talent acquisition',
    'mechanical', 'civil', 'designer', 'product manager', 'technical support',
    'non voice', 'voice process', 'bpo', 'telecaller', 'finance', 'operations',
    'business development', 'account manager', 'legal', 'counsel', 'compliance'
]

TECH_ALLOWLIST = [
    'software', 'developer', 'engineer', 'sde', 'full stack', 'fullstack', 
    'frontend', 'front end', 'backend', 'back end', 'web', 'android', 
    'react', 'python', 'java', 'node', 'django', 'ai', 'ml', 'data', 'qa', 'sdet',
    'platform', 'cloud', 'system', 'security'
]

def run_js(js_code):
    return chrome_tab_manager.run_tab_js(TAB_IDX, js_code)

def navigate(url):
    chrome_tab_manager.set_tab_url(TAB_IDX, url)
    time.sleep(2.5)
    for _ in range(5):
        try:
            ready = run_js("document.readyState")
            if ready == "complete":
                break
        except Exception:
            pass
        time.sleep(0.7)
    time.sleep(0.5)

def sort_by_most_recent():
    """Clear 0%-1% equity lock if present and ensure Sort by -> Most recent."""
    cleared = run_js('''(() => {
        const eq = document.querySelector('[data-test="ActiveFilterSummary-FilterButton--equity"]');
        if (eq) { eq.click(); return 'CLEARED_EQ'; }
        return 'NO_EQ';
    })()''')
    if cleared == 'CLEARED_EQ':
        time.sleep(2.0)

    clicked_dd = run_js('''(() => {
        const b = document.querySelector('[class*=sortOrder] button') ||
                  Array.from(document.querySelectorAll('button')).find(e => e.offsetWidth > 0 && ['Recommended', 'Last Active'].includes((e.innerText||'').trim()));
        if (b && !(b.innerText||'').includes('Most recent')) { b.click(); return 'OPENED'; }
        return 'ALREADY_OR_MISSING';
    })()''')
    if clicked_dd == 'OPENED':
        time.sleep(0.6)
        picked = run_js('''(() => {
            const opt = Array.from(document.querySelectorAll('button, strong')).find(e => (e.innerText||'').includes('Most recent'));
            const btn = opt ? (opt.closest('button') || opt) : null;
            if (btn) { btn.click(); return 'SORTED'; }
            return 'NO_OPT';
        })()''')
        if picked == 'SORTED':
            time.sleep(2.0)

def append_csv(row):
    url_norm = row[3].strip().rstrip('/')
    if os.path.exists(APPLIED_CSV):
        with open(APPLIED_CSV, 'r', encoding='utf-8', errors='ignore') as f:
            for r in csv.reader(f):
                if len(r) >= 6 and r[5].strip() == 'applied' and r[3].strip().rstrip('/') == url_norm:
                    return False
    with open(APPLIED_CSV, 'a', encoding='utf-8', newline='') as f:
        csv.writer(f).writerow(row)
    try:
        shutil.copy2(APPLIED_CSV, CANONICAL_CSV)
    except Exception:
        pass
    return True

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

FAILED_WF_FILE = '/tmp/failed_wellfound_jobs.json'

def load_seen_wf():
    if os.path.exists(FAILED_WF_FILE):
        try:
            with open(FAILED_WF_FILE, 'r') as f:
                return set(json.load(f))
        except Exception:
            pass
    return set()

def record_seen_wf(val):
    if val:
        SEEN_URLS.add(val)
        try:
            with open(FAILED_WF_FILE, 'w') as f:
                json.dump(list(SEEN_URLS), f)
        except Exception:
            pass

SEEN_URLS = load_seen_wf()

GENERIC_COMPANIES = {'confidential', 'companynameconfidential', 'techstartup', 'companyname', 'clientof', 'hiringfor'}

def get_stats():
    applied = set()
    total = 0
    today_wf = 0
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
                    m = re.search(r'/jobs/(\d+)', u)
                    if m:
                        applied.add(m.group(1))
                    comp_title = f"{r[1].strip().lower()}--{r[2].strip().lower()}"
                    applied.add(comp_title)
                    if r[0].strip().startswith(today_str) and ('wellfound' in u or 'wellfound' in r[6].lower()):
                        today_wf += 1
                    try:
                        app_date = datetime.strptime(r[0].strip(), "%Y-%m-%d")
                        if app_date >= cutoff_date:
                            c_name = re.sub(r'[^a-z0-9]', '', r[1].strip().lower())
                            if c_name and c_name not in GENERIC_COMPANIES:
                                recent_companies.add(c_name)
                    except Exception:
                        pass
    return applied.union(SEEN_URLS), today_wf, total, recent_companies

def check_and_handle_otp():
    """Checks if Wellfound is asking for an OTP/verification code."""
    check_code_js = '''
    (() => {
        const text = (document.body.innerText || "").toLowerCase();
        const hasPrompt = text.includes("verification code") || text.includes("security code") || text.includes("enter code") || text.includes("otp");
        const inp = document.querySelector('input[name*="code"], input[id*="code"], input[placeholder*="code"], input[autocomplete="one-time-code"]');
        return JSON.stringify({ hasPrompt: hasPrompt, hasInput: !!inp });
    })()
    '''
    try:
        raw = run_js(check_code_js)
        res = json.loads(raw) if raw else {}
        if isinstance(res, list) and res:
            res = res[0]
        if not isinstance(res, dict):
            res = {}
        if res.get('hasPrompt') and res.get('hasInput'):
            print("🔒 [Wellfound] OTP / Security code prompt detected! Checking Gmail...")
            time.sleep(5)
            from otp_helper import wait_for_otp
            otp = wait_for_otp(service_name='Wellfound', timeout_seconds=30)
            if not otp:
                otp = wait_for_otp(service_name=None, timeout_seconds=20)
            if otp:
                print(f"🔑 [Wellfound] Entering OTP {otp}...")
                run_js(f'''
                (() => {{
                    const inp = document.querySelector('input[name*="code"], input[id*="code"], input[placeholder*="code"], input[autocomplete="one-time-code"]');
                    if (inp) {{
                        inp.value = "{otp}";
                        inp.dispatchEvent(new Event('input', {{ bubbles: true }}));
                        inp.dispatchEvent(new Event('change', {{ bubbles: true }}));
                    }}
                    const btn = Array.from(document.querySelectorAll("button")).find(b => 
                        b.offsetWidth > 0 && /submit|verify|confirm|continue/i.test(b.innerText)
                    );
                    if (btn) btn.click();
                }})()
                ''')
                time.sleep(4.0)
    except Exception as e:
        print(f"OTP check error: {e}")

def process_jobs_on_page(query_url):
    applied, today_wf, total, _ = get_stats()
    print(f"\n==========================================")
    print(f"Navigating to Wellfound: {query_url}")
    print(f"WF Count Today: {today_wf} / {MAX_WELLFOUND_TODAY} | Total Applied: {total} / {TARGET_TOTAL}")
    print(f"==========================================")

    navigate(query_url)
    check_and_handle_otp()
    sort_by_most_recent()

    # Dynamic scroll to load top recent jobs deeply across India + Remote
    print("Loading most-recent jobs feed...")
    for _ in range(25):
        run_js(r'''(() => {
            const last = Array.from(document.querySelectorAll("a[href*='/jobs/']")).pop();
            if (last) last.scrollIntoView({behavior: 'instant', block: 'end'});
            window.scrollBy(0, 350);
            window.dispatchEvent(new Event('scroll'));
        })()''')
        time.sleep(0.95)

    # Collect job links
    raw_links = run_js(r'''
    (() => {
        const links = Array.from(document.querySelectorAll("a[href*='/jobs/']"))
            .filter(a => a.href.match(/\/jobs\/\d+/))
            .map(a => ({
                href: a.href,
                text: a.innerText.trim()
            }));
        return JSON.stringify(links);
    })()
    ''')

    try:
        job_links = json.loads(raw_links)
        if isinstance(job_links, str):
            job_links = json.loads(job_links)
        if not isinstance(job_links, list):
            job_links = []
    except:
        job_links = []

    print(f"Discovered {len(job_links)} candidate job links.")
    checked_count = 0

    for item in job_links:
        if not isinstance(item, dict):
            continue
        applied, today_wf, total, recent_companies = get_stats()
        if today_wf >= MAX_WELLFOUND_TODAY or total >= TARGET_TOTAL:
            print(f"Target reached! (WF Today: {today_wf}, Total: {total})")
            return True

        if checked_count >= 110:
            print("Checked 110 navigated candidates for this query. Rotating to next query.")
            break

        href = item['href'].split('?')[0]
        m_id = re.search(r'/jobs/(\d+)', href)
        jid = m_id.group(1) if m_id else href

        if href in applied or jid in applied:
            continue

        pure_title = item['text'].split('\n')[0].strip()
        link_title_lower = pure_title.lower()

        # Check posted date on the card itself (skip older than 48h instantly without navigating)
        m_date = re.search(r'POSTED\s+([^\n]+)', item['text'], re.I)
        card_date = m_date.group(1).strip() if m_date else ""
        if card_date:
            is_recent, r_rec = is_posted_within_48_hours(card_date)
            if not is_recent:
                continue

        is_fresher_link, r_link = is_valid_fresher_job(pure_title, "", href, card_date)
        if not is_fresher_link:
            continue
        if any(sb in link_title_lower for sb in SENIOR_BLACKLIST):
            continue
        clean_text_check = link_title_lower.replace("recruiter recently active", "")
        if any(db in clean_text_check for db in DOMAIN_BLACKLIST):
            continue

        checked_count += 1
        navigate(href)
        check_and_handle_otp()

        raw_info = run_js(r'''
        (() => {
            const title = document.title;
            let comp = "";
            let role = "";
            if (title.includes(" at ") && title.includes("| Wellfound")) {
                const parts = title.split("| Wellfound")[0].trim();
                const atParts = parts.split(" at ");
                role = atParts[0].trim();
                const afterAt = atParts[1] || "";
                comp = afterAt.split("•")[0].trim();
            } else {
                const h1 = document.querySelector("h1");
                role = h1 ? h1.innerText.trim() : "";
                const compEl = document.querySelector("a[href*='/company/']");
                comp = compEl ? compEl.innerText.trim() : "";
            }

            const bodyText = (document.body.innerText || "").toLowerCase();
            const alreadyApplied = bodyText.includes("your application to") || 
                                   bodyText.includes("application was sent") ||
                                   bodyText.includes("already applied");

            const hasCaptcha = bodyText.includes("i am not a robot") || 
                               bodyText.includes("security check") || 
                               bodyText.includes("verify you are human") ||
                               bodyText.includes("turnstile") ||
                               Array.from(document.querySelectorAll("iframe")).some(f => {
                                   const src = (f.src || "").toLowerCase();
                                   return src.includes("recaptcha/api2/bframe") || src.includes("hcaptcha.com/box") || src.includes("challenges.cloudflare.com");
                               });

            const applyBtn = Array.from(document.querySelectorAll("button")).find(b => 
                b.offsetWidth > 0 && ((b.innerText||"").trim() === "Apply" || (b.innerText||"").trim() === "Apply now")
            );

            const rawBody = (document.body.innerText || "");
            const cleanBody = rawBody.split("Similar jobs")[0].split("Meet your team")[0].slice(0, 6000);
            const lines = cleanBody.split("\n").map(l => l.trim()).filter(Boolean);
            const dateLine = lines.find(l => /posted\s+\d+|posted\s+today|posted\s+yesterday|days?\s+ago|hours?\s+ago|just\s+now/i.test(l)) || "";

            return JSON.stringify({
                company: comp,
                role: role,
                date: dateLine,
                bodySnippet: cleanBody,
                alreadyApplied: alreadyApplied,
                hasCaptcha: hasCaptcha,
                hasApplyBtn: !!applyBtn
            });
        })()
        ''')

        try:
            info = json.loads(raw_info)
        except:
            info = {}

        comp = info.get('company', '').strip()
        role = info.get('role', '').strip()

        if not comp or not role:
            continue

        comp_lower = comp.lower()
        role_lower = role.lower()

        # Strict Fresher Validation (Bottom=0, Upper<=3 YOE, Posted <= 48 hours, Not MNC, Not Unpaid)
        is_fresher, reason = is_valid_fresher_job(role, "", href, info.get('date', ''), body_text=info.get('bodySnippet', ''), company_name=comp)
        if not is_fresher:
            print(f"[REJECTED NON-FRESHER OR >48H] {comp} - {role}: {reason}")
            record_seen_wf(href)
            if jid: record_seen_wf(jid)
            continue

        comp_clean = re.sub(r'[^a-z0-9]', '', comp.lower())
        if comp_clean and comp_clean not in GENERIC_COMPANIES and comp_clean in recent_companies:
            print(f"[SKIP-7DAY-COMPANY-LIMIT] Already applied to '{comp}' in past 7 days.")
            continue

        if any(sb in role_lower for sb in SENIOR_BLACKLIST):
            record_seen_wf(href)
            if jid: record_seen_wf(jid)
            continue
        if any(db in role_lower for db in DOMAIN_BLACKLIST) or any(db in comp_lower for db in DOMAIN_BLACKLIST):
            record_seen_wf(href)
            if jid: record_seen_wf(jid)
            continue
        if not any(ta in role_lower for ta in TECH_ALLOWLIST):
            record_seen_wf(href)
            if jid: record_seen_wf(jid)
            continue

        comp_title = f"{comp_lower}--{role_lower}"
        if comp_title in applied:
            record_seen_wf(href)
            if jid: record_seen_wf(jid)
            continue

        if info.get('hasCaptcha'):
            print(f"  [CAPTCHA] Robot / Captcha check detected on {href}. Skipping immediately per user instruction.")
            continue

        if info.get('alreadyApplied'):
            record_seen_wf(href)
            if jid: record_seen_wf(jid)
            continue

        if not info.get('hasApplyBtn'):
            sec_chk = run_js(r'''
            (() => {
                if ((document.title || "").toLowerCase().includes("security check")) return "403";
                try {
                    const xhr = new XMLHttpRequest();
                    xhr.open('POST', '/graphql', false);
                    xhr.setRequestHeader('content-type', 'application/json');
                    xhr.send(JSON.stringify({query: 'query{__typename}'}));
                    if (xhr.status === 403 || (xhr.responseText || '').toLowerCase().includes('security check')) return "403";
                } catch (e) {}
                return "OK";
            })()
            ''')
            if sec_chk == "403":
                print("  [BLOCKED] Wellfound /graphql returned HTTP 403 Security Check on Tab 3. Stopping cleanly without caching failures.")
                return
            record_seen_wf(href)
            if jid: record_seen_wf(jid)
            continue

        print(f"\n==========================================")
        print(f"Applying on Wellfound: [{comp}] {role}")
        print(f"URL: {href}")
        print(f"==========================================")

        # Click Apply
        run_js(r'''
        (() => {
            const btn = Array.from(document.querySelectorAll("button")).find(b => 
                b.offsetWidth > 0 && ((b.innerText||"").trim() === "Apply" || (b.innerText||"").trim() === "Apply now")
            );
            if (btn) btn.click();
        })()
        ''')
        time.sleep(2.5)
        check_and_handle_otp()

        # Verify modal rendered; detect Wellfound /graphql 403 Security Check before caching failure
        modal_chk = run_js(r'''
        (() => {
            const m = document.querySelector('[data-test="JobApplication-Modal"]') || document.querySelector('.ReactModal__Content');
            const mTxt = (m?.innerText || "").trim();
            if (mTxt.length >= 20) return JSON.stringify({ ok: true });
            let gqlStatus = 0;
            let isSecCheck = false;
            try {
                const xhr = new XMLHttpRequest();
                xhr.open('POST', '/graphql', false);
                xhr.setRequestHeader('content-type', 'application/json');
                xhr.send(JSON.stringify({query: 'query{__typename}'}));
                gqlStatus = xhr.status;
                isSecCheck = (xhr.responseText || '').toLowerCase().includes('security check');
            } catch (e) {}
            return JSON.stringify({ ok: false, gqlStatus, isSecCheck });
        })()
        ''')
        try:
            mc = json.loads(modal_chk) if modal_chk else {}
        except Exception:
            mc = {}
        if not mc.get('ok'):
            if mc.get('isSecCheck') or mc.get('gqlStatus') == 403:
                print("\n[SECURITY CHECK] Wellfound /graphql returned 403 Security Check (empty modal). Complete verification in Chrome Tab 3. Exiting Wellfound cleanly.")
                return True
            print("  -> Application modal did not open cleanly; skipping without permanent block.")
            continue

        record_seen_wf(href)
        if jid:
            record_seen_wf(jid)

        # Fill React-controlled inputs/textareas inside JobApplication-Modal and wait before Send
        wf_fill_js = r'''
        (() => {
            const C = __CANDIDATE_JSON__;
            const m = document.querySelector('[data-test="JobApplication-Modal"]') || document.querySelector('.ReactModal__Content--after-open') || document;
            const nsTA = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, 'value')?.set;
            const nsIn = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value')?.set;
            const note = C.summary;
            m.querySelectorAll("textarea").forEach(ta => {
                if (!ta.value || !ta.value.trim()) {
                    if (nsTA) nsTA.call(ta, note); else ta.value = note;
                    ta.dispatchEvent(new Event("input", { bubbles: true }));
                    ta.dispatchEvent(new Event("change", { bubbles: true }));
                }
            });
            m.querySelectorAll("input[type='text'], input[type='number']").forEach(inp => {
                if (inp.offsetWidth > 0 && (!inp.value || !inp.value.trim())) {
                    const q = (inp.closest('div, label')?.innerText || inp.placeholder || '').toLowerCase();
                    let val = C.experience_years || '1';
                    if (q.includes('github') || q.includes('portfolio')) val = C.github_url;
                    else if (q.includes('linkedin')) val = C.linkedin_url;
                    else if (q.includes('location') || q.includes('city')) val = C.city;
                    else if (q.includes('salary') || q.includes('ctc')) val = C.expected_ctc_inr;
                    else if (inp.type === 'text') val = 'Yes';
                    if (nsIn) nsIn.call(inp, val); else inp.value = val;
                    inp.dispatchEvent(new Event("input", { bubbles: true }));
                    inp.dispatchEvent(new Event("change", { bubbles: true }));
                }
            });
            // Handle radio groups (select Yes / immediate availability if none selected)
            const radioNames = new Set();
            m.querySelectorAll("input[type='radio']").forEach(r => { if (r.name) radioNames.add(r.name); });
            radioNames.forEach(name => {
                const group = Array.from(m.querySelectorAll(`input[type='radio'][name="${CSS.escape(name)}"]`));
                if (!group.some(r => r.checked)) {
                    const yes = group.find(r => /yes|immediate|true|1|agree/i.test((r.closest('label, div')?.innerText || r.value || '')));
                    (yes || group[0])?.click();
                }
            });
            // Handle checkboxes (confirm/terms)
            m.querySelectorAll("input[type='checkbox']").forEach(cb => {
                if (!cb.checked && cb.offsetWidth > 0) cb.click();
            });
            // Handle native select dropdowns
            m.querySelectorAll("select").forEach(sel => {
                if ((!sel.value || sel.selectedIndex <= 0) && sel.options.length > 1) {
                    sel.selectedIndex = 1;
                    sel.dispatchEvent(new Event("change", { bubbles: true }));
                }
            });
        })()
        '''
        run_js(wf_fill_js.replace("__CANDIDATE_JSON__", json.dumps(config.CANDIDATE)))
        time.sleep(0.7)
        run_js(r'''
        (() => {
            const sendBtn = Array.from(document.querySelectorAll("button")).find(b => 
                b.offsetWidth > 0 && /send application|submit application|apply now/i.test((b.innerText||"").trim())
            );
            if (sendBtn && !sendBtn.disabled) sendBtn.click();
        })()
        ''')
        time.sleep(3.5)
        check_and_handle_otp()

        # Verify confirmation
        raw_verify = run_js(r'''
        (() => {
            const text = (document.body.innerText || "").toLowerCase();
            const capReached = text.includes("maximum number of active applications") || text.includes("reached the maximum number");
            const appliedBtn = Array.from(document.querySelectorAll("button")).some(b => 
                b.offsetWidth > 0 && (b.innerText||"").trim().toLowerCase() === "applied"
            );
            const success = text.includes("your application to") || 
                            text.includes("will be sent in a few minutes") ||
                            text.includes("application sent") ||
                            text.includes("application was sent") ||
                            text.includes("undo ·") ||
                            text.includes("your note has been sent") ||
                            appliedBtn;
            return JSON.stringify({ success: success, capReached: capReached });
        })()
        ''')

        try:
            vdict = json.loads(raw_verify)
        except:
            vdict = {}

        if vdict.get('capReached'):
            print("\n🚨 [WELLFOUND CAP REACHED] 'Sorry, you\'ve reached the maximum number of active applications.' Exiting Wellfound to advance to other platforms.")
            # Close dialog if open
            run_js(r'''
            (() => {
                const cancelBtn = Array.from(document.querySelectorAll("button")).find(b => 
                    (b.innerText||"").trim().toLowerCase() === "cancel" || (b.innerText||"").trim() === "✕" || (b.innerText||"").trim() === "×"
                );
                if (cancelBtn) cancelBtn.click();
            })()
            ''')
            return True

        if vdict.get('success'):
            today_str = datetime.now().strftime("%Y-%m-%d")
            row = [today_str, comp, role, href, 98.0, "applied", "wellfound_direct_applied"]
            if append_csv(row):
                applied, today_wf, total, _ = get_stats()
                print(f"  >>> SUCCESS: [{comp} - {role}] LOGGED in applied.csv! Cumulative: {total} / {TARGET_TOTAL} | WF Today: {today_wf} / {MAX_WELLFOUND_TODAY} <<<")
        else:
            print("  -> Application verification was inconclusive. Skipping log.")

        time.sleep(2.0)

    return False

def main():
    print("==================================================")
    print("WELLFOUND MULTI-QUERY 1-CLICK APPLY RUNNER (Tab 3)")
    applied, today_wf, total, _ = get_stats()
    print(f"Current Cumulative Applied: {total} / {TARGET_TOTAL}")
    print(f"Wellfound Applied Today: {today_wf} / {MAX_WELLFOUND_TODAY}")
    print("==================================================")

    cooldowns = load_query_cooldown()
    now_ts = time.time()
    active_queries = [q for q in QUERIES if now_ts - cooldowns.get(q, 0) > 2700]
    if not active_queries:
        active_queries = list(QUERIES)
    print(f"Active uncooled Wellfound queries: {len(active_queries)} / {len(QUERIES)}")

    for q in active_queries:
        applied, today_wf, total, _ = get_stats()
        if today_wf >= MAX_WELLFOUND_TODAY or total >= TARGET_TOTAL:
            print(f"Quota reached: WF Today: {today_wf}, Total: {total}")
            break
        before_wf = today_wf
        done = process_jobs_on_page(q)
        if done is True:
            break
        _, after_wf, _, _ = get_stats()
        if after_wf == before_wf:
            cooldowns[q] = time.time()
            save_query_cooldown(cooldowns)
        time.sleep(1.0)

    print("\nWellfound execution finished.")

if __name__ == '__main__':
    main()
