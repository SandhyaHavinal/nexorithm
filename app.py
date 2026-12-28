import os, uuid
from datetime import datetime
from functools import wraps
from io import BytesIO

import fitz
import requests
from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for, flash, session, send_file
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from google import genai
import research_engine as engine
import json
import time
import re
from docx import Document
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"), override=False)
app = Flask(__name__)
os.makedirs(app.instance_path, exist_ok=True)
_secret_file = os.path.join(app.instance_path, ".session-secret")
if not os.path.exists(_secret_file):
    import secrets
    with open(_secret_file, "x", encoding="utf-8") as f:
        f.write(secrets.token_hex(32))
with open(_secret_file, encoding="utf-8") as f:
    app.config["SECRET_KEY"] = os.getenv("SECRET_KEY") or f.read().strip()
app.config["MAX_CONTENT_LENGTH"] = 150 * 1024 * 1024
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///nexorithm.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["UPLOAD_FOLDER"] = os.path.join(app.root_path, "uploads")
os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
os.makedirs(app.instance_path, exist_ok=True)
db = SQLAlchemy(app)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(160), unique=True, nullable=False)
    password = db.Column(db.String(255), nullable=False)

class Paper(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    filename = db.Column(db.String(255), nullable=False)
    extracted_text = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Research(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    title = db.Column(db.String(240), nullable=False)
    section = db.Column(db.String(80), nullable=False)
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class SearchPaper(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    batch_id = db.Column(db.String(40), index=True, nullable=False)
    title = db.Column(db.String(500), nullable=False)
    abstract = db.Column(db.Text, default="")
    authors = db.Column(db.String(1000), default="")
    year = db.Column(db.String(20), default="")
    url = db.Column(db.String(1000), default="")
    citations = db.Column(db.Integer, default=0)

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper

def gemini_text(prompt):
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        raise RuntimeError("Gemini API key missing. Add it to your .env file.")
    client = genai.Client(api_key=key)
    model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    last_error = None
    for attempt in range(4):
        try:
            response = client.models.generate_content(model=model, contents=prompt)
            return response.text or "No response was returned by Gemini."
        except Exception as exc:
            last_error = exc
            message = str(exc).lower()
            transient = any(x in message for x in ("503", "429", "unavailable", "high demand", "resource_exhausted", "temporarily"))
            if not transient or attempt == 3:
                raise
            time.sleep(min(2 ** attempt, 8))
    raise last_error


def _clean_text(value):
    """Convert provider text/HTML snippets to plain, bounded text."""
    if not value:
        return ""
    value = re.sub(r"<[^>]+>", " ", str(value))
    return re.sub(r"\s+", " ", value).strip()

def _search_semantic_scholar(query, limit=50):
    response = requests.get(
        "https://api.semanticscholar.org/graph/v1/paper/search",
        params={"query": query, "limit": limit, "fields": "title,abstract,authors,year,url,openAccessPdf,citationCount"},
        timeout=20, headers={"User-Agent": "NEXORITHM/1.0"}
    )
    response.raise_for_status()
    items = []
    for paper in response.json().get("data", []):
        pdf_url = (paper.get("openAccessPdf") or {}).get("url")
        items.append({
            "title": paper.get("title"), "abstract": paper.get("abstract"),
            "authors": ", ".join(a.get("name", "") for a in (paper.get("authors") or [])[:10]),
            "year": paper.get("year"), "url": pdf_url or paper.get("url"),
            "citations": paper.get("citationCount") or 0
        })
    return items

def _search_openalex(query, limit=50):
    params = {"search": query, "per-page": min(limit, 50),
              "select": "id,doi,title,publication_year,authorships,abstract_inverted_index,cited_by_count,primary_location,open_access"}
    mailto = os.getenv("OPENALEX_MAILTO", "").strip()
    if mailto:
        params["mailto"] = mailto
    response = requests.get("https://api.openalex.org/works", params=params, timeout=20,
                            headers={"User-Agent": "NEXORITHM/1.0"})
    response.raise_for_status()
    items = []
    for paper in response.json().get("results", []):
        inverted = paper.get("abstract_inverted_index") or {}
        words = []
        for word, positions in inverted.items():
            for position in positions:
                words.append((position, word))
        abstract = " ".join(word for _, word in sorted(words))
        authors = ", ".join((a.get("author") or {}).get("display_name", "")
                             for a in (paper.get("authorships") or [])[:10])
        location = paper.get("primary_location") or {}
        source = location.get("landing_page_url") or paper.get("doi") or paper.get("id")
        oa = paper.get("open_access") or {}
        pdf_url = oa.get("oa_url") or (location.get("pdf_url") if location else None)
        items.append({"title": paper.get("title"), "abstract": abstract, "authors": authors,
                      "year": paper.get("publication_year"), "url": pdf_url or source,
                      "citations": paper.get("cited_by_count") or 0})
    return items

def _search_crossref(query, limit=50):
    params = {"query": query, "rows": min(limit, 50), "select": "title,author,abstract,published,created,URL,DOI,is-referenced-by-count"}
    mailto = os.getenv("CROSSREF_MAILTO", "").strip()
    if mailto:
        params["mailto"] = mailto
    response = requests.get("https://api.crossref.org/works", params=params, timeout=20,
                            headers={"User-Agent": "NEXORITHM/1.0 (academic discovery)"})
    response.raise_for_status()
    items = []
    for paper in response.json().get("message", {}).get("items", []):
        authors = ", ".join(" ".join(x for x in [a.get("given"), a.get("family")] if x)
                             for a in (paper.get("author") or [])[:10])
        date_parts = ((paper.get("published") or {}).get("date-parts") or
                      (paper.get("created") or {}).get("date-parts") or [[None]])
        year = date_parts[0][0] if date_parts and date_parts[0] else None
        items.append({"title": (paper.get("title") or [""])[0],
                      "abstract": _clean_text(paper.get("abstract")), "authors": authors,
                      "year": year, "url": paper.get("URL") or ("https://doi.org/" + paper["DOI"] if paper.get("DOI") else ""),
                      "citations": paper.get("is-referenced-by-count") or 0})
    return items

def academic_paper_search(query):
    """Try academic indexes in order; fall back on rate limits and outages."""
    providers = [("OpenAlex", _search_openalex),
                 ("Crossref", _search_crossref), ("Semantic Scholar", _search_semantic_scholar)]
    failures = []
    for name, search_fn in providers:
        try:
            papers = search_fn(query)
            papers = [p for p in papers if (p.get("title") or "").strip()]
            if papers:
                return papers, name, failures
            failures.append(f"{name}: no results")
        except requests.RequestException as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            if status == 429:
                reason = "rate limited (429)"
            elif status == 503:
                reason = "temporarily unavailable (503)"
            elif isinstance(exc, requests.Timeout):
                reason = "request timed out"
            else:
                reason = str(exc)[:180]
            failures.append(f"{name}: {reason}")
        except (ValueError, KeyError, TypeError) as exc:
            failures.append(f"{name}: invalid response ({str(exc)[:120]})")
    raise RuntimeError("All academic search providers failed. " + "; ".join(failures))

def save_result(title, section, content):
    item = Research(user_id=session["user_id"], title=title[:240], section=section, content=content)
    db.session.add(item)
    db.session.commit()
    return item

@app.route("/")
def home():
    return redirect(url_for("dashboard" if session.get("user_id") else "login"))

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if len(username) < 2 or "@" not in email or len(password) < 8:
            flash("Enter a valid name/email and a password of at least 8 characters.", "error")
        elif User.query.filter((User.email == email) | (User.username == username)).first():
            flash("Username or email is already registered.", "error")
        else:
            user = User(username=username, email=email, password=generate_password_hash(password))
            db.session.add(user); db.session.commit()
            session.clear(); session["user_id"] = user.id; session["username"] = user.username
            return redirect(url_for("dashboard"))
    return render_template("auth.html", mode="register")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password, request.form.get("password", "")):
            session.clear(); session["user_id"] = user.id; session["username"] = user.username
            return redirect(url_for("dashboard"))
        flash("Incorrect email or password.", "error")
    return render_template("auth.html", mode="login")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/dashboard")
@login_required
def dashboard():
    papers = Paper.query.filter_by(user_id=session["user_id"]).order_by(Paper.created_at.desc()).all()
    count = Research.query.filter_by(user_id=session["user_id"]).count()
    return render_template("dashboard.html", papers=papers, count=count)

@app.route("/upload", methods=["POST"])
@login_required
def upload():
    incoming = [f for f in request.files.getlist("papers") if f and f.filename]
    if not incoming:
        flash("Select one or more PDF files.", "error")
        return redirect(url_for("dashboard"))
    added, errors = 0, []
    for file in incoming:
        name = secure_filename(file.filename)
        if not name.lower().endswith(".pdf"):
            errors.append(f"{name}: not a PDF")
            continue
        disk_name = uuid.uuid4().hex + "_" + name
        path = os.path.join(app.config["UPLOAD_FOLDER"], disk_name)
        file.save(path)
        try:
            pdf = fitz.open(path)
            extracted = "\n".join(page.get_text() for page in pdf).strip()
            pdf.close()
            if not extracted:
                errors.append(f"{name}: no selectable text; scanned PDFs need OCR")
                os.remove(path)
                continue
            db.session.add(Paper(user_id=session["user_id"], filename=name, extracted_text=extracted[:120000]))
            added += 1
        except Exception:
            errors.append(f"{name}: PDF could not be read")
            if os.path.exists(path): os.remove(path)
    db.session.commit()
    if added: flash(f"{added} PDF paper(s) added to your library.", "success")
    if errors: flash(" | ".join(errors[:6]), "error")
    return redirect(url_for("research_agent" if request.form.get("return_to_agent") else "dashboard"))

@app.route("/search-papers", methods=["GET", "POST"])
@login_required
def search_papers():
    results, query, batch_id = [], "", None
    if request.method == "POST":
        query = request.form.get("topic", "").strip()
        if len(query) < 2:
            flash("Enter a topic or research question.", "error")
        else:
            try:
                papers, provider, provider_warnings = academic_paper_search(query)
                batch_id = uuid.uuid4().hex
                for p in papers:
                    title = (p.get("title") or "").strip()
                    if not title:
                        continue
                    db.session.add(SearchPaper(
                        user_id=session["user_id"], batch_id=batch_id, title=title[:500],
                        abstract=(p.get("abstract") or "")[:30000],
                        authors=(p.get("authors") or "")[:1000],
                        year=str(p.get("year") or ""), url=(p.get("url") or "")[:1000],
                        citations=int(p.get("citations") or 0)
                    ))
                db.session.commit()
                results = SearchPaper.query.filter_by(user_id=session["user_id"], batch_id=batch_id).order_by(SearchPaper.citations.desc()).all()
                results.sort(key=lambda p: engine.rank(query, p.title, p.abstract, p.citations), reverse=True)
                if provider != "Semantic Scholar":
                    flash(f"Semantic Scholar unavailable; results loaded from {provider}.", "success")
                if provider_warnings:
                    app.logger.warning("Academic search fallback details: %s", "; ".join(provider_warnings))
                if not results:
                    flash("No papers found. Try broader keywords.", "error")
            except Exception as e:
                db.session.rollback()
                app.logger.exception("Academic paper search failed")
                flash("Paper search failed: " + str(e), "error")
    return render_template("search.html", results=results, query=query, batch_id=batch_id)

@app.route("/analyze-search", methods=["POST"])
@login_required
def analyze_search():
    ids = request.form.getlist("paper_ids")
    selected = SearchPaper.query.filter(SearchPaper.user_id == session["user_id"], SearchPaper.id.in_(ids)).all() if ids else []
    if not selected:
        flash("Select at least one result to analyze.", "error")
        return redirect(url_for("search_papers"))
    sources = []
    for p in selected:
        sources.append(f"TITLE: {p.title}\nAUTHORS: {p.authors}\nYEAR: {p.year}\nURL: {p.url}\nABSTRACT: {p.abstract or 'Abstract unavailable'}")
    prompt = """You are NEXORITHM, an academic research assistant. Analyze EVERY selected search result together.
Return: (1) topic overview, (2) individual paper summaries, (3) comparison of methods/data/findings/limitations, (4) common themes and disagreements, (5) potential research gaps, (6) future directions, (7) limitations of available evidence.
IMPORTANT: These search records may contain only metadata and abstracts. Never claim to have read full texts if only abstracts are supplied. Do not invent facts or citations. Reference only supplied title/year/URL.
\n\n""" + "\n\n".join(sources)
    try:
        item = save_result(f"Topic analysis – {len(selected)} papers", "literature", gemini_text(prompt))
        return redirect(url_for("history_detail", item_id=item.id))
    except Exception as e:
        flash(str(e), "error")
        return redirect(url_for("search_papers"))

MODULES = {
    "analysis": ("Research Paper Analyzer", "Analyze objective, methodology, dataset, findings, limitations and conclusion."),
    "literature": ("Literature Review & Comparison", "Prepare a structured literature review and compare each paper's objective, methods, dataset, results and limitations."),
    "gaps": ("Research Gap Detection", "Identify potential research gaps, show the paper evidence supporting each, and suggest ways to investigate them."),
    "hypothesis": ("Hypothesis Generator", "Generate testable hypotheses with rationale, variables, assumptions and measurable outcomes."),
    "experiments": ("Experiment Planner", "Create a structured experiment plan with research question, procedure, evaluation metrics, risks and timeline.")
}

@app.route("/section/<section>", methods=["GET", "POST"])
@login_required
def section(section):
    if section not in MODULES: return redirect(url_for("dashboard"))
    title, instruction = MODULES[section]
    papers = Paper.query.filter_by(user_id=session["user_id"]).order_by(Paper.created_at.desc()).all()
    result = None
    if request.method == "POST":
        ids = request.form.getlist("paper_ids")
        chosen = [p for p in papers if str(p.id) in ids]
        if not chosen:
            flash("Select at least one uploaded paper.", "error")
        else:
            source = "\n\n".join(f"FILE: {p.filename}\n{p.extracted_text[:18000]}" for p in chosen)
            prompt = f"""You are NEXORITHM, a careful academic assistant.
{instruction}
Use only supplied paper content for paper-specific claims. Clearly mark inference and uncertainty. Never fabricate citations, authors, datasets or results. Mention source filenames.
USER REQUEST: {request.form.get('question','') or 'Provide a detailed structured output.'}
PAPERS:\n{source}"""
            try:
                result = gemini_text(prompt)
                save_result(title, section, result)
            except Exception as e: flash(str(e), "error")
    return render_template("section.html", title=title, section=section, papers=papers, result=result)

@app.route("/chatbot", methods=["GET", "POST"])
@login_required
def chatbot():
    answer = None
    if request.method == "POST":
        msg = request.form.get("message", "").strip()
        if msg:
            try:
                answer = gemini_text("You are NEXORITHM AI, a helpful academic research chatbot. Explain clearly, state uncertainty, and never invent references.\nUser: " + msg)
            except Exception as e: flash(str(e), "error")
    return render_template("chatbot.html", answer=answer)

@app.route("/research-chat", methods=["GET", "POST"])
@login_required
def research_chat():
    papers = Paper.query.filter_by(user_id=session["user_id"]).order_by(Paper.created_at.desc()).all()
    searches = SearchPaper.query.filter_by(user_id=session["user_id"]).order_by(SearchPaper.id.desc()).limit(100).all()
    answer = None
    if request.method == "POST":
        question = request.form.get("question", "").strip()[:4000]
        selected = request.form.getlist("sources")[:12]
        sources = []
        for value in selected:
            kind, _, ident = value.partition(":")
            if not ident.isdigit():
                continue
            if kind == "P":
                item = Paper.query.filter_by(id=int(ident), user_id=session["user_id"]).first()
                if item:
                    sources.append((item.filename, item.extracted_text[:18000]))
            elif kind == "S":
                item = SearchPaper.query.filter_by(id=int(ident), user_id=session["user_id"]).first()
                if item and item.abstract:
                    sources.append((item.title, item.abstract[:12000]))
        if len(question) < 3:
            flash("Enter a research question.", "error")
        elif not sources:
            flash("Select at least one PDF or search result so answers can be grounded in your sources.", "error")
        else:
            context = "\n\n".join(f"SOURCE [{name}]\n{text}" for name, text in sources)
            prompt = ("You are NEXORITHM's source-grounded research assistant. Answer only from the provided source excerpts. "
                      "Cite every source-based paragraph using its exact filename or paper title in square brackets. "
                      "If the sources do not contain the answer, say so. Do not invent page numbers, quotations, references, or facts. "
                      "Distinguish a cautious inference from an explicit source statement.\n\nQUESTION: " + question + "\n\nSOURCES:\n" + context)
            try:
                answer = gemini_text(prompt)
                save_result("Research chat: " + question[:150], "research_chat", answer)
            except Exception as exc:
                flash("Research chat failed: " + str(exc), "error")
    return render_template("research_chat.html", papers=papers, searches=searches, answer=answer)

@app.route("/compare-papers", methods=["GET", "POST"])
@login_required
def compare_papers():
    papers = Paper.query.filter_by(user_id=session["user_id"]).order_by(Paper.created_at.desc()).all()
    searches = SearchPaper.query.filter_by(user_id=session["user_id"]).order_by(SearchPaper.id.desc()).limit(100).all()
    result = None
    if request.method == "POST":
        selected = request.form.getlist("sources")[:8]
        sources = []
        for value in selected:
            kind, _, ident = value.partition(":")
            if not ident.isdigit():
                continue
            if kind == "P":
                item = Paper.query.filter_by(id=int(ident), user_id=session["user_id"]).first()
                if item:
                    sources.append((item.filename, item.extracted_text[:16000]))
            elif kind == "S":
                item = SearchPaper.query.filter_by(id=int(ident), user_id=session["user_id"]).first()
                if item:
                    sources.append((item.title, "Authors: " + (item.authors or "Not listed") + "\nYear: " + (item.year or "Not listed") + "\nAbstract: " + (item.abstract or "Unavailable")))
        if len(sources) < 2:
            flash("Select at least two sources to compare.", "error")
        else:
            context = "\n\n".join(f"SOURCE {i+1}: {name}\n{text}" for i, (name, text) in enumerate(sources))
            prompt = ("Compare the supplied academic sources in a structured table-like report. Cover research objective, "
                      "methodology, dataset/sample, assumptions, evaluation metrics, findings, limitations, and where "
                      "results agree or differ. For every claim identify the exact source title/filename. Mark unavailable "
                      "details as 'Not reported in supplied text'. Do not infer that different results are contradictions "
                      "unless settings and methods are comparable. End with a concise synthesis and evidence limitations.\n\n" + context)
            try:
                result = gemini_text(prompt)
                save_result("Comparison of " + str(len(sources)) + " research sources", "comparison", result)
            except Exception as exc:
                flash("Comparison failed: " + str(exc), "error")
    return render_template("compare_papers.html", papers=papers, searches=searches, result=result)

@app.route("/verify-citations", methods=["GET", "POST"])
@login_required
def verify_citations():
    checked = []
    if request.method == "POST":
        raw = request.form.get("references", "")
        entries = [line.strip() for line in raw.splitlines() if line.strip()][:20]
        for entry in entries:
            try:
                response = requests.get("https://api.crossref.org/works", params={"query.bibliographic": entry, "rows": 1}, timeout=18,
                                        headers={"User-Agent": "NEXORITHM/1.0 (citation metadata verification)"})
                response.raise_for_status()
                items = response.json().get("message", {}).get("items", [])
                if not items:
                    checked.append({"input": entry, "status": "No metadata match", "title": "", "doi": "", "year": "", "url": ""})
                    continue
                item = items[0]
                title = (item.get("title") or [""])[0]
                doi = item.get("DOI", "")
                date = item.get("published-print") or item.get("published-online") or item.get("created") or {}
                parts = (date.get("date-parts") or [[""]])[0]
                year = str(parts[0]) if parts else ""
                score = float(item.get("score") or 0)
                checked.append({"input": entry, "status": "Possible metadata match" if score >= 20 else "Weak metadata match — review manually",
                                "title": title, "doi": doi, "year": year,
                                "url": ("https://doi.org/" + doi) if doi else item.get("URL", "")})
            except Exception as exc:
                checked.append({"input": entry, "status": "Could not verify (provider/network error)", "title": "", "doi": "", "year": "", "url": ""})
    return render_template("verify_citations.html", checked=checked)

@app.route("/history")
@login_required
def history():
    items = Research.query.filter_by(user_id=session["user_id"]).order_by(Research.created_at.desc()).all()
    return render_template("history.html", items=items)

@app.route("/history/<int:item_id>")
@login_required
def history_detail(item_id):
    item = Research.query.filter_by(id=item_id, user_id=session["user_id"]).first_or_404()
    return render_template("detail.html", item=item)

@app.route("/report/<int:item_id>/<fmt>")
@login_required
def report(item_id, fmt):
    item = Research.query.filter_by(id=item_id, user_id=session["user_id"]).first_or_404()
    filename = secure_filename(item.title) or "research-report"
    if fmt == "docx":
        doc = Document()
        doc.add_heading("NEXORITHM Research Report", 0)
        doc.add_heading(item.title, level=1)
        doc.add_paragraph(f"Module: {item.section.title()} | Created: {item.created_at.strftime('%d %b %Y')}")
        for line in item.content.splitlines():
            if line.strip(): doc.add_paragraph(line)
        out = BytesIO(); doc.save(out); out.seek(0)
        return send_file(out, as_attachment=True, download_name=filename+".docx",
                         mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    if fmt == "pdf":
        out = BytesIO(); styles = getSampleStyleSheet()
        body = ParagraphStyle("NBody", parent=styles["BodyText"], leading=14, spaceAfter=7)
        story = [Paragraph("NEXORITHM Research Report", styles["Title"]), Spacer(1, 12),
                 Paragraph(item.title, styles["Heading1"]),
                 Paragraph(f"Module: {item.section.title()} | {item.created_at.strftime('%d %b %Y')}", body), Spacer(1, 10)]
        for line in item.content.splitlines():
            if line.strip():
                safe = line.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                story.append(Paragraph(safe, body))
        SimpleDocTemplate(out, pagesize=A4, rightMargin=.65*inch, leftMargin=.65*inch).build(story)
        out.seek(0)
        return send_file(out, as_attachment=True, download_name=filename+".pdf", mimetype="application/pdf")
    return "Unsupported format", 400

@app.route("/research-agent", methods=["GET", "POST"])
@login_required
def research_agent():
    if request.method == "POST":
        topic = request.form.get("topic", "").strip()[:240]
        if len(topic) < 2:
            flash("Enter a research topic.", "error")
            return render_template("agent.html", topic=topic, papers=Paper.query.filter_by(user_id=session["user_id"]).all())
        key = os.getenv("GEMINI_API_KEY", "").strip()
        if not key or key.startswith(("PASTE_", "your_", "YOUR_")):
            flash("Set your real GEMINI_API_KEY in the .env file beside app.py and restart the server.", "error")
            return render_template("agent.html", topic=topic, papers=Paper.query.filter_by(user_id=session["user_id"]).all())
        try:
            papers, provider, warnings = academic_paper_search(topic)
            papers = sorted(papers, key=lambda p: engine.rank(topic, p.get("title", ""), p.get("abstract", ""), int(p.get("citations") or 0)), reverse=True)
            sources = []
            seen = set()
            for pid in request.form.getlist("papers")[:10]:
                if not pid.isdigit(): continue
                p = Paper.query.filter_by(id=int(pid), user_id=session["user_id"]).first()
                if p and p.filename.casefold() not in seen:
                    seen.add(p.filename.casefold())
                    sources.append(dict(id="S"+str(len(sources)+1), title=p.filename, text=p.extracted_text, url="", authors="", year="", scope="Uploaded PDF text (sampled)"))
            for p in papers:
                if len(sources) >= 10: break
                title = (p.get("title") or "").strip()
                text = (p.get("abstract") or "").strip()
                if not title or not text or title.casefold() in seen:
                    continue
                seen.add(title.casefold())
                sources.append(dict(id="S"+str(len(sources)+1), title=title, text=text,
                    url=p.get("url") or "", authors=p.get("authors") or "", year=str(p.get("year") or ""), scope="Abstract only"))
                if len(sources) >= 10: break
            if not sources:
                flash("No papers with usable abstracts found. Try a broader topic.", "error")
                return render_template("agent.html", topic=topic, papers=Paper.query.filter_by(user_id=session["user_id"]).all())
            report = engine.build(topic, sources, gemini_text)
            report["warnings"] += ["Search provider: " + provider + ". Online papers use abstracts; uploaded PDFs use sampled text. Verify against full papers."]
            if not report["evidence"]:
                flash("No evidence extracted. Check Gemini configuration and try again.", "error")
                return render_template("agent.html", topic=topic, papers=Paper.query.filter_by(user_id=session["user_id"]).all())
            item = save_result(topic, "workspace", json.dumps(report, ensure_ascii=False))
            return redirect(url_for("workspace_report", item_id=item.id))
        except Exception as exc:
            db.session.rollback()
            app.logger.error("Research agent failed: %s", type(exc).__name__)
            flash("Research failed (" + type(exc).__name__ + "). Check API configuration or try again later.", "error")
    return render_template("agent.html", topic=request.form.get("topic", ""), papers=Paper.query.filter_by(user_id=session["user_id"]).all())

@app.route("/workspace", methods=["GET", "POST"])
@login_required
def workspace():
    papers = Paper.query.filter_by(user_id=session["user_id"]).order_by(Paper.created_at.desc()).all()
    searches = SearchPaper.query.filter_by(user_id=session["user_id"]).order_by(SearchPaper.id.desc()).limit(150).all()
    if request.method == "POST":
        topic = request.form.get("topic", "").strip()[:240]
        ids = request.form.getlist("sources")
        if not topic or not ids or len(ids)>30:
            flash("Enter a topic and select 1–30 sources per synthesis run. Larger libraries can be processed in batches.", "error")
        else:
            sources=[]
            for value in dict.fromkeys(ids):
                kind, _, ident=value.partition(":")
                if not ident.isdigit(): continue
                if kind=="P":
                    p=Paper.query.filter_by(id=int(ident),user_id=session["user_id"]).first()
                    if p: sources.append(dict(title=p.filename,text=p.extracted_text,url="",authors="",year="",scope="Uploaded PDF text (up to 120,000 characters)"))
                elif kind=="S":
                    p=SearchPaper.query.filter_by(id=int(ident),user_id=session["user_id"]).first()
                    if p and p.abstract: sources.append(dict(title=p.title,text=p.abstract,url=p.url,authors=p.authors,year=p.year,scope="Abstract only"))
            for i, source in enumerate(sources): source["id"]="S"+str(i+1)
            try:
                if not os.getenv("GEMINI_API_KEY", "").strip():
                    raise RuntimeError("Set GEMINI_API_KEY in .env and restart the app.")
                report=engine.build(topic,sources,gemini_text)
                if not report["evidence"]:
                    flash("No quoted evidence extracted. Check API key and source text.", "error")
                else:
                    item=save_result(topic,"workspace",json.dumps(report,ensure_ascii=False))
                    return redirect(url_for("workspace_report", item_id=item.id))
            except Exception as e:
                flash("Analysis failed: "+str(e), "error")
    return render_template("workspace.html", papers=papers, searches=searches)

@app.route("/workspace/report/<int:item_id>")
@login_required
def workspace_report(item_id):
    item=Research.query.filter_by(id=item_id,user_id=session["user_id"],section="workspace").first_or_404()
    data=json.loads(item.content)
    return render_template("workspace_report.html", report=data, item=item, sections=REPORT_SECTIONS)

REPORT_SECTIONS = [("landscape","Research landscape"),("methodology","Existing methodologies"),
    ("comparisons","Comparative findings"),("contradictions","Possible contradictions"),
    ("gaps","Candidate research gaps"),("hypotheses","Testable hypotheses"),
    ("experiments","Suggested experiments"),("graph","Knowledge graph"),("references","References")]

@app.route("/workspace/report/<int:item_id>/<section_key>")
@login_required
def workspace_section(item_id, section_key):
    item=Research.query.filter_by(id=item_id,user_id=session["user_id"],section="workspace").first_or_404()
    labels=dict(REPORT_SECTIONS)
    if section_key not in labels:
        from flask import abort
        abort(404)
    return render_template("workspace_section.html", report=json.loads(item.content), item=item,
        sections=REPORT_SECTIONS, key=section_key, label=labels[section_key])

@app.route("/workspace/export/<int:item_id>/<fmt>")
@login_required
def workspace_export(item_id, fmt):
    item=Research.query.filter_by(id=item_id,user_id=session["user_id"],section="workspace").first_or_404()
    data=json.loads(item.content)
    content=engine.markdown(data)
    filename=secure_filename(item.title) or "nexorithm-complete-report"
    if fmt == "docx":
        doc=Document(); doc.add_heading("NEXORITHM — Complete Research Report",0)
        for line in content.splitlines():
            line=line.strip()
            if not line: continue
            if line.startswith("# "): doc.add_heading(line[2:],level=1)
            elif line.startswith("## "): doc.add_heading(line[3:],level=2)
            elif line.startswith("### "): doc.add_heading(line[4:],level=3)
            elif line.startswith("- "): doc.add_paragraph(line[2:],style="List Bullet")
            else: doc.add_paragraph(line)
        out=BytesIO(); doc.save(out); out.seek(0)
        return send_file(out,as_attachment=True,download_name=filename+".docx",mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    if fmt == "pdf":
        out=BytesIO(); styles=getSampleStyleSheet()
        body=ParagraphStyle("ReportBody",parent=styles["BodyText"],leading=14,spaceAfter=6)
        story=[Paragraph("NEXORITHM — Complete Research Report",styles["Title"]),Spacer(1,12)]
        for line in content.splitlines():
            line=line.strip()
            if not line: story.append(Spacer(1,5)); continue
            safe=line.replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")
            if line.startswith("### "): story.append(Paragraph(safe[4:],styles["Heading3"]))
            elif line.startswith("## "): story.append(Paragraph(safe[3:],styles["Heading2"]))
            elif line.startswith("# "): story.append(Paragraph(safe[2:],styles["Heading1"]))
            else: story.append(Paragraph(safe[2:] if line.startswith("- ") else safe,body))
        SimpleDocTemplate(out,pagesize=A4,rightMargin=.6*inch,leftMargin=.6*inch,topMargin=.6*inch,bottomMargin=.6*inch).build(story)
        out.seek(0)
        return send_file(out,as_attachment=True,download_name=filename+".pdf",mimetype="application/pdf")
    return "Unsupported format",400

with app.app_context():
    db.create_all()

if __name__ == "__main__":
    app.run(debug=os.getenv("FLASK_DEBUG", "false").lower() == "true")
