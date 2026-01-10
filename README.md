<div align="center">

# <span style="color: #FF6B6B">X</span><span style="color: #4ECDC4">R</span><span style="color: #45B7D1">A</span><span style="color: #96CEB4">Y</span>

### Distributed Tracing for Non-Deterministic AI Pipelines

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python](https://img.shields.io/badge/Python-3.8+-blue.svg)](https://www.python.org/downloads/)
[![Flask](https://img.shields.io/badge/Flask-3.0+-green.svg)](https://flask.palletsprojects.com/)

**See the flow, not the code.** Debug AI-powered workflows with visual tracing.

</div>

---

## <span style="color: #FF6B6B">✨ What is XRay?</span>

XRay is a minimalist, powerful distributed tracing system designed for **non-deterministic AI pipelines**. Unlike traditional tracers that handle fixed-type I/O, XRay embraces the dynamic nature of AI workflows by storing everything as JSON.

**Perfect for:**
- LLM-powered applications
- Multi-step AI agents
- Dynamic decision pipelines
- Competitor/product selection workflows
- Any workflow where outputs vary

---

## <span style="color: #4ECDC4">🚀 Quick Start</span>

### Prerequisites

- Python 3.8+
- PostgreSQL 14+

### 1. Clone and Install

```bash
git clone <repo-url>
cd xray
pip install -r requirements.txt
```

### 2. Setup Database

```bash
# Create database
createdb xray

# Run schema
psql xray < db/schema.sql
```

Or using Docker:

```bash
docker run --name xray-db \
  -e POSTGRES_DB=xray \
  -e POSTGRES_USER=xray \
  -e POSTGRES_PASSWORD=xray_password \
  -p 5432:5432 \
  -d postgres:14

# Apply schema
docker exec -i xray-db psql -U xray -d xray < db/schema.sql
```

### 3. Start the Server

```bash
python example/server.py
```

Server will start on `http://localhost:8000`

### 4. Run the Example Client

```bash
python example/client.py
```

This will run through 6 different examples demonstrating all SDK features.

---

## <span style="color: #45B7D1">📚 Usage Examples</span>

### Context Manager Style

```python
import xray

xray.init(api_url="http://localhost:8000/api")

with xray.start_run("competitor_selection") as run:
    run.set_metadata({"product_id": "123"})

    with xray.step("filter_candidates") as step:
        step.log_input({"candidates": [...]})
        filtered = apply_filters(candidates)
        step.log_output({"filtered_count": len(filtered)})

        for c in filtered:
            step.accept(c.id, "Matches criteria", score=c.score)
        for c in rejected:
            step.reject(c.id, "Does not match", score=c.score)
```

### Decorator Style

```python
@xray.trace(capture_io=True)
def generate_keywords(product):
    return llm.generate(product.title)

@xray.trace(capture_io=True)
def search_products(keywords):
    return database.search(keywords)
```

### Custom Run IDs

```python
# Use external IDs to correlate with your systems
run = xray.start_run(
    "competitor_selection",
    run_id=f"req_{request_id}"
)
```

---

## <span style="color: #96CEB4">🎯 Key Features</span>

| Feature | Description |
|---------|-------------|
| <span style="color: #FF6B6B">●</span> **Batching** | Buffers logs in memory, sends in batches |
| <span style="color: #4ECDC4">●</span> **Auto Retry** | Exponential backoff on network failures |
| <span style="color: #45B7D1">●</span> **Truncation** | Auto-truncates data > 100KB (configurable) |
| <span style="color: #96CEB4">●</span> **Nested Steps** | Unlimited nesting depth |
| <span style="color: #FFEAA7">●</span> **Decisions** | Track accept/reject with reasons & scores |
| <span style="color: #DDA0DD">●</span> **Materialized Views** | Cached aggregations for fast queries |

---

## <span style="color: #FFEAA7">🔌 API Endpoints</span>

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/health` | Health check |
| `POST` | `/api/ingest/batch` | Batch ingest runs/steps/decisions |
| `GET` | `/api/runs` | List runs with filters |
| `GET` | `/api/runs/{id}` | Get run with all steps |
| `GET` | `/api/steps/{id}` | Get single step |
| `GET` | `/api/steps/{id}/decisions` | Get decisions with summary |
| `POST` | `/api/query` | Advanced filtering with operators |
| `GET` | `/api/stats` | Overall statistics |

---

## <span style="color: #DDA0DD">🏗️ Architecture</span>

For deep dive into design decisions, scaling strategy, cost analysis, and more:

### <span style="color: #FF6B6B">→ Read [ARCHITECTURE.md](ARCHITECTURE.md)</span>

Topics covered:
- Design philosophy and reasoning
- The "X Factor" - what makes XRay special
- Data models (Runs, Steps, Decisions)
- API specifications
- Scaling strategy (multi-DB sharding)
- Cost comparison (Hetzner vs AWS)
- Debugging walkthrough
- AI-generated summary

---

## <span style="color: #A8E6CF">📊 Xviz Dashboard</span>

Visualize your pipeline flows with **Xviz** - the interactive dashboard that makes debugging intuitive.

> See the actual flow of computations, data, and decisions. Track where things went wrong without parsing JSON.

Access it at the hosted URL or run locally (see DEPLOYMENT.md).

---

## <span style="color: #FF8B94">⚙️ Configuration</span>

Environment variables for the server:

```bash
DB_HOST=localhost
DB_PORT=5432
DB_NAME=xray
DB_USER=xray
DB_PASSWORD=xray_password
API_PORT=8000
DEBUG=false
```

SDK initialization options:

```python
xray.init(
    api_url="http://localhost:8000/api",
    batch_size=50,              # Items per batch
    batch_timeout_ms=5000,      # Max wait before flush
    max_retries=3,              # Retry attempts
    truncate_threshold=100000,   # Bytes before truncation
    enabled=True                 # Enable/disable tracing
)
```

---

## <span style="color: #FDCB6E">📦 Project Structure</span>

```
xray/
├── xray/
│   └── __init__.py      # SDK implementation
├── example/
│   ├── server.py        # Flask API server
│   └── client.py        # Usage examples
├── db/
│   └── schema.sql       # Database schema
├── docs/
│   ├── API_QUERY_DOCUMENTATION.md
│   └── xviz.png         # Dashboard screenshot
├── ARCHITECTURE.md      # Deep dive documentation
├── DEPLOYMENT.md        # Deployment guide
└── README.md            # This file
```

---

## <span style="color: #74B9FF">🧪 Testing</span>

```bash
# Start server in one terminal
python example/server.py

# Run examples in another
python example/client.py

# Check stats
curl http://localhost:8000/api/stats

# Query runs
curl http://localhost:8000/api/runs?name=competitor_selection
```

---

## <span style="color: #A29BFE">💡 Why This Design?</span>

**Spoiler:** Almost all implementations of this problem converge to the same architecture.

The challenge isn't tracing deterministic systems—it's handling dynamic AI pipelines where:
- Outputs vary for the same input
- Pipeline structure changes per run
- Metadata IS the trace, not just supplementary

XRay embraces this reality:
- Minimalist SDK (no magic, no surprises)
- JSON everywhere for maximum flexibility
- Developer controls what to trace
- Powerful tooling on top (Xviz dashboard)

For the full reasoning, see **[ARCHITECTURE.md](ARCHITECTURE.md)**.

---

## <span style="color: #FD79A8">📄 License</span>

MIT License - see LICENSE file for details.

---

<div align="center">

**Built for developers who need to see inside their AI pipelines**

<span style="color: #FF6B6B">●</span> <span style="color: #4ECDC4">●</span> <span style="color: #45B7D1">●</span> <span style="color: #96CEB4">●</span>

</div>