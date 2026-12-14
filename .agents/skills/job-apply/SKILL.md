---
name: job-apply
description: Find jobs matching my profile and apply via the browser. Use when asked to find or apply for jobs.
---

# Autonomous Job Search and Application Skill

This skill autonomously searches for matching job openings via JobSpy and direct remote/startup job boards, evaluates and scores them against the candidate's profile, and automatically submits applications without interactive approval prompts.

## Core Rules & Principles

1. **Target Milestone & Autonomous Execution**:
   - Primary target: **2,500 total applied jobs** (logged in `applied.csv`).
   - Run fully autonomously without prompting for human approval before selecting jobs, approving job lists, or submitting applications.

2. **Strict Profile & Resume Alignment**:
   - **Years of Experience**: Strictly match the candidate's early-career profile (~1 year internship experience, 2026 graduation).
     - **Allowed**: 0-1, 0-2, 0-3 years, Fresher, Entry Level, Associate, Intern, Junior.
     - **Strictly Disallowed**: Senior, Lead, Principal, Staff, Director, Manager, Architect, and any job requiring 3+, 4+, or 5+ years of experience.
   - **IT & Tech Roles Only**:
     - Software Engineer, Full-Stack Developer, Backend Developer, Frontend Developer, Android / Mobile Developer, AI / ML Engineer, Python Developer, Java Developer, React Developer, Node Developer, SDET / Automation Engineer, Cybersecurity Analyst.
     - Reject non-tech, sales, HR, telemarketing, data entry, mechanical, or operations roles.
   - **Paid Roles Only (Strictly No Unpaid Jobs)**:
     - Must be paid: within ₹5 - 12 LPA (or competitive stipend for entry-level / intern roles).
     - **Strictly reject** any listing mentioning "unpaid", "no stipend", "0 stipend", "zero stipend", "voluntary", "volunteer", or "unpaid internship".
   - **Recency**:
     - Apply only to recently posted jobs: **posted within 24 to 48 hours** (`hours_old <= 48` or `jobAge <= 2`).

3. **Company Targeting (Skip Big Famous Giants)**:
   - **Do NOT apply to big famous companies** where fresher chances via public job portal blasts are slim due to tens of thousands of automated applicants:
     - FAANG / Big Tech: Google, Amazon, Apple, Microsoft, Meta, Netflix.
     - Mega IT Consultancies & Mass Recruiters: TCS, Infosys, Wipro, Cognizant, Accenture, Capgemini, Deloitte, PwC, EY, KPMG, HCL, Tech Mahindra, LTIMindtree.
     - Banking & Wall Street Giants: Goldman Sachs, JPMorgan Chase, Morgan Stanley, Barclays, Standard Chartered, HSBC, Citi, Wells Fargo.
     - Mega Enterprise Tech: Intel, AMD, NVIDIA, Qualcomm, Cisco, Oracle, SAP, Salesforce, Adobe, IBM.
     - Mega Scale-ups with extreme application dumps: Uber, Airbnb, Stripe, Coinbase, Robinhood, Roblox, Rubrik, Flipkart, Swiggy, Zomato.
   - **Target**:
     - Startups, mid-sized product companies, boutique software engineering firms, and funded scale-ups (e.g. from Wellfound, Ashby, Greenhouse, Lever, Foundit, Naukri, and Unstop) where early-career interview conversion rates are significantly higher.

4. **Job Discovery Sources**:
   - **(A) Job Boards & Aggregators**:
     - Query `jobspy` across `linkedin`, `indeed`, `naukri`, `glassdoor`, `google` with `hours_old: 48` and `location: "India"` or remote.
   - **(B) Startup & Remote Boards**:
     - Wellfound (`wellfound.com`), Foundit, Unstop, Remotive, WeWorkRemotely, Ashby, and Greenhouse boards.
     - Keep jobs open to India, Worldwide, Anywhere, or APAC.

5. **Deduplication & Company Cooling Period**:
   - Check `applied.csv` before processing any job posting.
   - **URL Check**: Skip any job URL that already exists in `applied.csv`.
   - **Company 7-Day Rule**: Check previous entries in `applied.csv`; never apply to the same company twice within 7 days.

6. **Application Workflow & Edge Handling**:
   - **All Application Channels**: Try all application channels (Easy Apply, external career portals, ATS platforms).
   - Fill all standard fields (name, email, phone, location, links, education, experience, compensation expectations) using `profile.md`.
   - Attach `resume.pdf` from the workspace root.
   - **Login / CAPTCHA / OTP**: Skip and log status `"needs_manual"` with note `"Login/CAPTCHA/OTP required"`.
   - **Uncovered Form Questions**: Never invent an answer; skip and log status `"needs_answer"` with the question in the `note` column.
   - **Post-Submission Confirmation**:
     - Save confirmation screenshot to `screenshots/<YYYY-MM-DD>-<company_sanitized>.png`.
     - Append a record to `applied.csv` with status `"applied"`.

7. **Run Summary**:
   - Conclude each execution with a clean markdown summary report categorizing all processed jobs:
     - **Applied** (count and list with URLs and screenshot paths)
     - **Needs Manual** (count and list with login/CAPTCHA blockers)
     - **Needs Answer** (count and list with specific missing questions logged)
