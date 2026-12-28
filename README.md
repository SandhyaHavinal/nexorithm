# NEXORITHM – Autonomous Research Agent

An AI-powered research assistant designed to simplify academic literature reviews, analyze research papers, identify research gaps, and generate evidence-backed hypotheses.

## Overview

Conducting academic research involves reading multiple research papers, comparing methodologies, understanding findings, and identifying unexplored areas. These tasks can be time-consuming and difficult to manage manually.

**NEXORITHM** aims to streamline this process through an integrated research workspace. It helps users discover relevant academic literature, analyze uploaded papers, compare studies, verify citation details, and generate research insights.

## Key Features

- **Academic Paper Search:** Discover relevant research papers using academic sources.
- **PDF Upload and Analysis:** Upload research papers and extract their text for analysis.
- **AI Research Assistant:** Interact with research papers through an AI-powered interface.
- **Paper Comparison:** Compare multiple studies based on their methodologies, findings, and limitations.
- **Citation Verification:** Check citation metadata and verify whether references can be identified.
- **Research Gap Identification:** Explore limitations and potential gaps in existing research.
- **Hypothesis Generation:** Generate potential research hypotheses based on analyzed literature.
- **Knowledge Graph:** Explore relationships between research papers and concepts.
- **Research Reports:** Organize and export research findings.

## Technology Stack

| Component | Technology |
|---|---|
| Backend | Python, Flask |
| Frontend | HTML, CSS, JavaScript |
| Database | SQLite |
| AI Integration | Google Gemini API |
| Academic Search | OpenAlex, Crossref, Semantic Scholar |
| PDF Processing | PyMuPDF |
| Graph Visualization | JavaScript |
| Report Generation | ReportLab, python-docx |

## Project Structure

```text
NEXORITHM/
│
├── app.py
├── research_engine.py
├── test_engine.py
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
├── START_WINDOWS.bat
│
├── static/
│   ├── app.js
│   ├── graph.js
│   └── style.css
│
└── templates/
    ├── agent.html
    ├── auth.html
    ├── base.html
    ├── chatbot.html
    ├── compare_papers.html
    ├── dashboard.html
    ├── detail.html
    ├── history.html
    ├── research_chat.html
    ├── search.html
    ├── section.html
    ├── verify_citations.html
    ├── workspace.html
    ├── workspace_report.html
    └── workspace_section.html
```

## Installation and Setup

### 1. Clone the Repository

```bash
git clone https://github.com/YOUR_USERNAME/NEXORITHM.git
cd NEXORITHM
```

### 2. Create a Virtual Environment

```bash
python -m venv .venv
```

### 3. Activate the Virtual Environment

**Windows:**

```bash
.venv\Scripts\activate
```

### 4. Install Dependencies

```bash
pip install -r requirements.txt
```

### 5. Configure Environment Variables

Create a `.env` file in the project's root directory and add your Gemini API key:

```env
GEMINI_API_KEY=your_actual_gemini_api_key
```

Get an API key from [Google AI Studio](https://aistudio.google.com/).

**Important:** Never upload your `.env` file or expose your API key publicly.

### 6. Run the Application

```bash
python app.py
```

Open the following URL in your browser:

```text
http://127.0.0.1:5000
```

## How It Works

1. Start the application and access the research dashboard.
2. Search for academic papers or upload research PDFs.
3. Analyze the selected papers using the research assistant.
4. Compare research methodologies, findings, and limitations.
5. Verify citation information.
6. Identify potential research gaps.
7. Generate research hypotheses based on the available literature.
8. Organize the results into research reports.

## Configuration

The project uses environment variables for API configuration.

| Variable | Description |
|---|---|
| `GEMINI_API_KEY` | API key for Google Gemini integration |

Keep credentials private and use `.env.example` as a template for other developers.

## Testing

Run the available test file using:

```bash
python test_engine.py
```

## Limitations

- AI-generated research insights may require manual academic verification.
- Citation metadata availability depends on external academic services.
- Search results depend on the coverage and availability of external APIs.
- Generated hypotheses are suggestions and should be evaluated through further research.
- Citation metadata checks do not guarantee that a cited claim is accurately supported by its source.

## Future Enhancements

- More academic database integrations.
- Improved research paper recommendation.
- Advanced research gap detection.
- Enhanced knowledge graph visualization.
- More detailed methodology and result comparisons.
- Improved evaluation of generated hypotheses.

## Project Objective

NEXORITHM aims to make academic research more organized and accessible by bringing literature discovery, paper analysis, research gap identification, and hypothesis generation into one platform.



## License

This project is intended for educational and research purposes. Add an appropriate open-source license before permitting reuse and redistribution.
