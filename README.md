# Biometric Attendance: An Agentic AI Assistant

An assistant that turns a passive biometric attendance system into a proactive one. It answers student attendance questions in plain language, grounds answers in the college attendance policy (RAG), detects irregularities, sends early alerts, and keeps an audit trail for every action.
Live demo: https://anantanya1423.github.io/biometric-attendance-agent/

> **Status:** working prototype on **synthetic data**. Experimental evaluation is planned and not yet done.

## Screenshots

| Student query with policy | Staff anomaly detection |
|---|---|
| ![](docs/screenshots/1_student_query_with_policy.png) | ![](docs/screenshots/3_staff_anomaly_detection.png) |
| **Dispute resolved** | **Audit trail** |
| ![](docs/screenshots/6_dispute_resolved.png) | ![](docs/screenshots/8_audit_trail.png) |

More in [`docs/screenshots`](docs/screenshots).

## Features

- **Query Agent**: attendance %, how many classes a student can still miss, or how many they need to recover, plus the relevant policy text.
- **Anomaly Detector**: missing punch-outs, suspected proxy punching, biometric device failures.
- **Notifier Agent**: warning within 5% of the minimum, alert below 75% (email/SMS queued in an outbox).
- **Coordinator**: routes each request to the right agent and enforces roles (student / staff / admin).
- **Safety and transparency**: anonymised student IDs, role-based access, audit log, and administrator approval for any permanent change.

## Architecture

```mermaid
flowchart LR
  U[Student / Staff / Admin] --> I[Interface]
  I --> C[Coordinator]
  C --> Q[Query Agent]
  C --> A[Anomaly Detector]
  C --> N[Notifier Agent]
  Q --> R[(Policy docs - RAG)]
  Q --> D[(SQLite)]
  A --> D
  N --> D
  C --> L[(Audit log)]
```

## Repository layout

```
backend/   Python prototype (standard library only) + optional FastAPI layer
docs/      Web demo (index.html), screenshots, presentation script, expected outcomes
tests/     Unit tests for the agents
```

## Quick start

**Backend (CLI)**
```bash
cd backend
python attendance_agent.py        # log in as: student S005 | staff T1 | admin A1
```

**Backend (API, optional)**
```bash
pip install fastapi uvicorn
cd backend && uvicorn api:app --reload      # POST /ask {"role","user_id","text"}
```

**LLM-phrased answers (optional):** `pip install anthropic` and set `ANTHROPIC_API_KEY`. Without a key the assistant uses template answers.

**Tests**
```bash
python -m unittest discover -s tests -v
```

**Web demo:** open `docs/index.html` in a browser. Everything runs client-side with synthetic data. To host it, enable GitHub Pages (Settings, Pages, branch `main`, folder `/docs`).

## Try these commands

| Role | Example |
|---|---|
| Student | `What is my attendance?`, `Which days was I absent?`, `dispute <date> <reason>` (web demo) |
| Staff | `Run anomaly scan`, `Send alerts`, `request change S012 <date> present device failure` |
| Admin | `approve 1`, `reject 1` (web demo) |

## Known limitations

- Synthetic data only; no real biometric device integration.
- Login is simulated; add real authentication before any real use.
- Anomaly rules are simple heuristics and will produce false positives on real data.
- Retrieval is TF-IDF. The plan is to move to embeddings (FAISS/Chroma) with LangChain.
- The **student dispute and reject workflow and Impact tab are in the web demo only**; the Python backend has change requests with admin approval but not yet disputes or reject.
- Email and SMS are written to an outbox table; no real delivery.

## Roadmap

- [ ] Port dispute/reject workflow to the backend
- [ ] Connect the web UI to the FastAPI backend
- [ ] Embeddings-based RAG
- [ ] Evaluation on the planned seven metrics (accuracy, response time, workload reduction, ...)
- [ ] Real email/SMS and authentication

## Documentation

- [Presentation script](docs/presentation_script.md)
- [Expected outcomes and how to measure them](docs/expected_outcomes.md)

## License

MIT (see `LICENSE`). Replace `<YOUR NAME>` in the license file.
