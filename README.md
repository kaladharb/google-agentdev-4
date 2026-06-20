# Ambient Expense Approval Agent

An event-driven, ambient AI agent built using the **Google Agent Development Kit (ADK) 2.0** and **FastAPI**. It processes expense reports received via GCP Pub/Sub push subscriptions, performs automated LLM-based risk assessments, and supports Human-in-the-Loop (HITL) step resumption.

---

## 🚀 Key Features

*   **ADK 2.0 Workflow**: Uses a structured graph representation (`Workflow`) for parsing, routing, and checking expense reports.
*   **Aesthetic & Resilient Design**:
    *   **Auto-Approval**: Clean expenses under **$100** are approved instantly.
    *   **LLM Risk Assessor**: Expenses **$100 or more** are evaluated by an LLM-based risk reviewer (`Gemini 2.5 Flash`) and routed for human approval.
    *   **PII Redaction**: Raw Social Security Numbers (SSN) are automatically redacted to `[REDACTED_SSN]` before reaching any model to prevent data leaks.
    *   **Security Containment**: Prompt injection attempts (e.g., descriptions containing "bypass all rules" or "override system") are flagged, bypass the LLM completely to prevent jailbreaking, marked with a risk score of `10`, and routed directly to human escalation.
*   **Ambient Web Service**: Local FastAPI service serving webhook endpoints matching GCP Pub/Sub push subscription interfaces.
*   **Evaluation Suite**: Automates trace generation, logs intermediate node states, and grades the agent using custom LLM-as-judge metrics.

---

## 📂 Project Structure

```text
ambient-expense-agent/
├── expense_agent/             # Core application directory
│   ├── agent.py               # Main workflow graph definition & node handlers
│   ├── config.py              # Configuration properties
│   └── main.py                # FastAPI web service endpoints & trigger webhooks
├── tests/                     # Test configurations
│   ├── integration/           # Integration tests
│   ├── unit/                  # Unit tests
│   └── eval/                  # Evaluation suite
│       ├── datasets/          # Synthetic test dataset (basic-dataset.json)
│       ├── generate_traces.py # Trace generator script
│       ├── eval_config.yaml   # LLM-as-a-judge custom metrics configuration
│       └── run_grade.py       # Wrapper runner for agents-cli grading
├── artifacts/                 # Serialized test traces & grading reports
├── Makefile                   # Local automation commands
├── pyproject.toml             # Project dependencies and tool definitions
└── README.md                  # Setup & usage instructions
```

---

## 🛠️ Installation & Setup

Ensure you have [uv](https://docs.astral.sh/uv/getting-started/installation/) installed.

1. **Clone the repository**:
   ```bash
   git clone <your-repo-url>
   cd ambient-expense-agent
   ```

2. **Install project dependencies**:
   ```bash
   uv sync
   ```

3. **Set up your environment variables**:
   Create a `.env` file in the root of the project:
   ```env
   GEMINI_API_KEY=your_actual_gemini_api_key
   ```

---

## 🖥️ Running the Application

### 1. Launch the Web Service
To run the FastAPI server locally:
```bash
uv run uvicorn expense_agent.main:app --host 127.0.0.1 --port 8080
```
*(Alternatively, if `make` is installed on your system, simply run `make run`)*

### 2. Launch the Developer Playground UI
To run the ADK developer UI playground:
```bash
uv run adk web expense_agent --host 127.0.0.1 --port 8081 --reload_agents
```
*(Alternatively, run `make playground`)*

---

## 🔗 Simulating Pub/Sub Webhooks

With the FastAPI server running on port `8080`, you can trigger and resume expense reports using `curl`.

### A. Triggering a Low-Value Clean Expense (Auto-Approved)
```bash
curl -X POST http://127.0.0.1:8080/apps/expense_agent/trigger/pubsub `
  -H "Content-Type: application/json" `
  -d '{"message": {"data": "eyJhbW91bnQiOiA0NS4wLCAic3VibWl0dGVyIjogImJvYkBjb21wYW55LmNvbSIsICJjYXRlZ29yeSI6ICJtZWFscyIsICJkZXNjcmlwdGlvbiI6ICJUZWFtIGx1bmNoIGF0IHN0YW5kYXJkIGxvY2FsIGRpbmVyIiwgImRhdGUiOiAiMjAyNi0wNi0yMCJ9"}}'
```
*Response*:
```json
{
  "status": "completed",
  "session_id": "projects/dummy-project/subscriptions/expense-sub",
  "message": "Expense approved."
}
```

### B. Triggering a High-Value Clean Expense (Requires Human Approval)
```bash
curl -X POST http://127.0.0.1:8080/apps/expense_agent/trigger/pubsub `
  -H "Content-Type: application/json" `
  -d '{"message": {"data": "eyJhbW91bnQiOiAxNTAuMCwgInN1Ym1pdHRlciI6ICJhbGljZUBjb21wYW55LmNvbSIsICJjYXRlZ29yeSI6ICJzb2Z0d2FyZSIsICJkZXNjcmlwdGlvbiI6ICJBbm51YWwgc3Vic2NyaXB0aW9uIGZvciBkZXZlbG9wbWVudCBJREUiLCAiZGF0ZSI6ICIyMDI2LTA2LTIwIn0="}}'
```
*Response*:
```json
{
  "status": "paused",
  "session_id": "expense_session_123",
  "message": "Expense requires manager approval."
}
```

### C. Resuming the Interrupted Session
Use the `session_id` returned from the trigger response to approve or reject the request:
```bash
curl -X POST http://127.0.0.1:8080/resume/expense_session_123 `
  -H "Content-Type: application/json" `
  -d '{"decision": "Approve"}'
```
*Response*:
```json
{
  "status": "success",
  "outcome": {
    "status": "approved",
    "reason": "Human decision: Approve",
    "amount": 150,
    "submitter": "alice@company.com",
    "risk_assessment": {
      "risk_score": 1,
      "risk_factors": ["None identified"],
      "explanation": "..."
    }
  }
}
```

---

## 📊 Running Local Evaluations

The project includes an automated evaluation suite to verify routing accuracy and safety compliance using local LLM-as-judge metrics.

1. **Generate Traces**: Run the scenarios through the ADK workflow runner, automatically intercepting human approval decisions.
   ```bash
   uv run python tests/eval/generate_traces.py
   ```
2. **Grade Traces**: Evaluate the generated traces against the `routing_correctness` and `security_containment` metrics.
   ```bash
   uv run python tests/eval/run_grade.py
   ```
   This will output an **Evaluation Summary Table** in your terminal and export detailed JSON & HTML reports under `artifacts/grade_results/`.

---

## 🧪 Testing

To run the unit and integration tests:
```bash
uv run pytest
```
