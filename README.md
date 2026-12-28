# NEXORITHM — Complete Research Workspace

Flask + SQLite research assistant. Includes paper search, multi-PDF upload, evidence-grounded synthesis, an automatically generated knowledge graph, saved report history, and unified PDF/DOCX exports.

## Windows setup
1. Install Python 3.10+ (64-bit).
2. Extract this ZIP.
3. Double-click `START_WINDOWS.bat`.
4. Open `.env` and add your Google Gemini API key (`GEMINI_API_KEY`). The default model is `gemini-3.5-flash-lite`; change `GEMINI_MODEL` if your API account uses a different supported model.
5. Restart the app and open http://127.0.0.1:5000.

Manual setup:
```bat
py -3.10 -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
copy .env.example .env
python app.py
```
Register an account, search papers and/or upload PDFs, then open **Autonomous Research**. Select up to 30 sources in one run. Larger collections should be handled in batches because provider context, request-size and rate limits are finite.

## Complete report
A successful workspace synthesis is saved in History. The report contains research landscape, comparative findings, possible contradictions, candidate research gaps, testable hypotheses, suggested experiments, quote-checked evidence, references, and a Knowledge Graph. Download the same report as one complete PDF or one complete DOCX. Both export formats are generated from the same report content.

## Knowledge Graph
Graph nodes include papers, authors, extracted methodologies, datasets, assumptions, findings, limitations, candidate gaps, hypotheses and experiments. Edges represent source/author/evidence relationships. Each extracted fact is retained only when its quote can be found in the supplied text. This quote check confirms presence, not that the claim is interpreted correctly. The graph is an evidence/provenance map, not a causal graph.

## Reliability and limits
- Gemini requests retry transient 429/503/high-demand failures with exponential delays (up to four attempts).
- Search providers may rate-limit or become unavailable; results depend on external services and network access.
- Search records may contain abstracts only. The app labels this scope and must not be treated as full-text analysis.
- Uploaded PDFs use selectable text extraction. Scanned/image-only PDFs need OCR; OCR is not bundled in this version.
- PDF extraction and AI context are bounded. Long papers are sampled from beginning, middle and end; this can miss relevant passages.
- No finite service can process unlimited papers in one request. Use batches; Gemini quotas, context size, machine resources and upload limits apply.
- Research gaps are candidates, not proof of novelty. References are based on source metadata and are not independently validated against every publisher. Human academic review is required.
- Keep `.env` private. Never upload API keys. This local development project is not hardened for public deployment; add CSRF protection, HTTPS, rate limiting, backups and security review before hosting publicly.

## Offline tests
```bat
python -m unittest -v
python -m py_compile app.py research_engine.py
```

## Academic paper search providers

Paper discovery now tries providers in this order: Semantic Scholar, OpenAlex, then Crossref. If a provider is rate-limited (429), unavailable (503), times out, or returns no usable records, the app automatically tries the next provider. If a fallback provider supplies results, the search page displays which provider was used. If all providers fail, the error lists the provider-level reasons.

Optional polite-contact settings can be added to `.env`:

```env
OPENALEX_MAILTO=your-contact-email@example.com
CROSSREF_MAILTO=your-contact-email@example.com
```

These are optional; no API keys are required for the default OpenAlex and Crossref public endpoints. Search results are bibliographic records and may contain abstracts only; a listed URL does not guarantee that a full-text PDF is openly available.


## Academic search fallback (429 fix)

Paper discovery tries OpenAlex first, then Crossref, then Semantic Scholar. If one provider is rate-limited or unavailable, the app moves to the next provider. If all providers fail (for example, DNS/internet access is blocked), the search page displays provider-specific failure details and the Flask terminal logs the traceback. No application can guarantee live search when all external providers are unreachable.

IMPORTANT: Extract this ZIP into a NEW folder named `NEXORITHM_FIX_429` and run `python app.py` from that folder. Do not run an older extracted `NEXORITHM` folder or keep an older Flask process open.


## Added modules (NEXORITHM PS13 extension)

The existing application has been extended with three additional modules:

- **Chat with Papers** (`/research-chat`): choose uploaded PDF text and/or academic search abstracts and ask source-grounded questions. Answers are prompted to cite source filenames/titles.
- **Smart Paper Comparison** (`/compare-papers`): compare two or more selected sources across objectives, methods, datasets, assumptions, metrics, findings and limitations.
- **Citation Metadata Check** (`/verify-citations`): submit references (one per line) and look for possible metadata matches in Crossref. A match is not a guarantee that the citation is fully correct or that the paper supports a claim.

These additions reuse the existing login, database, Gemini configuration and visual theme. No existing database tables are removed or renamed. The new modules use the already-required `requests` dependency.
