#!/usr/bin/env python3
import csv
import json
import os
import random
import re
import time
from datetime import datetime, timedelta
from experience_filter import is_valid_fresher_job
from otp_helper import solve_chrome_tab_otp
import chrome_tab_manager
import config

APPLIED_CSV = config.APPLIED_CSV
CANONICAL_CSV = config.CANONICAL_CSV
TARGET_TOTAL = config.TARGET_TOTAL
MAX_INDEED_TODAY = 80
TAB_IDX = 7
FAILED_FILE = '/tmp/failed_indeed_jobs.json'
C = config.CANDIDATE

GENERIC_COMPANIES = {'confidential', 'companynameconfidential', 'techstartup', 'companyname', 'clientof', 'hiringfor'}

QUERIES = [
    "https://in.indeed.com/jobs?q=software+engineer+fresher&l=India&fromage=2",
    "https://in.indeed.com/jobs?q=software+developer+intern&l=India&fromage=2",
    "https://in.indeed.com/jobs?q=full+stack+developer+fresher&l=India&fromage=2",
    "https://in.indeed.com/jobs?q=python+developer+fresher&l=India&fromage=2",
    "https://in.indeed.com/jobs?q=react+developer+fresher&l=India&fromage=2",
    "https://in.indeed.com/jobs?q=backend+developer+fresher&l=India&fromage=2",
    "https://in.indeed.com/jobs?q=frontend+developer+fresher&l=India&fromage=2",
    "https://in.indeed.com/jobs?q=ai+ml+engineer+fresher&l=India&fromage=2",
    "https://in.indeed.com/jobs?q=android+developer+fresher&l=India&fromage=2",
    "https://in.indeed.com/jobs?q=qa+sdet+fresher&l=India&fromage=2",
    "https://in.indeed.com/jobs?q=junior+software+developer&l=Bengaluru%2C+Karnataka&fromage=2",
    "https://in.indeed.com/jobs?q=software+developer+remote&l=India&fromage=2",
    "https://in.indeed.com/jobs?q=node+js+developer+fresher&l=India&fromage=2",
    "https://in.indeed.com/jobs?q=java+developer+fresher&l=India&fromage=2",
    "https://in.indeed.com/jobs?q=mern+stack+developer+fresher&l=India&fromage=2",
    "https://in.indeed.com/jobs?q=data+analyst+fresher&l=India&fromage=2",
    "https://in.indeed.com/jobs?q=devops+cloud+engineer+fresher&l=India&fromage=2",
    "https://in.indeed.com/jobs?q=flutter+developer+fresher&l=India&fromage=2",
]

COOLDOWN_FILE = '/tmp/indeed_query_cooldown.json'

def load_cooldowns():
    if os.path.exists(COOLDOWN_FILE):
        try:
            with open(COOLDOWN_FILE, 'r') as f: return json.load(f)
        except Exception: pass
    return {}

def save_cooldowns(cd):
    try:
        with open(COOLDOWN_FILE, 'w') as f: json.dump(cd, f)
    except Exception: pass


def run_js(js_code, timeout=20):
    return chrome_tab_manager.run_tab_js(TAB_IDX, js_code, timeout=timeout)


def get_failed_jobs():
    if os.path.exists(FAILED_FILE):
        try:
            with open(FAILED_FILE, 'r', encoding='utf-8') as f:
                return set(json.load(f))
        except Exception:
            return set()
    return set()


def record_failed_job(u, jk=""):
    failed = get_failed_jobs()
    if u:
        failed.add(u)
    if jk:
        failed.add(jk)
    try:
        with open(FAILED_FILE, 'w', encoding='utf-8') as f:
            json.dump(list(failed), f)
    except Exception:
        pass


def get_stats():
    applied = set()
    today_cnt = 0
    total = 0
    today_str = datetime.now().strftime("%Y-%m-%d")
    recent_companies = set()
    cutoff_date = datetime.now() - timedelta(days=7)

    if os.path.exists(APPLIED_CSV):
        with open(APPLIED_CSV, 'r', encoding='utf-8', errors='ignore') as f:
            for r in csv.reader(f):
                if len(r) >= 6 and r[5].strip() == 'applied':
                    total += 1
                    u = r[3].strip()
                    applied.add(u)
                    m = re.search(r'jk=([a-zA-Z0-9]+)', u)
                    if m:
                        applied.add(m.group(1))
                    comp_title = f"{r[1].strip().lower()}--{r[2].strip().lower()}"
                    applied.add(comp_title)
                    if r[0].strip().startswith(today_str) and 'indeed.com' in u:
                        today_cnt += 1
                    try:
                        app_date = datetime.strptime(r[0].strip(), "%Y-%m-%d")
                        if app_date >= cutoff_date:
                            c_name = re.sub(r'[^a-z0-9]', '', r[1].strip().lower())
                            if c_name and c_name not in GENERIC_COMPANIES:
                                recent_companies.add(c_name)
                    except Exception:
                        pass
    return applied, today_cnt, total, recent_companies


SMART_APPLY_SOLVER_JS = r"""
(() => {
    const C = __CANDIDATE_JSON__;
    try {
        const bodyText = (document.body.innerText || '').toLowerCase();
        const url = window.location.href.toLowerCase();

        const hasCaptcha = bodyText.includes("verify you are human") ||
                           bodyText.includes("i am not a robot") ||
                           bodyText.includes("i'm not a robot") ||
                           Array.from(document.querySelectorAll("iframe")).some(f => {
                               const s = (f.src || "").toLowerCase();
                               return s.includes("recaptcha/api2/bframe") || s.includes("hcaptcha.com/box") || s.includes("challenges.cloudflare.com");
                           });
        if (hasCaptcha) return JSON.stringify({ action: "captcha_skip" });

        if (url.includes('post-apply') || bodyText.includes('your application has been submitted') || bodyText.includes('application submitted')) {
            return JSON.stringify({ action: "submitted" });
        }

        const submitBtn = Array.from(document.querySelectorAll("button, a")).find(b => {
            const t = (b.innerText || '').trim().toLowerCase();
            return (t.includes("submit your application") || t === "submit application" || t === "submit") && b.offsetHeight > 0 && !b.disabled;
        });
        if (submitBtn) {
            submitBtn.scrollIntoView({ behavior: "instant", block: "center" });
            submitBtn.click();
            return JSON.stringify({ action: "clicked_submit" });
        }

        const inputs = Array.from(document.querySelectorAll("input, textarea")).filter(i => i.type !== "hidden" && i.type !== "radio" && i.type !== "checkbox" && i.type !== "file");
        inputs.forEach(inp => {
            if (inp.value && inp.value.trim() !== "") return;
            const label = (inp.getAttribute('aria-label') || inp.closest('label, div')?.innerText || '').toLowerCase();
            let val = C.experience_years || "1";
            if (label.includes("year") || label.includes("experience")) val = C.experience_years;
            else if (label.includes("notice")) val = C.notice_period_days;
            else if (label.includes("salary") || label.includes("ctc")) val = C.expected_ctc_inr;
            else if (label.includes("city") || label.includes("location")) val = C.city;
            else if (label.includes("github") || label.includes("portfolio")) val = C.github_url;
            else if (label.includes("linkedin")) val = C.linkedin_url;
            else if (inp.tagName.toLowerCase() === "textarea") {
                val = C.summary;
            } else if (inp.type === "number") {
                val = C.experience_years;
            } else {
                val = "Yes";
            }
            const nativeSetter = Object.getOwnPropertyDescriptor(
                inp instanceof HTMLTextAreaElement ? window.HTMLTextAreaElement.prototype : window.HTMLInputElement.prototype,
                "value"
            )?.set;
            if (nativeSetter) nativeSetter.call(inp, val);
            else inp.value = val;
            inp.dispatchEvent(new Event('input', { bubbles: true }));
            inp.dispatchEvent(new Event('change', { bubbles: true }));
        });

        const radios = Array.from(document.querySelectorAll("input[type='radio']"));
        const radioGroups = {};
        radios.forEach(r => {
            const name = r.name || 'unnamed';
            if (!radioGroups[name]) radioGroups[name] = [];
            radioGroups[name].push(r);
        });
        Object.values(radioGroups).forEach(group => {
            if (!group.some(r => r.checked)) {
                let target = group.find(r => {
                    const l = (r.labels && r.labels[0] ? r.labels[0].innerText : r.value || '').toLowerCase();
                    const q = (r.closest('fieldset, div')?.innerText || '').toLowerCase();
                    if (q.includes('visa') || q.includes('sponsor')) return l.includes('no');
                    return l.includes("yes") || l.includes("immediate") || l.includes("authorized");
                }) || group[0];
                target.click();
            }
        });

        const selects = Array.from(document.querySelectorAll("select"));
        selects.forEach(sel => {
            if (sel.value && sel.value !== "" && !sel.value.toLowerCase().includes("select")) return;
            let opts = Array.from(sel.options);
            let opt = opts.find(o => /yes|immediate|india|bachelor/i.test(o.text)) || (opts.length > 1 ? opts[1] : null);
            if (opt) {
                sel.value = opt.value;
                sel.dispatchEvent(new Event('change', { bubbles: true }));
            }
        });

        const cbs = Array.from(document.querySelectorAll("input[type='checkbox']:not(:checked)"));
        cbs.forEach(cb => {
            const lbl = (cb.closest('label, div')?.innerText || '').toLowerCase();
            if (lbl.includes('agree') || lbl.includes('consent') || lbl.includes('confirm') || lbl.includes('term') || lbl.includes('yes')) {
                cb.click();
            }
        });

        const continueBtn = Array.from(document.querySelectorAll("button, a")).find(b => {
            const t = (b.innerText || '').trim().toLowerCase();
            return (t === "continue" || t.includes("continue") || t === "review your application" || t.includes("review your application")) && b.offsetHeight > 0 && !b.disabled;
        });
        if (continueBtn) {
            continueBtn.scrollIntoView({ behavior: "instant", block: "center" });
            continueBtn.click();
            return JSON.stringify({ action: "clicked_continue" });
        }

        return JSON.stringify({ action: "no_action" });
    } catch(e) {
        return JSON.stringify({ action: "error", error: e.message });
    }
})();
""".replace("__CANDIDATE_JSON__", json.dumps(C))


def apply_candidate(cand):
    url = cand['url']
    company = cand['company']
    title = cand['title']
    jk = cand['jk']
    sal = cand.get('sal', '')

    print(f"\n==========================================")
    print(f"[INDEED] Applying to: [{company}] {title} (JK: {jk})")
    print(f"Pay: {sal or 'Check JD'} | URL: {url}")
    print(f"==========================================")

    chrome_tab_manager.set_tab_url(TAB_IDX, url)
    time.sleep(3.5)

    check_raw = run_js(r'''(() => {
        const text = (document.body.innerText || '');
        const low = text.toLowerCase();
        const hasCaptcha = low.includes("verify you are human") || low.includes("i am not a robot") ||
            Array.from(document.querySelectorAll("iframe")).some(f => {
                const s = (f.src || "").toLowerCase();
                return s.includes("recaptcha/api2/bframe") || s.includes("hcaptcha.com/box") || s.includes("challenges.cloudflare.com");
            });
        const isApplied = low.includes("applied on indeed") || low.includes("you applied");
        const applyBtn = Array.from(document.querySelectorAll("button, a, [role='button']")).find(b => {
            const t = (b.innerText || '').trim().toLowerCase();
            return (t === "apply now" || t.startsWith("apply now") || t.includes("apply with indeed") || b.id === "indeedApplyButton") && b.offsetHeight > 0;
        });
        const companySiteBtn = Array.from(document.querySelectorAll("button, a")).find(b => {
            const t = (b.innerText || '').trim().toLowerCase();
            return (t.includes("apply on company site") || t.includes("apply on employer site")) && b.offsetHeight > 0;
        });
        const jdEl = document.querySelector('#jobDescriptionText, .jobsearch-JobComponent-description');
        const jd = jdEl ? jdEl.innerText.slice(0, 4000) : text.slice(0, 4000);
        return JSON.stringify({
            hasCaptcha: hasCaptcha,
            isApplied: isApplied,
            hasApplyNow: !!applyBtn,
            hasExternal: !!companySiteBtn,
            jd: jd
        });
    })()''')

    try:
        chk = json.loads(check_raw)
        if isinstance(chk, str):
            chk = json.loads(chk)
    except Exception:
        chk = {}

    if chk.get('hasCaptcha'):
        print("[CAPTCHA] Security check detected on Indeed. Skipping immediately.")
        return False
    if chk.get('isApplied'):
        print("  -> Already applied previously on Indeed.")
        record_failed_job(url, jk)
        return False
    if chk.get('hasExternal') and not chk.get('hasApplyNow'):
        print("  -> External company site redirect. Skipping.")
        record_failed_job(url, jk)
        return False
    if not chk.get('hasApplyNow'):
        print("  -> No direct Apply Now button found.")
        record_failed_job(url, jk)
        return False

    jd_text = chk.get('jd', '')
    if jd_text:
        ok, reason = is_valid_fresher_job(title, "", url, body_text=jd_text, company_name=company, salary_str=sal)
        if not ok:
            print(f"  [SKIP-JD] {reason}")
            record_failed_job(url, jk)
            return False

    run_js(r'''(() => {
        const applyBtn = Array.from(document.querySelectorAll("button, a, [role='button']")).find(b => {
            const t = (b.innerText || '').trim().toLowerCase();
            return (t === "apply now" || t.startsWith("apply now") || t.includes("apply with indeed") || b.id === "indeedApplyButton") && b.offsetHeight > 0;
        });
        if (applyBtn) {
            applyBtn.scrollIntoView({ behavior: 'instant', block: 'center' });
            applyBtn.click();
        }
    })()''')
    time.sleep(2.5)

    for step in range(1, 9):
        raw_sol = run_js(SMART_APPLY_SOLVER_JS)
        try:
            sol = json.loads(raw_sol)
            if isinstance(sol, str):
                sol = json.loads(sol)
        except Exception:
            sol = {}
        act = sol.get("action")
        print(f"  [SmartApply Step {step}] {act}")
        if act == "captcha_skip":
            print("  [CAPTCHA] Detected inside SmartApply. Skipping immediately.")
            return False
        elif act == "submitted":
            break
        elif act == "clicked_submit":
            time.sleep(3.5)
            break
        elif act == "clicked_continue":
            time.sleep(2.0)
        else:
            time.sleep(1.5)

    solve_chrome_tab_otp(TAB_IDX, "Indeed")

    verify_raw = run_js(r'''(() => {
        const url = window.location.href.toLowerCase();
        const text = (document.body.innerText || '').toLowerCase();
        const title = (document.title || '').toLowerCase();
        return JSON.stringify({
            confirmed: url.includes('post-apply') || text.includes('your application has been submitted') || text.includes('application submitted') || title.includes('submitted')
        });
    })()''')
    try:
        vinfo = json.loads(verify_raw)
        if isinstance(vinfo, str):
            vinfo = json.loads(vinfo)
    except Exception:
        vinfo = {}

    if vinfo.get('confirmed'):
        today_str = datetime.now().strftime("%Y-%m-%d")
        row = [today_str, company, title, url, 98.0, "applied", "indeed_easy_applied"]
        with open(APPLIED_CSV, 'a', encoding='utf-8', newline='') as f:
            csv.writer(f).writerow(row)
        try:
            with open(CANONICAL_CSV, 'a', encoding='utf-8', newline='') as f:
                csv.writer(f).writerow(row)
        except Exception:
            pass
        _, today_cnt, total, _ = get_stats()
        print(f"  >>> SUCCESS: [{company} - {title}] LOGGED! Total: {total} / {TARGET_TOTAL} | Indeed Today: {today_cnt} / {MAX_INDEED_TODAY} <<<")
        return True

    print("  -> Confirmation receipt not detected.")
    record_failed_job(url, jk)
    return False


def main():
    start_ts = time.time()
    applied, today_cnt, total, _ = get_stats()
    print("==================================================")
    print("INDEED STRICT <=48H EASY APPLY RUNNER (Tab 7)")
    print(f"Current Cumulative Applied: {total} / {TARGET_TOTAL}")
    print(f"Indeed Today: {today_cnt} / {MAX_INDEED_TODAY}")
    print("==================================================")

    failed = get_failed_jobs()
    seen = set()
    cooldowns = load_cooldowns()
    now_ts = time.time()
    active_queries = [q for q in QUERIES if now_ts - cooldowns.get(q, 0) > 900]
    if not active_queries:
        active_queries = list(QUERIES)
    active_queries.sort(key=lambda q: cooldowns.get(q, 0))

    for q in active_queries:
        if time.time() - start_ts > 85:
            print("Reached 85s soft rotation budget for Indeed; exiting cleanly.")
            break
        applied, today_cnt, total, recent_companies = get_stats()
        if today_cnt >= MAX_INDEED_TODAY or total >= TARGET_TOTAL:
            break

        print(f"\nScanning Indeed query: {q}")
        chrome_tab_manager.set_tab_url(TAB_IDX, q)
        time.sleep(4.0)

        cards_raw = run_js(r'''(() => {
            const text = (document.body.innerText || '').toLowerCase();
            if (text.includes('verify you are human') || text.includes('additional verification required')) {
                return JSON.stringify({ captcha: true, cards: [] });
            }
            const nodes = Array.from(document.querySelectorAll('.job_seen_beacon'));
            const seenJk = new Set();
            const cards = [];
            const fakeJks = new Set(['abcdef0123456789', '123456789abcdef0', 'fedcba9876543210', 'f1e2d3c4b5a67890', '789abcdef0123456', '0123456789abcdef']);
            nodes.forEach(n => {
                const a = n.querySelector('a[id^="job_"], h2 a, a[data-jk]');
                let jk = '';
                if (a) {
                    const idJk = (a.id || '').startsWith('job_') ? a.id.slice(4) : '';
                    const hrefJk = (a.href || '').match(/jk=([a-zA-Z0-9]+)/)?.[1] || '';
                    const attrJk = a.getAttribute('data-jk') || '';
                    jk = [idJk, hrefJk, attrJk].find(k => k && !fakeJks.has(k.toLowerCase())) || '';
                }
                if (!jk || seenJk.has(jk)) return;
                seenJk.add(jk);
                const title = (n.querySelector('[id^="jobTitle"], h2.jobTitle, h2 a, a[data-jk]')?.innerText || '').trim();
                const comp = (n.querySelector('[data-testid="company-name"], .companyName')?.innerText || '').trim();
                const sal = (n.querySelector('[data-testid="attribute_snippet_testid"], .salary-snippet-container, .metadata')?.innerText || '').trim();
                const raw = (n.innerText || '').toLowerCase();
                const easyApply = raw.includes('easily apply');
                cards.push({ jk, title, comp, sal, easyApply, url: `https://in.indeed.com/viewjob?jk=${jk}` });
            });
            return JSON.stringify({ captcha: false, cards });
        })()''')

        try:
            data = json.loads(cards_raw)
            if isinstance(data, str):
                data = json.loads(data)
        except Exception:
            data = {}

        if data.get('captcha'):
            print("[CAPTCHA] Security check detected on Indeed search page. Stopping Indeed stage.")
            break

        cards = data.get('cards', [])
        print(f"Found {len(cards)} cards.")
        added_here = 0

        for c in cards:
            if time.time() - start_ts > 85:
                print("Reached 85s soft rotation budget for Indeed; exiting cleanly.")
                return
            applied, today_cnt, total, recent_companies = get_stats()
            if today_cnt >= MAX_INDEED_TODAY or total >= TARGET_TOTAL:
                return

            jk = c.get('jk', '')
            u = c.get('url', '')
            title = c.get('title', '')
            comp = c.get('comp', '')
            sal = c.get('sal', '')

            if not jk or not u or not title or not comp or not c.get('easyApply'):
                continue
            if u in applied or jk in applied or u in failed or jk in failed or jk in seen:
                continue
            seen.add(jk)

            comp_clean = re.sub(r'[^a-z0-9]', '', comp.lower().strip())
            if comp_clean and comp_clean not in GENERIC_COMPANIES and comp_clean in recent_companies:
                continue

            comp_title = f"{comp.lower()}--{title.lower()}"
            if comp_title in applied:
                continue

            ok, reason = is_valid_fresher_job(title, "", u, date_str="Today", company_name=comp, salary_str=sal)
            if not ok:
                continue

            if apply_candidate({'url': u, 'company': comp, 'title': title, 'jk': jk, 'sal': sal}):
                added_here += 1
            time.sleep(1.5)

        if added_here == 0:
            cooldowns[q] = time.time()
            save_cooldowns(cooldowns)


if __name__ == '__main__':
    main()
