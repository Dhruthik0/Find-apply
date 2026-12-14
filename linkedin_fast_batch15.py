import subprocess
import json
import time
import os
import re
import csv
import unicodedata
import random
from datetime import datetime, timedelta
from experience_filter import is_valid_fresher_job, is_big_famous_company
import chrome_tab_manager
import config

C = config.CANDIDATE
FAILED_FILE = "/tmp/failed_linkedin_jobs.json"

def load_failed_ids():
    if os.path.exists(FAILED_FILE):
        try:
            with open(FAILED_FILE, "r") as f:
                return set(json.load(f))
        except Exception:
            pass
    return set()

def record_failed_id(jid):
    FAILED_JOB_IDS.add(jid)
    try:
        with open(FAILED_FILE, "w") as f:
            json.dump(list(FAILED_JOB_IDS), f)
    except Exception:
        pass

FAILED_JOB_IDS = load_failed_ids()

APPLIED_CSV = config.APPLIED_CSV
CANONICAL_CSV = config.CANONICAL_CSV
JS_TMP_FILE = "/tmp/li_fast_exec.js"
MAX_LI_PER_DAY = 150
TARGET_TOTAL = config.TARGET_TOTAL
TAB_IDX = 1

QUERIES = [
    # Priority 1: Low-Traffic Early-Applicant (<10 Applicants, f_JIYN=true, <=48h)
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=full%20stack&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=backend%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=frontend%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=python%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=react%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=node%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=ai%20engineer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=android%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=qa%20engineer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer%20intern&location=India&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Bengaluru&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=full%20stack&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=ai%20engineer&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=generative%20ai&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=llm%20engineer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=machine%20learning&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=data%20engineer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=devops%20engineer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=cloud%20engineer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=sdet&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=java%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=fastapi%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=next.js%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=django%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=flutter%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=golang%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=typescript%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=react%20native%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=associate%20software%20engineer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=graduate%20software%20engineer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=ai%20engineer&location=Bengaluru&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=backend%20developer&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=frontend%20developer&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=python%20developer&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=react%20developer&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=node%20developer&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=junior%20software%20engineer&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=full%20stack&location=Bengaluru&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=backend%20developer&location=Bengaluru&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Hyderabad&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Pune&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Chennai&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Mumbai&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Delhi%20NCR&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=India&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=python%20developer&location=Bengaluru&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=data%20analyst&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=web%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=mern%20stack&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    # Priority 2: Top 48-Hour Fresh Engineering Roles (India + Remote)
    "https://www.linkedin.com/jobs/search/?keywords=junior%20software%20engineer&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=associate%20software%20engineer&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=entry%20level%20software%20engineer&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=fresher%20software%20engineer&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=software%20trainee&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer%20trainee&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=junior%20full%20stack%20developer&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=junior%20backend%20developer&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=junior%20frontend%20developer&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=junior%20python%20developer&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=junior%20react%20developer&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=junior%20node%20developer&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=junior%20web%20developer&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=junior%20qa%20engineer&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=junior%20sdet&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=junior%20data%20analyst&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=junior%20ai%20engineer&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=junior%20android%20developer&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=junior%20cloud%20engineer&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=junior%20devops%20engineer&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=software%20developer%20intern&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=react%20developer%20intern&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=python%20intern&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=full%20stack%20intern&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=frontend%20intern&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=backend%20intern&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=ai%20intern&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=qa%20intern&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=cyber%20security%20intern&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer%20entry%20level&location=Worldwide&f_WT=2&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=junior%20software%20engineer%20remote&location=Worldwide&f_WT=2&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer%202026&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=software%20developer%20fresher&location=Bengaluru&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=full%20stack%20developer%20fresher&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=backend%20developer%20fresher&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=frontend%20developer%20fresher&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=ai%20ml%20engineer%20fresher&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=generative%20ai%20intern&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=typescript%20developer%20junior&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=kotlin%20android%20developer&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=react%20native%20developer&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=fastapi%20developer&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=graduate%20software%20engineer&location=India&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer%20fresher&location=India&f_AL=true&f_TPR=r172800&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=junior%20software%20engineer&location=India&f_AL=true&f_TPR=r172800&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=software%20developer%20intern&location=India&f_AL=true&f_TPR=r172800&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=full%20stack%20developer%20fresher&location=India&f_AL=true&f_TPR=r172800&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=python%20developer%20fresher&location=India&f_AL=true&f_TPR=r172800&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=react%20developer%20fresher&location=India&f_AL=true&f_TPR=r172800&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=ai%20engineer%20fresher&location=India&f_AL=true&f_TPR=r172800&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Bengaluru&f_E=1%2C2&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Hyderabad&f_E=1%2C2&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Pune&f_E=1%2C2&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Mumbai&f_E=1%2C2&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Delhi%20NCR&f_E=1%2C2&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=full%20stack&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=python%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=ai%20engineer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer%20intern&location=India&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&start=50",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&start=75",
    "https://www.linkedin.com/jobs/search/?keywords=developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=backend%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=frontend%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=node%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=java%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=qa%20engineer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=devops%20engineer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=data%20engineer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=machine%20learning&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=full%20stack&location=Bengaluru&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20developer&location=Bengaluru&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=United%20States&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=European%20Union&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=ai%20engineer&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=full%20stack%20developer&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=full%20stack&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=full%20stack&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD&start=50",
    "https://www.linkedin.com/jobs/search/?keywords=backend%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=frontend%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=python%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=java%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=ai%20engineer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=software%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=software%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD&start=50",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Noida&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Gurugram&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Chennai&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=United%20Kingdom&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Canada&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Singapore&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=flutter%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=next.js%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=django%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=golang%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=sdet&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=sre&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=associate%20software%20engineer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=associate%20software%20engineer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=intern&location=Bengaluru&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=backend%20developer&location=Bengaluru&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=frontend%20developer&location=Bengaluru&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=ai%20ml&location=Bengaluru&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=typescript&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=next.js&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=fastapi&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=django&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=golang&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=flutter&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=react%20native&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=mlops&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=genai&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=ai%20agent&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=qa%20automation&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=playwright&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=full%20stack&location=United%20States&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=backend%20engineer&location=United%20States&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=python%20developer&location=United%20States&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=ai%20engineer&location=United%20States&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=full%20stack&location=European%20Union&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=backend%20developer&location=European%20Union&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Australia&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=United%20Arab%20Emirates&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD&start=50",
    "https://www.linkedin.com/jobs/search/?keywords=full%20stack&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=backend%20developer&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=frontend%20developer&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=python%20developer&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=ai%20engineer&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=United%20States&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=United%20States&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=full%20stack&location=United%20States&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=ai%20engineer&location=United%20States&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=European%20Union&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=European%20Union&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=United%20Kingdom&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Canada&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=data%20engineer&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=devops%20engineer&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=qa%20engineer&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer%20intern&location=Worldwide&f_WT=2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=ai%20intern&location=Worldwide&f_WT=2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=full%20stack&location=Bengaluru&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Bengaluru&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=python%20developer&location=Bengaluru&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=backend%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD&start=50",
    # Extra Priority Low-Traffic (<10 Applicants, f_JIYN=true, <=48h) across India + Global Remote
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Hyderabad&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Pune&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Chennai&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Noida&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Gurugram&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Delhi%20NCR&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=full%20stack&location=Bengaluru&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=backend%20developer&location=Bengaluru&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=frontend%20developer&location=Bengaluru&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=python%20developer&location=Bengaluru&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=typescript&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=next.js&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=fastapi&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=flutter&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=golang&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=rust%20developer&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=langchain&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=rag%20engineer&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=ai%20agent&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=platform%20engineer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=sde%201&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=graduate%20software%20engineer&location=India&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Germany&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Singapore&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Australia&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=United%20Arab%20Emirates&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=full%20stack&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=python%20developer&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD&start=25",
    # Deep Pagination & Startup Keyword Expansion (escape repeated page-1 results)
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD&start=50",
    "https://www.linkedin.com/jobs/search/?keywords=full%20stack&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD&start=50",
    "https://www.linkedin.com/jobs/search/?keywords=backend%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=frontend%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=ai%20engineer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=python%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=java%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=qa%20engineer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=devops%20engineer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=United%20States&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=full%20stack&location=United%20States&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=European%20Union&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=United%20Kingdom&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=Canada&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD&start=25",
    "https://www.linkedin.com/jobs/search/?keywords=founding%20engineer&location=Worldwide&f_WT=2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=founding%20engineer&location=India&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=product%20engineer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=product%20engineer&location=Worldwide&f_WT=2&f_E=1%2C2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=full%20stack%20ai&location=India&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=full%20stack%20ai&location=Worldwide&f_WT=2&f_AL=true&f_TPR=r172800&f_JIYN=true&sortBy=DD",
    "https://www.linkedin.com/jobs/search/?keywords=software%20engineer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD&start=100",
    "https://www.linkedin.com/jobs/search/?keywords=software%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD&start=75",
    "https://www.linkedin.com/jobs/search/?keywords=full%20stack&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD&start=75",
    "https://www.linkedin.com/jobs/search/?keywords=python%20developer&location=India&f_E=1%2C2&f_AL=true&f_TPR=r172800&sortBy=DD&start=50"
]

def run_js(js_code, timeout=15):
    return chrome_tab_manager.run_tab_js(TAB_IDX, js_code, timeout=timeout)

GENERIC_COMPANIES = {'confidential', 'companynameconfidential', 'techstartup', 'companyname', 'clientof', 'hiringfor', 'startup'}

def get_stats():
    applied_urls = set()
    total_applied = 0
    li_today_count = 0
    today_str = datetime.now().strftime("%Y-%m-%d")
    recent_companies = set()
    cutoff_date = datetime.now() - timedelta(days=7)
    if os.path.exists(APPLIED_CSV):
        with open(APPLIED_CSV, mode='r', encoding='utf-8') as f:
            reader = list(csv.DictReader(f))
            applied_rows = [r for r in reader if r.get('status') == 'applied']
            total_applied = len(applied_rows)
            for r in applied_rows:
                u = r.get('url', '').strip().rstrip('/')
                applied_urls.add(u)
                m = re.search(r'/view/(\d+)', u)
                if m: applied_urls.add(m.group(1))
                ct = f"{r.get('company', '').strip().lower()}--{r.get('title', '').strip().lower()}"
                if ct != '--': applied_urls.add(ct)
                if r.get('date', '').startswith(today_str) and 'linkedin.com' in u:
                    li_today_count += 1
                try:
                    app_date = datetime.strptime(r.get('date', '').strip(), "%Y-%m-%d")
                    if app_date >= cutoff_date:
                        c_name = re.sub(r'[^a-z0-9]', '', r.get('company', '').strip().lower())
                        if c_name and c_name not in GENERIC_COMPANIES:
                            recent_companies.add(c_name)
                except Exception:
                    pass
    return applied_urls, li_today_count, total_applied, recent_companies

def append_csv(company, title, url):
    norm_u = url.strip().rstrip('/')
    if os.path.exists(APPLIED_CSV):
        with open(APPLIED_CSV, mode='r', encoding='utf-8', errors='ignore') as f:
            for r in csv.reader(f):
                if len(r) >= 4 and r[3].strip().rstrip('/') == norm_u:
                    return
    today = datetime.now().strftime("%Y-%m-%d")
    row = [today, company, title, url, 95.0, "applied", "linkedin_easy_apply"]
    with open(APPLIED_CSV, mode='a', encoding='utf-8', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(row)
    try:
        with open(CANONICAL_CSV, mode='a', encoding='utf-8', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(row)
    except Exception:
        pass
    print(f"\n>>> LOGGED: [{company} - {title}] in applied.csv! <<<\n")

STEP_AUTOFILL_JS = r"""
(() => {
    const C = __CANDIDATE_JSON__;
    try {
        const dialog = document.querySelector('dialog, [role="dialog"], .jobs-easy-apply-modal');
        if (!dialog) return JSON.stringify({ action: "no_dialog" });

        const scrollable = dialog.querySelector('.jobs-easy-apply-modal__content, .artdeco-modal__content, [class*="content"]') || dialog;
        scrollable.scrollTop = scrollable.scrollHeight;

        // 1. Submit application
        const submitBtn = Array.from(dialog.querySelectorAll("button, [role='button']")).find(b => {
            const t = (b.innerText || '').trim().toLowerCase();
            const aria = (b.getAttribute('aria-label') || '').toLowerCase();
            return (t === "submit application" || t.includes("submit application") || t === "submit" || aria.includes("submit application")) && b.offsetHeight > 0;
        });
        if (submitBtn && !submitBtn.disabled) {
            submitBtn.scrollIntoView({ behavior: "instant", block: "center" });
            submitBtn.click();
            return JSON.stringify({ action: "submitted" });
        }

        // 2. City / Location typeahead
        const typeaheadInp = dialog.querySelector('input[data-testid="typeahead-input"], input[placeholder*="city" i], input[placeholder*="location" i]');
        if (typeaheadInp && (!typeaheadInp.value || typeaheadInp.value.trim() === '')) {
            const nativeSetter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value')?.set;
            if (nativeSetter) nativeSetter.call(typeaheadInp, C.city);
            else typeaheadInp.value = C.city;
            typeaheadInp.dispatchEvent(new Event('input', { bubbles: true }));
        }
        const cityOption = document.querySelector('div[role="option"], [role="listbox"] [role="option"]');
        if (cityOption) cityOption.click();

        // 3. Inputs
        const inputs = Array.from(dialog.querySelectorAll("input, textarea")).filter(i => i.type !== "hidden" && i.type !== "radio" && i.type !== "checkbox");
        inputs.forEach(inp => {
            if (inp.value && inp.value.trim() !== "" && inp.getAttribute('aria-invalid') !== 'true') return;

            const aria = (inp.getAttribute('aria-label') || '').toLowerCase();
            const labelText = (inp.labels && inp.labels[0] ? inp.labels[0].innerText : '').toLowerCase();
            let parentText = '';
            let p = inp;
            for (let i = 0; i < 4; i++) {
                if (p && p.innerText && (p.innerText.includes("?") || p.innerText.includes("*"))) {
                    parentText = p.innerText.toLowerCase();
                    break;
                }
                p = p ? p.parentElement : null;
            }
            const errText = (inp.closest('.fb-dash-form-element, .artdeco-text-input--container, div')?.querySelector('.artdeco-inline-feedback--error')?.innerText || '').toLowerCase();
            const qText = `${aria} ${labelText} ${parentText} ${errText} ${inp.name || ''} ${inp.id || ''}`.toLowerCase();

            let val = C.experience_years || "1";
            if (qText.includes("scale") || qText.includes("1-10") || qText.includes("1 to 10") || qText.includes("rate your") || qText.includes("rating")) {
                val = "8";
            } else if (qText.includes("cgpa") || qText.includes("gpa")) {
                val = C.cgpa;
            } else if (qText.includes("percentage") || qText.includes("percent") || qText.includes("marks")) {
                val = C.percentage;
            } else if (qText.includes("year") || qText.includes("experience") || qText.includes("exp") || qText.includes("how many") || qText.includes("total") || qText.includes("whole number") || qText.includes("decimal") || qText.includes("integer") || qText.includes("between") || inp.type === "number" || inp.inputMode === "numeric") {
                val = C.experience_years;
            } else if (qText.includes("ctc") || qText.includes("salary") || qText.includes("compensation")) {
                val = C.expected_ctc_inr;
            } else if (qText.includes("notice") || qText.includes("np") || qText.includes("serving")) {
                val = C.notice_period_days;
            } else if (qText.includes("email") || inp.type === "email") {
                val = C.email;
            } else if (qText.includes("phone") || qText.includes("mobile")) {
                val = C.phone;
            } else if (qText.includes("city") || qText.includes("location") || qText.includes("address")) {
                val = C.city;
            } else if (qText.includes("first") && qText.includes("name")) {
                val = C.first_name;
            } else if (qText.includes("last") && qText.includes("name")) {
                val = C.last_name;
            } else if (qText.includes("headline") || qText.includes("summary")) {
                val = C.headline;
            } else if (qText.includes("website") || qText.includes("portfolio") || qText.includes("github")) {
                val = C.github_url;
            } else if (qText.includes("linkedin")) {
                val = C.linkedin_url;
            } else if (inp.getAttribute('aria-invalid') === 'true') {
                val = "1";
            } else if (inp instanceof HTMLTextAreaElement || qText.includes("why") || qText.includes("about") || qText.includes("cover") || qText.includes("describe")) {
                val = C.cover_letter;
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

        // 4. Dropdowns
        const selects = Array.from(dialog.querySelectorAll("select"));
        selects.forEach(sel => {
            if (sel.value && sel.value !== "" && !sel.value.toLowerCase().includes("select")) return;
            let opts = Array.from(sel.options);
            let opt = opts.find(o => {
                const ot = o.text.toLowerCase();
                return ot.includes("india") || ot.includes("yes") || ot.includes("immediate") || ot.includes("0-2") || ot.includes("0 - 1") || ot.includes("less than 1") || ot.includes("male") || ot.includes("bachelor") || ot.includes("b.tech") || ot.includes("native") || ot.includes("bilingual") || ot.includes("fluent") || ot.includes("professional") || ot.includes("bengaluru") || o.text === "5";
            });
            if (!opt && opts.length > 1) opt = opts[1];
            if (opt) {
                sel.value = opt.value;
                sel.dispatchEvent(new Event('change', { bubbles: true }));
            }
        });

        // 5. Radios
        const allRadios = Array.from(dialog.querySelectorAll("input[type='radio']"));
        const radioGroups = {};
        allRadios.forEach(r => {
            const name = r.name || 'unnamed';
            if (!radioGroups[name]) radioGroups[name] = [];
            radioGroups[name].push(r);
        });
        Object.values(radioGroups).forEach(group => {
            if (!group.some(r => r.checked)) {
                let target = group.find(r => {
                    const l = (r.labels && r.labels[0] ? r.labels[0].innerText : r.value || '').toLowerCase();
                    const q = (r.closest('fieldset')?.innerText || '').toLowerCase();
                    if (q.includes('sponsorship') || q.includes('visa')) return l.includes('no');
                    return l.includes("yes") || l.includes("immediate") || l.includes("authorized") || l.includes("consent");
                }) || group[0];
                target.checked = true;
                target.dispatchEvent(new Event('change', { bubbles: true }));
                const lbl = target.labels && target.labels[0] ? target.labels[0] : (target.parentElement ? target.parentElement : target);
                lbl.click();
            }
        });

        // 6. Checkboxes
        const cbs = Array.from(dialog.querySelectorAll("input[type='checkbox']:not(:checked)"));
        cbs.forEach(cb => {
            cb.checked = true;
            cb.dispatchEvent(new Event('change', { bubbles: true }));
            cb.click();
        });

        // 6b. Resume selection
        const resumeCards = Array.from(dialog.querySelectorAll('.jobs-resume-picker__resume-list-item, [data-test-jobs-resume-picker] li, [class*="resume-card"], .jobs-document-upload__title'));
        if (resumeCards.length > 0) {
            const firstCard = resumeCards[0];
            const selectBtn = firstCard.querySelector('button, input[type="radio"], [role="radio"]') || firstCard;
            selectBtn.click();
        }

        return JSON.stringify({ action: "filled" });
    } catch(e) {
        return JSON.stringify({ action: "error", msg: e.message });
    }
})();
""".replace("__CANDIDATE_JSON__", json.dumps(C))

ADVANCE_MODAL_JS = r"""
(() => {
    try {
        const dialog = document.querySelector('dialog, [role="dialog"], .jobs-easy-apply-modal');
        if (!dialog) return JSON.stringify({ action: "no_dialog" });

        const submitBtn = Array.from(dialog.querySelectorAll("button, [role='button']")).find(b => {
            const t = (b.innerText || '').trim().toLowerCase();
            const aria = (b.getAttribute('aria-label') || '').toLowerCase();
            return (t === "submit application" || t.includes("submit application") || t === "submit" || aria.includes("submit application")) && b.offsetHeight > 0;
        });
        if (submitBtn && !submitBtn.disabled) {
            submitBtn.scrollIntoView({ behavior: "instant", block: "center" });
            submitBtn.click();
            return JSON.stringify({ action: "submitted" });
        }

        const nextBtn = Array.from(dialog.querySelectorAll("button")).find(b => {
            const t = b.innerText.trim().toLowerCase();
            return (t === "next" || t.includes("next") || t === "review" || t.includes("review")) && !b.disabled && b.offsetHeight > 0;
        });
        if (nextBtn) {
            nextBtn.scrollIntoView({ behavior: "instant", block: "center" });
            nextBtn.click();
            const errEl = dialog.querySelector('.artdeco-inline-feedback--error, [aria-invalid="true"]');
            return JSON.stringify({ action: "advanced", btn: nextBtn.innerText.trim(), hasError: !!errEl });
        }
        return JSON.stringify({ action: "blocked_validation" });
    } catch(e) {
        return JSON.stringify({ action: "error", msg: e.message });
    }
})();
"""

def close_dialog_if_open():
    run_js("""
    (() => {
        const dialog = document.querySelector('dialog, [role="dialog"], .jobs-easy-apply-modal');
        if (dialog) {
            const dismissBtn = dialog.querySelector('button[aria-label*="Dismiss"], button[data-test-modal-close-btn], .artdeco-modal__dismiss');
            if (dismissBtn) dismissBtn.click();
            setTimeout(() => {
                const discardBtn = Array.from(document.querySelectorAll('button')).find(b => b.innerText.toLowerCase().includes('discard'));
                if (discardBtn) discardBtn.click();
            }, 400);
        }
    })()
    """)

def solve_easy_apply_modal(company, title, job_id):
    for step in range(1, 9):
        raw_res = run_js(STEP_AUTOFILL_JS)
        try: res_obj = json.loads(raw_res)
        except Exception: res_obj = {}

        action = res_obj.get("action")
        if action == "no_dialog":
            if step <= 2:
                time.sleep(1.5)
                continue
            chk = run_js('(() => { return (document.body.innerText.includes("Application submitted") || document.body.innerText.includes("Applied")) ? "yes" : "no"; })()')
            if chk == "yes":
                clean_url = f"https://www.linkedin.com/jobs/view/{job_id}/"
                append_csv(company, title, clean_url)
                return True
            print(f"    [Modal debug] step={step} no_dialog url={run_js('location.href')[:90]}")
            close_dialog_if_open()
            return False

        if action == "submitted":
            time.sleep(2.5)
            clean_url = f"https://www.linkedin.com/jobs/view/{job_id}/"
            append_csv(company, title, clean_url)
            return True

        # Wait for React state flush, then advance/submit
        time.sleep(0.5)
        adv_raw = run_js(ADVANCE_MODAL_JS)
        try: adv_obj = json.loads(adv_raw)
        except Exception: adv_obj = {}
        adv_act = adv_obj.get("action")

        if adv_act == "submitted":
            time.sleep(2.5)
            clean_url = f"https://www.linkedin.com/jobs/view/{job_id}/"
            append_csv(company, title, clean_url)
            return True
        elif adv_act == "advanced":
            time.sleep(1.2)
        elif adv_act == "blocked_validation":
            diag = run_js(r'''(() => {
                const d = document.querySelector('dialog, [role="dialog"], .jobs-easy-apply-modal');
                if (!d) return 'NO_DIALOG';
                const errs = Array.from(d.querySelectorAll('.artdeco-inline-feedback--error, [aria-invalid="true"]')).map(e => (e.innerText||e.getAttribute('aria-label')||'invalid').trim()).slice(0,3);
                const btns = Array.from(d.querySelectorAll('button')).filter(b => b.offsetHeight>0).map(b => (b.innerText||'').trim() + (b.disabled?':DIS':'')).filter(Boolean);
                return JSON.stringify({errs, btns: btns.slice(-5), snip: (d.innerText||'').replace(/\s+/g,' ').slice(0,220)});
            })()''')
            print(f"    [Modal debug] step={step} blocked_validation diag={diag}")
            if step == 1:
                time.sleep(1.0)
                continue
            close_dialog_if_open()
            return False
        elif adv_act == "no_dialog":
            chk = run_js('(() => { return (document.body.innerText.includes("Application submitted") || document.body.innerText.includes("Applied")) ? "yes" : "no"; })()')
            if chk == "yes":
                clean_url = f"https://www.linkedin.com/jobs/view/{job_id}/"
                append_csv(company, title, clean_url)
                return True
            close_dialog_if_open()
            return False
        time.sleep(1.0)

    close_dialog_if_open()
    return False

def is_vetted_job(title, company, full_text):
    norm_title = unicodedata.normalize('NFKD', title).lower()
    norm_comp = unicodedata.normalize('NFKD', company).lower()
    norm_full = unicodedata.normalize('NFKD', full_text).lower()

    is_big, big_reason = is_big_famous_company(company)
    if is_big:
        return False, f"MNC blacklist: {company} ({big_reason})"

    senior_blacklist = [
        'senior', 'sr.', 'sr ', 'lead', 'principal', 'staff', 'director', 
        'manager', 'head of', 'architect', 'expert', 'sde 2', 'sde 3', 'sde2', 'sde3',
        'sde ii', 'sde iii', 'level 2', 'level 3', 'l2', 'l3', 'vp', 'vice president',
        'sde3/4', 'sde 3/4', 'product owner', 'product manager', 'engineer ii', 'engineer iii',
        ' ii ', ' iii ', ' iv ', ' ii', ' iii'
    ]
    if any(sb in norm_title for sb in senior_blacklist):
        return False, f"Senior blacklist: {title}"

    # Experience check > 2 yrs
    m_exp = re.findall(r'(\d+)\s*(?:-|to|\+)\s*(\d+)?\s*(?:yr|year)s?', norm_title)
    for m in m_exp:
        if int(m[0]) >= 2:
            return False, f"Experience req >= 2 yrs: {title}"

    domain_blacklist = [
        'mechanical', 'civil', 'electrical', 'automotive', 'production', 
        'manufacturing', 'metallurgy', 'aluminium', 'lifts', 'elevator', 
        'chemical', 'construction', 'plant', 'maintenance', 'site engineer', 
        'supply chain', 'scm', 'logistics', 'warehouse', 'insurance', 'motor', 'sales', 
        'marketing', 'business development', 'bpo', 'telecaller', 'customer support', 
        'cst', 'customer success', 'customer experience', 'voice process', 'non-voice', 
        'content writer', 'copywriter', 'hr', 'recruiter', 'talent acquisition', 
        'accounting', 'auditing', 'finance', 'collections', 'legal', 'medical', 'labview',
        'sap abap', 'sap hana', 'abap', 'commissioning',
        'cad', 'autocad', 'fire', 'hvac', 'piping', 'plumbing', 'mep', 'det', 'diploma',
        'instrumentation', 'welding', 'structural', 'draftsman', 'fabrication', 'technician',
        'uav', 'avionics', 'drone', 'aerospace', 'chemist', 'laboratory', 'ndt', 'qc'
    ]
    if any(db in norm_title for db in domain_blacklist):
        return False, f"Domain blacklist: {title}"

    tech_allowlist = [
        'software', 'developer', 'engineer', 'sde', 'full stack', 'fullstack', 
        'frontend', 'front end', 'backend', 'back end', 'web', 'android', 
        'kotlin', 'react', 'flutter', 'mobile', 'python', 'java', 'node', 
        'golang', 'ai', 'ml', 'artificial intelligence', 'machine learning', 'llm', 'generative',
        'data', 'qa', 'quality assurance', 'sdet', 'programmer', 'cloud', 'devops',
        'cyber', 'security', 'ios', 'typescript', 'next.js', 'rust', 'automation', 'platform', 'embedded'
    ]
    if not any(ta in norm_title for ta in tech_allowlist):
        return False, f"Non-software title: {title}"

    # Recency check: reject only explicit stale cards (>48h); '&f_TPR=r172800' enforces <=48h even when LinkedIn replaces date with 'Viewed'
    if any(old in norm_full for old in ['week ago', 'weeks ago', 'month ago', 'months ago', 'year ago', '30+ days', '3 days ago', '4 days ago', '5 days ago', '6 days ago']):
        return False, f"Not recent (<48h)"

    return True, "OK"

def process_search_query(search_url):
    applied_urls, li_count, total_applied, recent_companies = get_stats()
    print(f"\n==========================================")
    print(f"Navigating to LinkedIn query: {search_url}")
    print(f"LinkedIn Applied Today: {li_count} / {MAX_LI_PER_DAY}")
    print(f"Total Applied: {total_applied} / {TARGET_TOTAL}")
    print(f"==========================================\n")

    chrome_tab_manager.set_tab_url(TAB_IDX, search_url)
    for _ in range(10):
        time.sleep(0.5)
        if run_js("!!document.querySelector('[data-testid=\"lazy-column\"]')") == "true":
            break
    auth_chk = run_js(r'''(() => {
        const u = window.location.href.toLowerCase();
        const t = (document.body.innerText || "").slice(0, 1000);
        const col = !!document.querySelector('[data-testid="lazy-column"]');
        const loggedOut = !col && (u.includes('/login') || u.includes('authwall') || u.includes('checkpoint') || t.includes('Sign in to create job alert') || (t.includes('Join now') && t.includes('Sign in')));
        return loggedOut ? 'AUTH_REQUIRED' : 'OK';
    })()''')
    if auth_chk == "AUTH_REQUIRED":
        return "AUTH_REQUIRED"
    time.sleep(0.8)

    # Scroll lazy column
    run_js("""
    (() => {
        const col = document.querySelector('[data-testid="lazy-column"]');
        if (col) {
            col.scrollTop = col.scrollHeight / 2;
            setTimeout(() => { col.scrollTop = col.scrollHeight; }, 700);
        }
    })()
    """)
    time.sleep(1.2)

    raw_cards = run_js("""
    (() => {
        const col = document.querySelector('[data-testid="lazy-column"]');
        if (!col) return JSON.stringify([]);
        const cards = [];
        for (let i = 0; i < col.children.length; i++) {
            const child = col.children[i];
            const text = child.innerText || "";
            if (!text.trim()) continue;
            const lines = text.split("\\n").map(l => l.trim()).filter(Boolean);
            const isApplied = lines.some(l => l === "Applied" || /^Applied\\s/i.test(l)) || text.includes("application submitted");
            const hasEasyApply = text.includes("Easy Apply");
            cards.push({
                index: i,
                lines: lines,
                fullText: text,
                isApplied: isApplied,
                hasEasyApply: hasEasyApply
            });
        }
        return JSON.stringify(cards);
    })()
    """)
    try: cards = json.loads(raw_cards)
    except: cards = []

    print(f"Found {len(cards)} items on this page.")

    pending_view_jobs = []
    for c in cards:
        applied_urls, li_count, total_applied, recent_companies = get_stats()
        if li_count >= MAX_LI_PER_DAY or total_applied >= TARGET_TOTAL:
            print("Target reached for LinkedIn batch or total!")
            return True

        if c.get("isApplied") or not c.get("hasEasyApply"):
            continue

        lines = c.get("lines", [])
        if len(lines) < 2:
            continue

        title = lines[0]
        if "Selected," in title:
            title = lines[1] if len(lines) > 1 else title
        
        company = "Startup"
        for l in lines[1:]:
            ll = l.strip().lower()
            if not ll or ll in ["·", "•", "|", "-", "promoted", "actively recruiting", "be an early applicant"]:
                continue
            if any(k in ll for k in ["bengaluru", "posted", "easy apply", "applicant", "ago", "india", "on-site", "hybrid", "remote", "division", "district", "city", "area"]):
                continue
            if ll != title.lower():
                company = l
                break

        comp_clean = re.sub(r'[^a-z0-9]', '', company.lower().strip())
        if comp_clean and comp_clean not in GENERIC_COMPANIES and comp_clean in recent_companies:
            print(f"[SKIP-7DAY-COMPANY-LIMIT] Already applied to '{company}' in past 7 days.")
            continue

        comp_title = f"{company.strip().lower()}--{title.strip().lower()}"
        if comp_title in applied_urls or comp_title in FAILED_JOB_IDS:
            continue

        is_fresher, r_fresher = is_valid_fresher_job(title, "", "", company_name=company)
        if not is_fresher:
            continue

        is_valid, reason = is_vetted_job(title, company, c.get("fullText", ""))
        if not is_valid:
            continue

        print(f"\nProcessing: [{company}] {title}")
        idx = c.get("index")
        click_card_js = f"""
        (() => {{
            const col = document.querySelector('[data-testid="lazy-column"]');
            if (!col || !col.children[{idx}]) return "no child";
            const child = col.children[{idx}];
            const btn = child.querySelector('[role="button"]') || child;
            ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click'].forEach(evt => {{
                btn.dispatchEvent(new MouseEvent(evt, {{ bubbles: true, cancelable: true, view: window }}));
            }});
            return "clicked";
        }})()
        """
        run_js(click_card_js)
        time.sleep(0.9)

        info_js = """
        (() => {
            const url = window.location.href;
            const m = url.match(/currentJobId=(\\d+)/);
            const jid = m ? m[1] : "";
            const els = Array.from(document.querySelectorAll('button, a, [class*="jobs-apply-button"]'))
                .filter(b => b.offsetHeight > 0 && !b.closest('[data-testid="lazy-column"]'));
            const eaBtn = els.find(b => {
                const t = (b.innerText || '').trim();
                const aria = (b.getAttribute('aria-label') || '').trim();
                return t === 'Easy Apply' || aria.includes('Easy Apply');
            });
            const descEl = document.querySelector('.jobs-description, .jobs-box__html-content, #job-details, .jobs-search__job-details--wrapper');
            const desc = descEl ? (descEl.innerText || '').slice(0, 4000) : '';
            return JSON.stringify({ jid: jid, hasEA: !!eaBtn, desc: desc, w: window.innerWidth });
        })()
        """
        raw_info = run_js(info_js)
        try:
            info = json.loads(raw_info)
            if isinstance(info, str):
                info = json.loads(info)
            if isinstance(info, list) and len(info) > 0 and isinstance(info[0], dict):
                info = info[0]
            if not isinstance(info, dict):
                info = {}
        except Exception:
            info = {}

        job_id = info.get("jid")
        if not job_id:
            continue

        if job_id in applied_urls or f"https://www.linkedin.com/jobs/view/{job_id}/" in applied_urls or job_id in FAILED_JOB_IDS:
            print(f"Job ID {job_id} already applied or previously failed. Skipping.")
            record_failed_id(comp_title)
            continue

        if not info.get("hasEA"):
            # On narrow viewports (e.g. w=854), split-pane Easy Apply button is hidden; queue direct /jobs/view/{job_id}/
            if info.get("w", 1200) < 1050 or not info.get("desc"):
                pending_view_jobs.append((job_id, company, title, comp_title))
            else:
                record_failed_id(comp_title)
            continue

        jd_text = info.get("desc", "")
        if jd_text:
            jd_ok, jd_reason = is_valid_fresher_job(title, "", f"https://www.linkedin.com/jobs/view/{job_id}/", body_text=jd_text, company_name=company)
            if not jd_ok:
                print(f"[SKIP-JD-FILTER] [{company}] {title}: {jd_reason}")
                record_failed_id(job_id)
                record_failed_id(comp_title)
                continue

        print(f"Clicking Easy Apply for [{company}] {title}...")
        run_js("""
        (() => {
            const els = Array.from(document.querySelectorAll('button, a, [class*="jobs-apply-button"]'))
                .filter(b => b.offsetHeight > 0 && !b.closest('[data-testid="lazy-column"]'));
            const eaBtn = els.find(b => {
                const t = (b.innerText || '').trim();
                const aria = (b.getAttribute('aria-label') || '').trim();
                return t === 'Easy Apply' || aria.includes('Easy Apply');
            });
            if (eaBtn) {
                ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click'].forEach(evt => {
                    try { eaBtn.dispatchEvent(new MouseEvent(evt, { bubbles: true, cancelable: true, view: window })); } catch(e) {}
                });
                try { eaBtn.click(); } catch(e) {}
            }
        })()
        """)
        time.sleep(1.5)

        success = solve_easy_apply_modal(company, title, job_id)
        if success:
            print(f"SUCCESS: Applied to [{company}] {title}!")
            time.sleep(1.5)
        else:
            print(f"Modal could not be submitted for [{company}] {title}")
            record_failed_id(job_id)
            record_failed_id(comp_title)
            time.sleep(1.0)

    # Direct /jobs/view/{job_id}/ fallback when split-pane right panel is hidden at narrow viewport widths
    for job_id, company, title, comp_title in pending_view_jobs:
        applied_urls, li_count, total_applied, recent_companies = get_stats()
        if li_count >= MAX_LI_PER_DAY or total_applied >= TARGET_TOTAL:
            return True
        comp_clean = re.sub(r'[^a-z0-9]', '', company.lower().strip())
        if comp_clean and comp_clean not in GENERIC_COMPANIES and comp_clean in recent_companies:
            print(f"[SKIP-7DAY-COMPANY-LIMIT] Already applied to '{company}' in past 7 days.")
            continue
        if job_id in applied_urls or f"https://www.linkedin.com/jobs/view/{job_id}/" in applied_urls or job_id in FAILED_JOB_IDS or comp_title in FAILED_JOB_IDS:
            continue

        view_url = f"https://www.linkedin.com/jobs/view/{job_id}/"
        chrome_tab_manager.set_tab_url(TAB_IDX, view_url)
        for _ in range(12):
            time.sleep(0.5)
            has_btn = run_js("!!Array.from(document.querySelectorAll('button, a')).find(b => b.offsetHeight>0 && ((b.innerText||'').trim()==='Easy Apply' || (b.getAttribute('aria-label')||'').includes('Easy Apply')))")
            if has_btn == "true" or has_btn is True:
                break
        time.sleep(0.6)

        v_raw = run_js("""
        (() => {
            const btns = Array.from(document.querySelectorAll('button, a')).filter(b => b.offsetHeight > 0);
            const eaBtn = btns.find(b => ((b.innerText || '').trim() === 'Easy Apply') || ((b.getAttribute('aria-label') || '').includes('Easy Apply')));
            const desc = (document.body.innerText || '').slice(0, 5000);
            const applied = desc.includes('Application submitted') || btns.some(b => (b.innerText||'').trim() === 'Applied');
            return JSON.stringify({ hasEA: !!eaBtn, applied: applied, desc: desc });
        })()
        """)
        try:
            vinfo = json.loads(v_raw)
        except Exception:
            vinfo = {}
        if vinfo.get("applied") or not vinfo.get("hasEA"):
            print(f"[SKIP-VIEW] [{company}] {title}: applied={vinfo.get('applied')}, hasEA={vinfo.get('hasEA')}")
            record_failed_id(job_id)
            record_failed_id(comp_title)
            continue
        jd_text = vinfo.get("desc", "")
        if jd_text:
            jd_ok, jd_reason = is_valid_fresher_job(title, "", view_url, body_text=jd_text, company_name=company)
            if not jd_ok:
                print(f"[SKIP-JD-FILTER] [{company}] {title}: {jd_reason}")
                record_failed_id(job_id)
                record_failed_id(comp_title)
                continue

        print(f"Clicking Easy Apply (direct view) for [{company}] {title}...")
        run_js("""
        (() => {
            const btns = Array.from(document.querySelectorAll('button, a')).filter(b => b.offsetHeight > 0);
            const eaBtn = btns.find(b => ((b.innerText || '').trim() === 'Easy Apply') || ((b.getAttribute('aria-label') || '').includes('Easy Apply')));
            if (eaBtn) {
                ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click'].forEach(evt => {
                    try { eaBtn.dispatchEvent(new MouseEvent(evt, { bubbles: true, cancelable: true, view: window })); } catch(e) {}
                });
                try { eaBtn.click(); } catch(e) {}
            }
        })()
        """)
        time.sleep(1.5)
        success = solve_easy_apply_modal(company, title, job_id)
        if success:
            print(f"SUCCESS: Applied to [{company}] {title}!")
            time.sleep(1.5)
        else:
            print(f"Modal could not be submitted for [{company}] {title}")
            record_failed_id(job_id)
            record_failed_id(comp_title)
            time.sleep(1.0)

    return False

QUERY_COOLDOWN_FILE = "/tmp/linkedin_query_cooldown.json"

def load_query_cooldown():
    if os.path.exists(QUERY_COOLDOWN_FILE):
        try:
            with open(QUERY_COOLDOWN_FILE, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return {}

def save_query_cooldown(cd):
    try:
        with open(QUERY_COOLDOWN_FILE, "w") as f:
            json.dump(cd, f)
    except Exception:
        pass

def main():
    pause_file = config.LINKEDIN_PAUSE_FILE
    if os.path.exists(pause_file):
        try:
            with open(pause_file, "r") as pf:
                until_ts = float(pf.read().strip())
            if time.time() < until_ts:
                resume_str = datetime.fromtimestamp(until_ts).strftime("%Y-%m-%d %H:%M:%S")
                print(f"[PAUSED] LinkedIn is paused per user request until {resume_str}. Skipping.")
                return
        except Exception:
            pass
    start_ts = time.time()
    applied_urls, li_count, total, recent_companies = get_stats()
    print("=== LinkedIn Fast Runner (Strictly 0-2 YOE <=48h) ===")
    print(f"Current Applied Total: {total} / {TARGET_TOTAL}")
    print(f"LinkedIn Today: {li_count} / {MAX_LI_PER_DAY}")

    cooldowns = load_query_cooldown()
    now_ts = time.time()
    active_queries = [q for q in QUERIES if now_ts - cooldowns.get(q, 0) > 900]
    if not active_queries:
        active_queries = list(QUERIES)
    low_traffic = sorted([q for q in active_queries if 'f_JIYN=true' in q], key=lambda q: cooldowns.get(q, 0))
    general = sorted([q for q in active_queries if 'f_JIYN=true' not in q], key=lambda q: cooldowns.get(q, 0))
    # Interleave 1 low-traffic (<10 applicants) + 1 global/remote/India general query so neither starves
    interleaved = []
    for a, b in zip(low_traffic, general):
        interleaved.extend([a, b])
    interleaved.extend(low_traffic[len(general):])
    interleaved.extend(general[len(low_traffic):])
    active_queries = interleaved
    print(f"Active uncooled LinkedIn queries: {len(active_queries)} / {len(QUERIES)} (Under-10-Applicants priority: {len(low_traffic)}, General: {len(general)})")

    for q in active_queries:
        if time.time() - start_ts > 165:
            print("Reached 165s soft rotation budget for LinkedIn; exiting cleanly.")
            break
        _, before_cnt, _, _ = get_stats()
        done = process_search_query(q)
        if done == "AUTH_REQUIRED":
            print("⚠️ [LINKEDIN AUTH REQUIRED] LinkedIn session expired in Chrome Tab 1. Skipping remaining LinkedIn queries cleanly until signed back in.")
            break
        _, after_cnt, _, _ = get_stats()
        if after_cnt == before_cnt:
            cooldowns[q] = time.time()
            save_query_cooldown(cooldowns)
        if done:
            break

    applied_urls, li_count, total, recent_companies = get_stats()
    print(f"\n==========================================")
    print(f"LinkedIn Fast Runner Completed.")
    print(f"LinkedIn Submissions: {li_count}")
    print(f"Grand Total Applied: {total} / {TARGET_TOTAL}")
    print(f"==========================================\n")

if __name__ == "__main__":
    main()
