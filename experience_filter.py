#!/usr/bin/env python3
import re
from datetime import datetime, timedelta, timezone

STRICT_SENIOR_BLACKLIST = [
    'senior', 'sr', 'sr.', 'sr ', 'lead', 'principal', 'staff', 'director', 
    'manager', 'head of', 'architect', 'expert', 'mid level', 'mid-level',
    'intermediate', 'experienced', 'sde 2', 'sde 3', 'sde 4', 'sde 5', 'sde2', 'sde3', 'sde4', 'sde5',
    'sde ii', 'sde iii', 'sde iv', 'sde v', 'sde-2', 'sde-3', 'sde-4', 'sde-iv',
    'l2', 'l3', 'l4', 'l5', 'level 2', 'level 3', 'level 4', 'level 5',
    'cto', 'chief', 'vp', 'vice president', 'head', 'distinguished', 
    'fellow', 'owner', 'engineer ii', 'engineer iii', 'engineer iv', 'engineer 2', 
    'engineer 3', 'engineer 4', 'developer ii', 'developer iii', 'developer iv', 'phd', 'doctorate', 'postdoc'
]

DOMAIN_BLACKLIST = [
    'account executive', 'sales', 'presales', 'pre-sales', 'growth', 'seo', 'content', 'telecall', 
    'customer success', 'customer support', 'support engineer', 'support', 'help desk', 'helpdesk', 'service desk', 'customer care', 'call center',
    'recruiter', 'recruiting', 'sourcer', 'hr', 'talent acquisition', 'talent',
    'human resources', 'marketing', 'market research', 'branding', 'pr', 'public relations',
    'mechanical', 'civil', 'manufacturing', 'industrial', 'product manager', 'technical support',
    'technician', 'field executive', 'back office', 'cad', 'autocad', 'cam', 'telecom',
    'non voice', 'voice process', 'bpo', 'telecaller', 'taxation', 'accountant', 'rcm', 'revenue cycle', 'denials', 'medical billing',
    'auditor', 'audit', 'buyer', 'residential', 'finance', 'accounting', 'tally', 'data entry',
    'trainer', 'teaching', 'mentor', 'instructor', 'hardware', 'electrical', 'mep', 'petroleum', 'geoscientist', 'geophysics',
    'real estate', 'benefits analyst', 'legal', 'counsel', 'compliance', 'people technology',
    'business development', 'business developer', 'operations', 'logistics', 'procurement', 'supply chain', 'campus ambassador', 'ambassador',
    'strategist', 'creative', 'social media', 'copywriter', 'writer', 'technical writer', 'content writer', 'designer', 'communications designer', 'graphic', 'animator', 'marketer',
    'video editing', 'video editor', 'video creator', 'video production', 'videographer', 'video', 'content creator',
    'food', 'kitchen', 'cloud kitchen', 'culinary', 'restaurant', 'f&b', 'chef', 'baker', 'bakery', 'catering', 'dining',
    'hospitality', 'hotel', 'retail', 'store manager', 'merchandiser', 'inventory', 'warehouse', 'cashier', 'housekeeping', 'driver', 'security guard',
    'facilities engineer', 'facilities', 'bms', 'dwdm', 'hvac', 'chiller', 'chillers', 'plumbing', 'construction', 'piping', 'welding', 'fabrication', 'draftsman', 'instrumentation', 'site engineer', 'maintenance', 'commissioning', 'structural analysis', 'structural engineer', 'water resources',
    'chemist', 'chemistry', 'chemical', 'recycling', 'laboratory', 'lab tech', 'lab testing', 'air testing', 'water testing', 'food testing', 'environmental', 'pharma', 'biotech', 'clinical', 'ndt', 'qc', 'iqc', 'qa qc', 'qa/qc',
    'geology', 'geologist', 'microbiologist', 'pathology', 'paramedical', 'nursing', 'nurse', 'mental health', 'therapist', 'physician', 'ai training', 'data annotation', 'annotator', 'paid study', 'paid interview', 'interview on ', 'paid testing', 'crowdtesting',
    'offshore', 'rig', 'drilling', 'refinery', 'avionics', 'uav', 'drone', 'aerospace', 'aeronautical', 'propulsion', 'materials and process', 'hydrodynamics', 'vehicle validation', 'vehicle technical', 'vehicle dynamics', 'power validation', 'metrology', 'radiation', 'battery', 'cell modelling', 'cell modeling', 'product design engineer', 'pcb', 'powertrain', 'electronic warfare', 'engine test', 'gnc', 'rtl', 'soc design', 'asic', 'fpga', 'verilog', 'systemverilog',
    'sap abap', 'sap hana', 'abap', 'salesforce', 'servicenow', 'hubspot', 'scrum master', 'wordpress', 'shopify', 'wix', 'plc', 'cnc', 'scada', 'qpu design'
]

TECH_ALLOWLIST = [
    'software', 'developer', 'engineer', 'sde', 'full stack', 'fullstack', 
    'frontend', 'front end', 'backend', 'back end', 'web developer', 'web development', 'android', 'ios',
    'mobile developer', 'mobile engineer', 'mobile app', 'flutter', 'react native',
    'react', 'python', 'java', 'node', 'django', 'golang', 'c++', 'c#', 'rust', 'typescript', 'kotlin', 'next.js',
    'machine learning', 'artificial intelligence', 'data analyst', 'data engineer',
    'data scientist', 'qa engineer', 'quality assurance', 'sdet', 'programmer', 'cloud engineer', 'cloud developer', 'cloud devops', 'devops', 'sre', 'cyber',
    'ai', 'ml', 'research scientist', 'research engineer', 'platform engineer', 'qa', 'automation engineer', 'test automation',
    'deep learning', 'nlp', 'computer vision', 'llm'
]

BIG_FAMOUS_COMPANIES_BLACKLIST = [
    # FAANG / US Big Tech
    'google', 'amazon', 'microsoft', 'apple', 'meta', 'netflix', 'facebook', 'alphabet inc',
    # Wall Street / Global Banking Giants
    'goldman sachs', 'jpmorgan', 'jpmorganchase', 'jp morgan', 'morgan stanley', 'barclays',
    'standard chartered', 'hsbc', 'citi', 'citigroup', 'wells fargo', 'bank of america',
    'deutsche bank', 'bny mellon', 'ubs', 'credit suisse', 'american express', 'amex',
    'visa', 'mastercard', 'paypal', 'blackrock', 'chubb',
    # Global Hardware, Telecom & Enterprise Tech
    'cisco', 'intel', 'nvidia', 'amd', 'qualcomm', 'oracle', 'sap', 'salesforce',
    'adobe', 'ibm', 'vmware', 'broadcom', 'servicenow', 'texas instruments', 'palantir',
    'stripe', 'coinbase', 'robinhood', 'roblox', 'rubrik', 'bytedance', 'tiktok', 'uber', 'airbnb', 'lyft', 'doordash',
    'atlassian', 'snowflake', 'databricks', 'openai', 'anthropic', 'tesla', 'spacex',
    'walgreens', 'walmart', 'target', 'cvs', 'costco', 'bosch', 'siemens', 'schneider', 'honeywell',
    'united airlines', 'delta air lines', 'american airlines', 'fedex', 'ups', 'boeing', 'lockheed martin', 'general motors', 'ford motor', 'toyota', 'general electric', 'arcelormittal', 'airbus', 'caterpillar', 'thermo fisher', 'ericsson', 'voya financial',
    'samsung', 'sony', 'dell', 'hewlett packard', 'hpe', 'workday', 'spotify', 'netflix',
    'zoom', 'slack', 'dropbox', 'twilio', 'crowdstrike', 'palo alto networks', 'zscaler', 'datadog', 'splunk', 'pinterest', 'reddit', 'instacart', 'asana', 'airtable', 'miro', 'figma', 'canva', 'duolingo', 'affirm', 'klarna', 'revolut', 'chime', 'cloudflare', 'deliveroo', 'doordash', 'anduril', 'nasdaq', 'scopely', 'zoox', 'xpeng', 'horace mann', 'horacemann', 'redwood materials', 'redwoodmaterials', 'toshiba', 'xero', 'smartsheet', 'wpp', 'wppmedia', 'capco', 'mthree', 'qube research', 'quberesearch', 'lucid motors', 'lucidmotors', 'thorlabs', 'rocketlab', 'rocket lab', 'gitlab', 'purestorage', 'pure storage', 'rivian', 'rivianvw', 'scaleai', 'scale ai', 'patreon', 'notion', 'amplitude', 'nice ltd', 'nice systems', 'sonyinteractive', 'sony interactive', 'cerebras', 'lgelectronics', 'lg electronics',
    # Indian IT Giants & Mass Consultancies
    'tcs', 'tata consultancy', 'infosys', 'wipro', 'cognizant', 'accenture',
    'capgemini', 'deloitte', 'pwc', 'ey', 'ernst & young', 'kpmg', 'hcl', 'hcltech',
    'hclsoftware', 'tech mahindra', 'lti', 'ltim', 'ltm', 'ltimindtree', 'mphasis', 'hexaware',
    'genpact', 'mindtree', 'birlasoft', 'zensar', 'kpith', 'kpit', 'cyient', 'ntt',
    'globallogic', 'sopra steria', 'virtusa', 'cgi', 'dxc', 'atos', 'nagarro',
    'sonata software', 'persistent systems', 'sandvik', 'associative', 'ust global', 'coforge', 'l&t',
    # Mega Indian Unicorns / Scale-ups (slim chances via public blast)
    'flipkart', 'swiggy', 'zomato', 'zepto', 'meesho', 'paytm', 'cred', 'phonepe',
    'zoho', 'freshworks', 'razorpay', 'ola', 'groww', 'upstox', 'nykaa', 'lenskart', 'myntra', 'makemytrip', 'reliance', 'jio', 'airtel', 'godrej', 'exl',
    'eurofins', 'infinite computer', 'varun beverages', 'rws', 'epam', 'luxoft', 'altran', 'quest global', 'sutherland', 'teleperformance', 'concentrix', 'wns', 'genpact', 'quess corp', 'ciel hr', 'teamlease', 'randstad', 'adecco', 'manpower',
    # Giant Public Sector PSUs & Energy Conglomerates
    'ongc', 'oil and natural gas', 'iocl', 'hpcl', 'bpcl', 'gail', 'bhel', 'ntpc', 'sail'
]

UNPAID_TITLE_KEYWORDS = ['unpaid', 'un-paid', 'volunteer', 'voluntary', 'no stipend', 'zero stipend', '0 stipend']

UNPAID_BODY_KEYWORDS = [
    'unpaid internship', 'unpaid position', 'unpaid role', 'unpaid opportunity', 'unpaid job', 'unpaid training',
    'stipend: unpaid', 'salary: unpaid', 'this is an unpaid', 'strictly unpaid',
    'no stipend', 'without stipend', '0 stipend', 'zero stipend', 'stipend: nil', 'stipend: none', 'stipend: ₹0', 'stipend: rs 0', 'stipend: 0',
    'no salary', 'without salary', 'without pay', 'no pay', 'zero pay', '0 pay', 'expenses only', 'commission only', '0 salary',
    'training period without stipend', 'initial two months – training no stipend',
    'volunteer role', 'volunteer position', 'volunteer opportunity', 'volunteer work'
]

def is_unpaid_or_low_salary(title="", salary_str="", body_text=""):
    """
    Validates that a job is NOT unpaid or zero-stipend / zero-salary.
    Rejects any job explicitly mentioning unpaid, zero stipend, no salary, or token/zero compensation.
    """
    t_sal = f"{title} {salary_str}".lower()
    for kw in UNPAID_TITLE_KEYWORDS:
        if re.search(r'\b' + re.escape(kw) + r'\b', t_sal):
            return True, f"Unpaid title/salary keyword matched: '{kw}'"

    sal_clean = (salary_str or "").lower().strip()
    if sal_clean:
        # Reject explicit zero salary like '0 - 0', '₹ 0', 'rs 0', '0 lpa', '0/month'
        if re.match(r'^(?:₹|rs\.?|inr|\$)?\s*0+(?:\.0+)?\s*(?:/\s*(?:mo|month|yr|year)|lpa|lacs?)?$', sal_clean):
            return True, f"Zero salary/stipend string: '{salary_str}'"
        # Reject very low monthly stipends explicitly listed below Rs 2000/month
        m_mo = re.search(r'(?:₹|rs\.?|inr)\s*([\d,]+)(?:\s*-\s*([\d,]+))?\s*(?:/\s*mo|/\s*month|per month)', sal_clean)
        if m_mo:
            try:
                low_amt = int(m_mo.group(1).replace(',', ''))
                high_amt = int(m_mo.group(2).replace(',', '')) if m_mo.group(2) else low_amt
                if high_amt < 2000 or low_amt < 1500:
                    return True, f"Sub-minimum stipend detected: ₹{low_amt}/month"
            except Exception:
                pass

    b_text = (body_text or "").lower()
    for kw in UNPAID_BODY_KEYWORDS:
        if kw in b_text:
            return True, f"Unpaid body keyword matched: '{kw}'"
    # Check isolated 'unpaid' in body when referring to role/internship/compensation
    if re.search(r'\b(?:this|position|role|internship|opportunity|stipend|compensation|job)\b[^.\n]{0,40}\bunpaid\b', b_text):
        return True, "Body text indicates unpaid opportunity"

    return False, "Paid role"

def is_big_famous_company(company_name=""):
    """
    Validates that a company is NOT one of the mega corporations where chances are slim.
    Uses word-boundary matching for short acronyms so boutique startups are not falsely rejected.
    """
    if not company_name:
        return False, "No company name provided"
    comp_clean = company_name.lower().strip()
    comp_alnum = re.sub(r'[^a-z0-9\s]', ' ', comp_clean)
    for mnc in BIG_FAMOUS_COMPANIES_BLACKLIST:
        if len(mnc) <= 4 or ' ' not in mnc and len(mnc) <= 5:
            if re.search(r'\b' + re.escape(mnc) + r'\b', comp_alnum):
                return True, f"Big famous company matched: '{mnc}' (chances are slim, skipped)"
        else:
            if mnc in comp_clean:
                return True, f"Big famous company matched: '{mnc}' (chances are slim, skipped)"
    return False, "Target startup / boutique / mid-sized tech company"

def is_posted_within_48_hours(date_str):
    """
    Validates that a job was posted within 48 hours (<= 2 days).
    Handles relative phrases ('Today', '1 day ago', '2 days ago'), calendar dates ('Dec 5', '05 Dec'),
    and ISO-8601 dates/timestamps ('2026-12-06T22:39:47+00:00', '2026-12-06').
    """
    if not date_str:
        return True, "No date provided, relying on 48h query filter"

    s = date_str.lower().strip()

    # 1. Immediate / hour-level indicators (< 24h)
    if any(k in s for k in [
        'just now', 'today', 'few hours', 'hour ago', 'hours ago', 
        'min ago', 'mins ago', 'minute', 'minutes', 'yesterday', '1 day ago', '24h', '24 hours',
        'less than 24', 'within 24'
    ]):
        return True, f"Within 48h ({s})"

    # 2. ISO-8601 timestamp or YYYY-MM-DD date check
    m_iso = re.search(r'(\d{4}-\d{2}-\d{2}(?:[t ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:z|[+-]\d{2}:?\d{2})?)?)', s)
    if m_iso:
        iso_raw = m_iso.group(1).replace(' ', 'T').replace('z', '+00:00')
        try:
            if 't' in iso_raw:
                dt = datetime.fromisoformat(iso_raw)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                now_utc = datetime.now(timezone.utc)
                age_hours = (now_utc - dt).total_seconds() / 3600.0
                if age_hours <= 48.5:
                    return True, f"Within 48h (ISO age: {age_hours:.1f}h)"
                return False, f"Exceeds 48h (ISO posted {age_hours:.1f}h ago: {iso_raw})"
            else:
                dt = datetime.strptime(iso_raw, '%Y-%m-%d').date()
                today_d = datetime.now().date()
                age_days = (today_d - dt).days
                if age_days <= 2:
                    return True, f"Within 48h (ISO date {iso_raw}, {age_days}d ago)"
                return False, f"Exceeds 48h (ISO date {iso_raw}, {age_days}d ago)"
        except Exception:
            pass

    # 3. Days pattern: strictly <= 2 days (48 hours)
    m_days = re.search(r'\b(\d+)\s*(?:d|day|days)\b', s)
    if m_days:
        days = int(m_days.group(1))
        if days <= 2:
            return True, f"Within 48h ({days} days ago)"
        else:
            return False, f"Exceeds 48h ({days} days ago > 2 days)"

    # 4. Explicit long durations: weeks, months, 30+
    if any(k in s for k in ['month', 'months', 'week', 'weeks', '30+', 'year', 'years']):
        return False, f"Exceeds 48h ({s})"

    # 5. Check calendar dates with BOTH zero-padded and unpadded days (e.g. 'Dec 5', 'Dec 05', '5 Dec', '05 Dec')
    now = datetime.now()
    valid_dates = []
    for d in range(3):  # Today (d=0), Yesterday (d=1), 2 days ago (d=2)
        dt = now - timedelta(days=d)
        mon = dt.strftime('%b').lower()
        day_unpad = str(dt.day)
        day_pad = f"{dt.day:02d}"
        valid_dates.extend([f"{day_unpad} {mon}", f"{mon} {day_unpad}", f"{day_pad} {mon}", f"{mon} {day_pad}"])

    for vd in valid_dates:
        if re.search(r'\b' + re.escape(vd) + r'\b', s):
            return True, f"Within 48h (date: {vd})"

    months = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec']
    if any(re.search(r'\b' + m + r'\b', s) for m in months):
        return False, f"Exceeds 48h (older calendar date: {s})"

    return True, "Within 48h (default accepted)"

def is_valid_experience(title, exp_str="", url="", body_text=""):
    """
    Validates that:
    1. Bottom limit is strictly ZERO (0-1, 0-2 YOE or fresher/intern/entry level).
    2. Upper limit does NOT exceed 2 years (strictly 0-2 YOE aligned with ~1 yr experience profile).
    3. No senior/lead/intermediate keywords or incompatible graduation-batch restriction.
    """
    title_lower = (title or "").lower()

    # 1. Reject any senior / mid-level title keywords
    for sb in STRICT_SENIOR_BLACKLIST:
        if re.search(r'\b' + re.escape(sb) + r'\b', title_lower):
            return False, f"Senior title keyword matched: '{sb}'"

    # Reject explicit non-candidate-year passout restrictions (defaults to 2026 batch)
    import config
    grad_year = str(config.CANDIDATE.get("graduation_year", "2026")).strip()
    grad_digit = grad_year[-1] if len(grad_year) == 4 and grad_year.isdigit() else "6"
    other_digits = "".join(d for d in "0123456789" if d != grad_digit)
    combined_title_exp = f"{title} {exp_str}".lower()
    if re.search(rf'\bonly\s*(?:202[{other_digits}])\s*(?:pass\s*out|batch|grad)', combined_title_exp) or \
       re.search(rf'(?:202[{other_digits}])\s*(?:pass\s*out|batch)\s*only', combined_title_exp) or \
       re.search(r'\b(?:summer|spring|fall|winter)\s*202[789]\b|\b202[789]\s*[–-]?\s*(?:summer\s*)?(?:intern|internship|co-op)\b', combined_title_exp) or \
       re.search(r"\b(?:new\s*grad(?:uate)?|class\s*of|batch)\s*(?:'|’|20)?2[789]\b|(?:^|[\s(])(?:'|’)\s*2[789]\b", combined_title_exp):
        return False, f"Restricted to non-{grad_year} graduation batch"

    # 2. Extract ranges from text and exp_str
    clean_text = f"{title} {exp_str} {body_text}".lower()
    ranges_found = []

    text_patterns = [
        r'(?<![a-z0-9])(\d{1,2})\s*(?:to|-|–)\s*(\d{1,2})\s*(?:years?|yrs?|yoe)\b',
        r'(?<![a-z0-9])(\d{1,2})\s*(?:to|-|–)\s*(\d{1,2})(?![a-z0-9])' if (exp_str and not body_text) else None
    ]
    # Also catch bare numeric ranges directly in job titles (e.g. "React Native Developer _2 to 4")
    title_bare_ranges = re.findall(r'(?<![a-z0-9])(\d{1,2})\s*(?:to|-|–)\s*(\d{1,2})(?![a-z0-9])', title_lower)
    for s_str, e_str in title_bare_ranges:
        try:
            s_i, e_i = int(s_str), int(e_str)
            if s_i <= 15 and e_i <= 20 and e_i >= s_i:
                ranges_found.append((s_i, e_i))
        except Exception:
            pass
    for pat in text_patterns:
        if not pat: continue
        target = exp_str.lower() if pat == text_patterns[1] else clean_text
        matches = re.findall(pat, target)
        for s_str, e_str in matches:
            try:
                ranges_found.append((int(s_str), int(e_str)))
            except:
                pass

    if url:
        url_matches = re.findall(r'(\d+)-to-(\d+)-years', url.lower()) + re.findall(r'(\d+)-(\d+)-years', url.lower())
        for s_str, e_str in url_matches:
            try:
                ranges_found.append((int(s_str), int(e_str)))
            except:
                pass

    if ranges_found:
        for start, end in ranges_found:
            # Rule 1: Bottom limit MUST be zero
            if start > 0:
                return False, f"Bottom limit is not zero: requires {start}-{end} YOE"
            # Rule 2: Upper limit MUST be <= 2 (aligned with 0-2 YOE constraint)
            if end > 2:
                return False, f"Upper limit exceeds 2 years: {start}-{end} YOE"
        return True, f"Valid Fresher Range (0-{max(r[1] for r in ranges_found)} YOE)"

    # 3. Check for plus patterns like '1+ years', '2+ years', '3+ years', '5+ years'
    combined = f"{clean_text} {url}".lower()
    m_plus = re.search(r'\b([1-9]\d*)\s*\+\s*years?', combined)
    if m_plus:
        return False, f"Plus pattern requires minimum {m_plus.group(1)} YOE (bottom not zero)"

    # 4. Check standalone single numbers before years (e.g. '2 years', '3 yrs')
    singles = re.findall(r'\b(\d+)\s*(?:year|yr)', combined)
    for s in singles:
        val = int(s)
        if val > 0:
            return False, f"Requires {val} years (bottom not zero)"

    # 5. Check body text for required experience section
    if body_text:
        body_snippet = body_text[:3000].lower()
        if re.search(r'(?:requirements|qualifications|experience required|minimum experience)[^.\n]{1,120}\b[1-9]\d*\+?\s*(?:year|yr)', body_snippet):
            return False, "Body text requires 1+ years experience (bottom not zero)"

    return True, "Valid Fresher / Entry Level Role"

def is_valid_fresher_job(title, exp_str="", url="", date_str="", body_text="", company_name="", salary_str=""):
    """
    Combined validation:
    1. Tech allowlist & domain blacklist
    2. Experience (bottom=0, upper<=3)
    3. Recency (posted <= 48 hours)
    4. Not a big famous company (exclude giants where chances are slim)
    5. Not an unpaid job (exclude unpaid roles/internships)
    """
    t_lower = (title or "").lower()

    # 1. Reject non-tech domains
    t_clean = t_lower.replace("recruiter recently active", "").replace("recruiter active", "")
    for db in DOMAIN_BLACKLIST:
        if re.search(r'\b' + re.escape(db) + r'\b', t_clean):
            return False, f"Non-tech / Blacklisted domain: {db}"

    # 2. Must match tech allowlist (word boundary for all keywords)
    has_tech = False
    for ta in TECH_ALLOWLIST:
        if re.search(r'\b' + re.escape(ta) + r'\b', t_lower):
            has_tech = True
            break
    if not has_tech:
        return False, "Title does not match software/tech engineering allowlist"

    # 3. Reject Big Famous Companies
    is_big, big_reason = is_big_famous_company(company_name)
    if is_big:
        return False, big_reason

    # 4. Reject Unpaid Roles
    is_unpaid, unpaid_reason = is_unpaid_or_low_salary(f"{title} {url}", salary_str, body_text)
    if is_unpaid:
        return False, unpaid_reason

    # 5. Check experience
    exp_ok, exp_reason = is_valid_experience(title, exp_str, url, body_text)
    if not exp_ok:
        return False, exp_reason

    # 6. Check recency (<= 48 hours)
    if date_str:
        rec_ok, rec_reason = is_posted_within_48_hours(date_str)
        if not rec_ok:
            return False, rec_reason

    return True, f"Valid Tech Fresher Job (Company: {company_name or 'OK'}, Exp: {exp_reason}, Recency: {date_str or '<=48h query'})"

if __name__ == '__main__':
    tests = [
        ("Software Engineer", "0-3 Yrs", "url-0-to-3-years", "1 day ago", "", "TechStartup Labs", "₹6 LPA"),
        ("Python Developer", "0-2 Yrs", "url-0-to-2-years", "Today", "", "Google", "₹20 LPA"),
        ("Unpaid Web Development Intern", "0-1 Yrs", "url-intern", "Today", "", "SmallFirm", "Unpaid"),
        ("Frontend Developer", "0-1 Yrs", "url-0-to-1-years", "Few Hours Ago", "", "InnovateTech", "₹8 LPA"),
        ("Senior Developer", "0-3 Yrs", "url-senior", "Today", "", "NextGen AI", "₹12 LPA"),
        ("AI / ML Intern", "Fresher", "url-intern", "Today", "", "VentureScale", "₹25,000/month")
    ]
    for t in tests:
        res, reason = is_valid_fresher_job(t[0], t[1], t[2], t[3], "", t[5], t[6])
        print(f"[{res}] {t[0]} at {t[5]} ({t[1]} | {t[3]} | {t[6]}) -> {reason}")
