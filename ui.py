"""ZERO workbench for linkedin-jobs-skill.

Stdlib HTTP server around the project's real, offline scoring engine:
profile.extract_profile -> match.score_job / match.rank -> odds.evaluate / odds.portfolio.
No LinkedIn request, no ATS call, no API key: the SAMPLE resume and SAMPLE postings
below are scored locally exactly as `lj` scores them.

    python ui.py --port 8000 --no-browser
"""

import argparse
import json
import os
import sys
import webbrowser
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "skills", "linkedin-jobs", "scripts")
sys.path.insert(0, SCRIPTS)

from linkedin_jobs.match import rank  # noqa: E402  (scripts added to sys.path)
from linkedin_jobs.models import JobDetails  # noqa: E402
from linkedin_jobs.odds import evaluate, portfolio  # noqa: E402
from linkedin_jobs.profile import extract_profile  # noqa: E402

UI_DIR = os.path.join(HERE, "ui")
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/zero.css": ("zero.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}

# SAMPLE input only. A resume and four postings, scored locally. Nothing here is
# fetched from LinkedIn; every figure is a relative index for ordering, not a probability.
SAMPLE_RESUME = (
    "Alex Doe\n"
    "B.Tech Computer Science student, expected graduation 2027.\n"
    "Machine Learning Intern 2025 - Present: built RAG pipelines with LangChain, "
    "FastAPI, Docker, PyTorch.\n"
    "Skills: Python, SQL, Git, Linux, AWS, scikit-learn"
)

_TODAY = date.today().isoformat()


def _job(job_id, title, company, desc, **kw):
    base = dict(
        id=job_id, title=title, company=company, location="Berlin, Germany",
        url="https://www.linkedin.com/jobs/view/" + job_id, description=desc,
        posted_date=_TODAY,
    )
    base.update(kw)
    return JobDetails(**base)


SAMPLE_JOBS = [
    _job("1", "Machine Learning Engineer Intern", "ThinkNovaa",
         "Requirements\n- Python\n- PyTorch\n- Docker\n- FastAPI\n- SQL",
         applicants="12 applicants", source="linkedin"),
    _job("2", "Data Engineer", "Globex",
         "Requirements\n- Python\n- SQL\n- Spark\n- Kafka\n- Airflow",
         applicants="Over 200 applicants", source="linkedin"),
    _job("3", "Senior Machine Learning Engineer", "Initech",
         "Requirements\n- Python\n- PyTorch\n- Docker\n- Kubernetes\n- 8 years of experience",
         applicants="48 applicants", source="linkedin",
         apply_url="https://boards.greenhouse.io/initech/jobs/3"),
    _job("4", "Software Engineer, Backend", "Acme",
         "Requirements\n- Python\n- SQL\n- Git\n- Linux\n- AWS",
         applicants="7 applicants", source="linkedin"),
]

_cache = None


def overview():
    return {
        "project": "linkedin-jobs-skill",
        "invariant": "Scores are relative indices for ordering, never real probabilities.",
        "engine": "profile.extract_profile → match.score_job → odds.evaluate → odds.portfolio",
        "weights": {"skills": 0.55, "title": 0.25, "seniority": 0.12, "recency": 0.08},
        "sample": {
            "resume_lines": len(SAMPLE_RESUME.splitlines()),
            "postings": len(SAMPLE_JOBS),
            "source": "offline SAMPLE fixtures — no LinkedIn / ATS request",
        },
        "network": "disabled in this workbench — local scoring only",
    }


def _profile_summary(profile):
    return {
        "titles": list(profile.titles),
        "skills": sorted(profile.skills),
        "years_experience": profile.years_experience,
        "seniority": profile.seniority.value if profile.seniority else None,
        "education": profile.education,
        "suggested_queries": list(profile.suggested_queries),
    }


def run_sample():
    """Real engine on the SAMPLE resume + postings. Cached after first call."""
    global _cache
    if _cache is not None:
        return _cache

    profile = extract_profile(SAMPLE_RESUME, "resume")
    scored = rank(SAMPLE_JOBS, profile)
    odds = [evaluate(s) for s in scored]
    by_id = {o.job_id: o for o in odds}

    rows = []
    for s in scored:
        o = by_id[s.id]
        rows.append({
            "id": s.id,
            "title": s.title,
            "company": s.company,
            "score": s.score,
            "tier": o.tier,
            "index": o.index,
            "roi": o.roi,
            "competition": o.competition,
            "effort_hours": o.effort_hours,
            "channel": o.channel,
            "matched_skills": list(s.matched_skills),
            "missing_skills": list(s.missing_skills),
            "reasons": list(s.reasons),
        })

    picks = portfolio(odds)
    _cache = {
        "profile": _profile_summary(profile),
        "ranked": rows,
        "portfolio": {tier: [o.job_id for o in picked] for tier, picked in picks.items()},
    }
    return _cache


def score_resume(resume):
    if not isinstance(resume, str) or not resume.strip() or len(resume) > 20000:
        raise ValueError("resume must be a non-empty string of at most 20000 characters")
    profile = extract_profile(resume, "resume")
    scored = rank(SAMPLE_JOBS, profile)
    rows = []
    for s in scored:
        o = evaluate(s)
        rows.append({
            "id": s.id, "title": s.title, "company": s.company, "score": s.score,
            "tier": o.tier, "index": o.index, "roi": o.roi,
            "matched_skills": list(s.matched_skills), "missing_skills": list(s.missing_skills),
        })
    return {"profile": _profile_summary(profile), "ranked": rows}


def profile_only(text):
    if not isinstance(text, str) or len(text) > 20000:
        raise ValueError("text must be a string of at most 20000 characters")
    return _profile_summary(extract_profile(text, "resume"))


class Handler(BaseHTTPRequestHandler):
    server_version = "ZERO-UI/1.0"

    def _json(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _static(self, name, ctype):
        path = os.path.join(UI_DIR, name)
        if not os.path.isfile(path):
            self._json(404, {"error": "missing static file"})
            return
        with open(path, "rb") as fh:
            body = fh.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise ValueError("invalid Content-Length")
        if length <= 0 or length > 2_000_000:
            raise ValueError("empty or oversized request body")
        payload = json.loads(self.rfile.read(length).decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("body must be a JSON object")
        return payload

    def do_GET(self):
        path = urlparse(self.path).path
        if path in STATIC:
            name, ctype = STATIC[path]
            self._static(name, ctype)
        elif path == "/api/overview":
            self._json(200, overview())
        elif path == "/api/health":
            self._json(200, {"ok": True, "project": "linkedin-jobs-skill"})
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            payload = self._body()
            if path == "/api/rank":
                self._json(200, run_sample())
            elif path == "/api/score":
                self._json(200, score_resume(payload.get("resume", "")))
            elif path == "/api/profile":
                self._json(200, profile_only(payload.get("text", "")))
            else:
                self._json(404, {"error": "not found"})
        except (ValueError, KeyError, TypeError) as exc:
            self._json(400, {"error": str(exc)})
        except Exception as exc:
            self._json(500, {"error": "%s: %s" % (type(exc).__name__, exc)})

    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


def main():
    p = argparse.ArgumentParser(description="ZERO workbench: linkedin-jobs scorer")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--no-browser", action="store_true", help="do not open a browser")
    args = p.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    url = "http://%s:%d/" % (args.host, args.port)
    print("ZERO workbench at %s (Ctrl+C to stop)" % url, flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped", flush=True)
    finally:
        server.server_close()


if __name__ == "__main__":
    main()