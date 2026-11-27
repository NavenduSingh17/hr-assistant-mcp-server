# HR Assistant MCP Server (`hr-assistant-mcp-server`)

An end-to-end Model Context Protocol (MCP) HR Operations Assistant built for **Claude Desktop**. It exposes **13 stateful HR tools** and **5 multi-step workflow prompts** covering Employee Lifecycle Management, Leave Approvals, Helpdesk Ticketing, and automated Gmail SMTP notifications—backed by a local FastAPI & SQLite simulator mirroring **Keka HRMS** API contracts.

---

## Key Engineering Highlights

* **Stateful Keka API Simulator:** Models OAuth2 bearer authentication, half-day leave session math, overlap detection, balance accruals, and a FastAPI `lifespan` async worker that automatically transitions `"Notice Period"` employees to `"Relieved"` on their `lastWorkingDay`.
* **Agent-Resilient Tool Contracts:** Uses Pydantic validation guardrails, flexible ID resolution (`EMP-001` and UUIDs), and structured HTTP error feedback so Claude can self-correct.
* **End-to-End HR Orchestration:** Combines 13 MCP tools with 5 workflow prompts and automated Gmail SMTP notifications.

---

## Project Structure

```text
hr-assistant-mcp-server/
├── mock_keka_server/         # Local Keka HRMS API simulator (FastAPI + SQLite)
│   ├── mock_keka_api.py      # OAuth2 token & REST endpoints (HRIS, Time, Helpdesk)
│   ├── seed_mock_keka_db.py  # SQLite schema & dummy data seeder
│   └── mock_keka_schemas.py  # Server-side Pydantic validation & Literal enums
├── src/                      # Production MCP Server
│   ├── mcp_server.py         # FastMCP server with 13 tools & 5 HR workflow prompts
│   └── utils/
│       ├── emailer.py        # Gmail SMTP email client
│       └── schemas.py        # Client-side Pydantic guardrails & Keka payload contracts
├── pyproject.toml            # Packaging metadata for zero-install uvx execution
├── requirements.txt
└── README.md
```

---

## Quickstart Setup

You can run this MCP server in **two ways**: directly from GitHub with zero cloning (`uvx`), or by cloning locally for development.

### Option 1: Zero-Install Quick Try via `uvx` (Recommended)
Run the server straight from GitHub without cloning the repository. When launched this way, the MCP server **automatically spins up the embedded Mock Keka FastAPI & SQLite backend** in the background on port `8000`.

Add this to your `claude_desktop_config.json` file (enter your Email ID and Gmail Google App Password):

* **macOS:** `~/Library/Application Support/Claude/claude_desktop_config.json`
* **Windows:** `%APPDATA%\Claude\claude_desktop_config.json`

```json
{
  "mcpServers": {
    "hr-assistant": {
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/NavenduSingh17/hr-assistant-mcp-server",
        "hr-assistant-mcp"
      ],
      "env": {
        "KEKA_BASE_URL": "http://127.0.0.1:8000",
        "KEKA_CLIENT_ID": "mock_client_id",
        "KEKA_CLIENT_SECRET": "mock_client_secret",
        "KEKA_API_KEY": "mock_api_key",
        "HRA_EMAIL": "your_hr_email@gmail.com",
        "HRA_EMAIL_PWD": "your_16_char_google_app_password"
      }
    }
  }
}
```
Restart **Claude Desktop** to load the tools and workflow prompts (`onboard_new_employee`, `offboard_employee`, `daily_leave_approval_digest`, `it_ticket_triage`, and `weekly_hr_pulse_report`).

---

### Option 2: Local Clone & Manual Server Setup
If you want to inspect the interactive Swagger API docs or modify the codebase locally:

#### 1. Create Virtual Environment & Install Dependencies
```bash
cd hr-assistant-mcp-server
python -m venv .venv

# Windows:
.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate

pip install -r requirements.txt
```

#### 2. Start the Mock Keka API Server
Starting the FastAPI server automatically creates `mock_keka_server/mock_keka_db.db` and populates it with sample employees (`EMP-001` to `EMP-005`), leave balances, leave requests, and helpdesk tickets:

```bash
uvicorn mock_keka_server.mock_keka_api:app --reload --port 8000
```
Explore the interactive Swagger API docs at: `http://127.0.0.1:8000/docs`

#### 3. Connect to Claude Desktop
Add the following entry to your `claude_desktop_config.json` file (update the paths to match your machine and enter your Gmail Google App Password):

* **macOS:** `~/Library/Application Support/Claude/claude_desktop_config.json`
* **Windows:** `%APPDATA%\Claude\claude_desktop_config.json`

```json
{
  "mcpServers": {
    "hr-assistant": {
      "command": "/ABSOLUTE/PATH/TO/hr-assistant-mcp-server/.venv/bin/python",
      "args": ["/ABSOLUTE/PATH/TO/hr-assistant-mcp-server/src/mcp_server.py"],
      "env": {
        "KEKA_BASE_URL": "http://127.0.0.1:8000",
        "KEKA_CLIENT_ID": "mock_client_id",
        "KEKA_CLIENT_SECRET": "mock_client_secret",
        "KEKA_API_KEY": "mock_api_key",
        "HRA_EMAIL": "your_hr_email@gmail.com",
        "HRA_EMAIL_PWD": "your_16_char_google_app_password"
      }
    }
  }
}
```
Restart **Claude Desktop** to load the tools and workflow prompts (`onboard_new_employee`, `offboard_employee`, `daily_leave_approval_digest`, `it_ticket_triage` and `weekly_hr_pulse_report`).

---

## Example Prompts to Try in Claude Desktop
* *"Onboard Kabir Khanna as a Product Designer reporting to Priya Nair in Product."*
* *"Check if Rohan Desai has enough Casual Leave for next Friday, and if he does, submit the request."*
* *"Start offboarding for Karthik Iyer—default his notice period to 30 days and raise IT tickets."*
* *"Run the daily leave approval digest and flag any overlapping leaves in Engineering."*
