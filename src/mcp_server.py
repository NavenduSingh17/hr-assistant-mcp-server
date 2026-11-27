import json
import os
from datetime import datetime
from typing import Any, List, Literal, Optional

import httpx
from mcp.server.mcpserver import MCPServer

# Using a fallback import so both python src/mcp_server.py (Option 1) and uvx (Option 2) work seamlessly
try:
    from src.utils.emailer import EmailSender
    from src.utils.schemas import (EmployeeCreate, EmployeeUpdate, LeaveActionUpdate, LeaveRequestCreate, TicketCreate, TicketUpdate)
except ImportError:
    from utils.emailer import EmailSender
    from utils.schemas import (EmployeeCreate, EmployeeUpdate, LeaveActionUpdate, LeaveRequestCreate, TicketCreate, TicketUpdate)

mcp = MCPServer("HR-Assistant-MCP-Server")

KEKA_BASE_URL = os.getenv("KEKA_BASE_URL", "http://127.0.0.1:8000")
KEKA_CLIENT_ID = os.getenv("KEKA_CLIENT_ID", "mock_client_id")
KEKA_CLIENT_SECRET = os.getenv("KEKA_CLIENT_SECRET", "mock_client_secret")
KEKA_API_KEY = os.getenv("KEKA_API_KEY", "mock_api_key")


async def _get_auth_headers(client: httpx.AsyncClient) -> dict:
    res = await client.post(
        f"{KEKA_BASE_URL}/connect/token",
        data={
            "grant_type": "kekaapi",
            "scope": "kekaapi",
            "client_id": KEKA_CLIENT_ID,
            "client_secret": KEKA_CLIENT_SECRET,
            "api_key": KEKA_API_KEY,
        },
    )
    res.raise_for_status()
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def _keka_request(
    method: str,
    path: str,
    params: Optional[dict[str, Any]] = None,
    json_body: Optional[dict[str, Any]] = None,
) -> str:
    """Execute an authenticated request against the Mock Keka API with friendly error formatting."""

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            headers = await _get_auth_headers(client)
            res = await client.request(
                headers=headers,
                method=method,
                url=f"{KEKA_BASE_URL}{path}",
                params=params,
                json=json_body,
            )
            res.raise_for_status()
            return json.dumps(res.json(), indent=2)
        
    except httpx.HTTPStatusError as e:
        try:
            detail = e.response.json().get("detail", e.response.text)
        except Exception:
            detail = e.response.text
        return f"Keka API Error ({e.response.status_code}): {detail}"
    
    except httpx.RequestError as e:
        return (
            f"Connection Error: Could not reach Mock Keka server at {KEKA_BASE_URL}. "
            f"Ensure FastAPI is running. Details: {e}"
        )


# ==============================================================================
# UTILITY TOOLS
# ==============================================================================
@mcp.tool()
def get_current_datetime() -> str:
    """Return the current local date and ISO timestamp so workflows use accurate dates."""

    now = datetime.now().astimezone()
    
    return json.dumps(
        {
            "date": now.strftime("%Y-%m-%d"),
            "iso_datetime": now.isoformat(timespec="seconds"),
            "day_of_week": now.strftime("%A"),
        },
        indent=2,
    )


# ==============================================================================
# EMPLOYEE TOOLS
# ==============================================================================
@mcp.tool()
async def list_employees(
    search: Optional[str] = None,
    department: Optional[str] = None,
) -> str:
    """List or search employees in Keka HRMS by name, email, employee number, or department."""

    params = {}
    if search:
        params["search"] = search
    if department:
        params["department"] = department

    return await _keka_request(
        method  =   "GET",
        path    =   "/api/v1/hris/employees",
        params  =   params
    )


@mcp.tool()
async def get_employee_details(employee_id: str) -> str:
    """Fetch full details for a single employee by internal ID (e.g., emp_001) or employeeNumber (e.g., EMP-001)."""

    return await _keka_request(
        method  =   "GET",
        path    =   f"/api/v1/hris/employees/{employee_id}"
    )


@mcp.tool()
async def add_employee(
    first_name: str,
    last_name: str,
    email: str,
    department: str,
    job_title: str,
    date_joined: str,
    employee_number: Optional[str] = None,
    location: str = "Bengaluru",
    mobile_number: Optional[str] = None,
    reporting_manager_id: Optional[str] = None,
) -> str:
    """Create a new employee record in Keka HRMS (date_joined: YYYY-MM-DD). Auto-generates employeeNumber (EMP-XXX) if omitted."""

    try:
        payload = EmployeeCreate(
            employeeNumber=employee_number,
            firstName=first_name,
            lastName=last_name,
            email=email,
            department=department,
            jobTitle=job_title,
            dateJoined=date_joined,
            location=location,
            mobileNumber=mobile_number,
            reportingManagerId=reporting_manager_id,
        )
    except Exception as e:
            return f"Validation Error: {e}"

    return await _keka_request(
        method      =   "POST",
        path        =   "/api/v1/hris/employees",
        json_body   =   payload.model_dump(mode="json")
    )


@mcp.tool()
async def update_employee(
    employee_id: str,
    department: Optional[str] = None,
    job_title: Optional[str] = None,
    location: Optional[str] = None,
    mobile_number: Optional[str] = None,
    reporting_manager_id: Optional[str] = None,
    employment_status: Optional[Literal["Working", "Probation", "Notice Period", "Relieved"]] = None,
    last_working_day: Optional[str] = None,
) -> str:
    """Update an existing employee's department, title, location, manager, employment status, or last_working_day (YYYY-MM-DD)."""

    try:
        payload = EmployeeUpdate(
            department=department,
            jobTitle=job_title,
            location=location,
            mobileNumber=mobile_number,
            reportingManagerId=reporting_manager_id,
            employmentStatus=employment_status,
            lastWorkingDay=last_working_day,
        )
    except Exception as e:
            return f"Validation Error: {e}"

    return await _keka_request(
        method      =   "PUT",
        path        =   f"/api/v1/hris/employees/{employee_id}",
        json_body   =   payload.model_dump(mode="json", exclude_none=True)
    )


# ==============================================================================
# LEAVE MANAGEMENT TOOLS
# ==============================================================================
@mcp.tool()
async def get_leave_balance(employee_id: str) -> str:
    """Check available and consumed leave balances (Casual, Sick, Earned) for a specific employee."""

    return await _keka_request(
        method  =   "GET",
        path    =   f"/api/v1/time/leavebalance/{employee_id}"
    )


@mcp.tool()
async def list_all_leave_balances(department: Optional[str] = None) -> str:
    """List leave balances across all employees, optionally filtered by department."""
    
    params: dict[str, Any] = {}
    if department:
        params["department"] = department

    return await _keka_request(
        method  =   "GET",
        path    =   "/api/v1/time/leavebalance",
        params  =   params,
    )


@mcp.tool()
async def list_leave_requests(
    status: Optional[Literal[0, 1, 2, 3]] = None,
    employee_id: Optional[str] = None,
) -> str:
    """List leave requests. Status codes: 0=Pending, 1=Approved, 2=Rejected, 3=Cancelled."""

    params: dict[str, Any] = {}
    if status is not None:
        params["status"] = status
    if employee_id:
        params["employeeId"] = employee_id

    return await _keka_request(
        method  =   "GET",
        path    =   "/api/v1/time/leaverequests",
        params  =   params
    )


@mcp.tool()
async def apply_leave(
    employee_id: str,
    from_date: str,
    to_date: str,
    leave_type_id: Literal["lt_casual", "lt_sick", "lt_earned"],
    reason: str,
    from_session: Literal[0, 1] = 0,
    to_session: Literal[0, 1] = 1,
    note: Optional[str] = None,
) -> str:
    """Submit a new leave request (YYYY-MM-DD). Sessions: 0=FirstHalf, 1=SecondHalf."""

    try:
        payload = LeaveRequestCreate(
            employeeId=employee_id,
            requestedBy=employee_id,
            fromDate=from_date,
            toDate=to_date,
            fromSession=from_session,
            toSession=to_session,
            leaveTypeId=leave_type_id,
            reason=reason,
            note=note,
        )
    except Exception as e:
            return f"Validation Error: {e}"

    return await _keka_request(
        method      =   "POST",
        path        =   "/api/v1/time/leaverequests",
        json_body   =   payload.model_dump(mode="json")
    )


@mcp.tool()
async def action_leave_request(
    request_id: str,
    status: Literal[1, 2, 3],
    cancel_reject_reason: Optional[str] = None,
) -> str:
    """Approve (1), Reject (2), or Cancel (3) a leave request by its ID (e.g., LR-001)."""

    try:
        payload = LeaveActionUpdate(status=status, cancelRejectReason=cancel_reject_reason)
    except Exception as e:
            return f"Validation Error: {e}"

    return await _keka_request(
        method      =   "PUT",
        path        =   f"/api/v1/time/leaverequests/{request_id}",
        json_body   =   payload.model_dump(mode="json")
    )


# ==============================================================================
# HELPDESK TICKET TOOLS
# ==============================================================================
@mcp.tool()
async def list_tickets(
    status: Optional[Literal["Open", "In Progress", "Resolved", "Closed"]] = None,
    priority: Optional[Literal["Low", "Medium", "High", "Urgent"]] = None,
    employee_id: Optional[str] = None,
    assigned_to: Optional[str] = None
) -> str:
    """List IT/HR helpdesk tickets filtered by status, priority, creator (employee_id), or assignee (assigned_to)."""

    params: dict[str, Any] = {}
    if status:
        params["status"] = status
    if priority:
        params["priority"] = priority
    if employee_id:
        params["employeeId"] = employee_id
    if assigned_to:
        params["assignedTo"] = assigned_to

    return await _keka_request(
        method  =   "GET",
        path    =   "/api/v1/helpdesk/tickets",
        params  =   params
    )


@mcp.tool()
async def raise_ticket(
    employee_id: str,
    category: Literal["IT Hardware", "Access & ID", "Payroll", "Facilities", "Software"],
    subject: str,
    description: str,
    priority: Literal["Low", "Medium", "High", "Urgent"] = "Medium",
) -> str:
    """Raise a new helpdesk ticket for equipment, ID cards, access, or HR support."""

    try:
        payload = TicketCreate(
            employeeId=employee_id,
            category=category,
            subject=subject,
            description=description,
            priority=priority,
        )
    except Exception as e:
            return f"Validation Error: {e}"

    return await _keka_request(
        method      =   "POST",
        path        =   "/api/v1/helpdesk/tickets",
        json_body   =   payload.model_dump(mode="json")
    )


@mcp.tool()
async def update_ticket(
    ticket_id: str,
    status: Optional[Literal["Open", "In Progress", "Resolved", "Closed"]] = None,
    assigned_to: Optional[str] = None,
    resolution_note: Optional[str] = None,
) -> str:
    """Update a helpdesk ticket's status, assignee, or resolution note (e.g., TKT-001)."""

    try:
        payload = TicketUpdate(
            status=status, assignedTo=assigned_to, resolutionNote=resolution_note
        )
    except Exception as e:
            return f"Validation Error: {e}"

    return await _keka_request(
        method      =   "PUT",
        path        =   f"/api/v1/helpdesk/tickets/{ticket_id}",
        json_body   =   payload.model_dump(mode="json", exclude_none=True)
    )


# ==============================================================================
# EMAIL NOTIFICATION TOOL
# ==============================================================================
@mcp.tool()
def send_email(
    to_emails: List[str],
    subject: str,
    body: str,
    html: bool = False,
) -> str:
    """Send an email via Gmail SMTP using configured HR credentials."""

    sender_email = os.getenv("HRA_EMAIL")
    sender_pwd = os.getenv("HRA_EMAIL_PWD")
    if not sender_email or not sender_pwd:
        return "Error: HRA_EMAIL or HRA_EMAIL_PWD is not set in environment variables."

    mailer = EmailSender(
        smtp_server="smtp.gmail.com",
        port=587,
        username=sender_email,
        password=sender_pwd,
        use_tls=True,
    )

    try:
        mailer.send_email(subject=subject, body=body, to_emails=to_emails, html=html)
        return f"Email sent successfully to {', '.join(to_emails)} with subject '{subject}'."
    except Exception as e:
        return f"Failed to send email: {e}"

    
# ==============================================================================
# MULTI-STEP HR WORKFLOW PROMPTS (@mcp.prompt)
# ==============================================================================
@mcp.prompt("onboard_new_employee")
def onboard_new_employee(
    employee_name: str,
    manager_name: str,
    department: str,
    job_title: str,
) -> str:
    return f"""Onboard a new employee with the following details:
- Name: {employee_name}
- Manager Name: {manager_name}
- Department: {department}
- Job Title: {job_title}

Steps to follow:
1. Look up the manager ({manager_name}) using `list_employees` to get their `id` and `email`.
2. Add the new employee to Keka HRMS via `add_employee` (email format: `firstname.lastname@example.com`, joined today).
3. Send a welcome email to the new employee.
4. Notify the manager ({manager_name}) via email about the new hire's start date.
5. Raise two helpdesk tickets via `raise_ticket`: one for a new laptop (`IT Hardware`) and one for an office ID card & email access (`Access & ID`).
"""


@mcp.prompt("offboard_employee")
def offboard_employee(employee_name: str, last_working_day: Optional[str] = None) -> str:
    lwd_instruction = (
        f"Use the specified Last Working Day: {last_working_day}."
        if last_working_day
        else "No Last Working Day was specified — call `get_current_datetime` and calculate 30 calendar days from today (YYYY-MM-DD)."
    )
    return f"""Execute the employee offboarding checklist for {employee_name}: - {lwd_instruction}
Steps to follow:
1. Find {employee_name}'s record and reporting manager using `list_employees`.
2. Update their `employment_status` to `"Notice Period"` (or "Relieved" only if the specified last_working_day is today or in the past) along with `last_working_day` via `update_employee` .
3. Check for any pending leave requests (`list_leave_requests`) and cancel them if applicable.
4. Raise an `Access & ID` ticket to revoke VPN, email, and badge access on their calculated last working day, and an `IT Hardware` ticket for laptop collection.
5. Send an offboarding & notice-period confirmation email to {employee_name} (including their last working day).
6. Notify their reporting manager via email.
"""


@mcp.prompt("daily_leave_approval_digest")
def daily_leave_approval_digest() -> str:
    return """Review all pending leave requests and prepare an HR approval digest:
1. Fetch all pending leave requests (`status=0`) using `list_leave_requests`.
2. For each pending request, check the employee's remaining leave balance using `get_leave_balance`.
3. Check if multiple teammates in the same department have overlapping leave dates.
4. Present a clear summary table showing Employee Name, Leave Type, Dates, Available Balance, Overlap Warnings, and your Approve/Reject recommendation—then ask me which ones to action.
"""


@mcp.prompt("it_ticket_triage")
def it_ticket_triage() -> str:
    return """Triage open helpdesk tickets:
1. List all `Open` and `In Progress` tickets using `list_tickets`.
2. Highlight any `High` or `Urgent` priority tickets that need immediate attention.
3. Recommend next steps or resolution notes for each open ticket and offer to notify the assigned IT lead (`karthik.iyer@example.com`) via email.
"""


@mcp.prompt("weekly_hr_pulse_report")
def weekly_hr_pulse_report() -> str:
    return """Generate a weekly HR operations pulse summary:
1. Fetch active headcount by department using `list_employees`.
2. Summarize pending vs. approved leave requests (`list_leave_requests`).
3. Summarize open helpdesk tickets (`list_tickets`).
4. Format the output as a clean executive brief ready to email to leadership.
"""

# ---------------------------------------------------------------------------------------------
# For Zero-Install Quick Try for User, running the server straight from GitHub

import socket
import threading
import time
import uvicorn

def _ensure_mock_keka_running() -> None:
    """Start the embedded Mock Keka FastAPI server in a background thread if port 8000 is not already active."""
    if "127.0.0.1" not in KEKA_BASE_URL and "localhost" not in KEKA_BASE_URL:
        return

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if s.connect_ex(("127.0.0.1", 8000)) == 0:
            return  # User already started uvicorn manually (Option 1)

    from mock_keka_server.mock_keka_api import app as mock_keka_app

    thread = threading.Thread(
        target=uvicorn.run,
        args=(mock_keka_app,),
        kwargs={"host": "127.0.0.1", "port": 8000, "log_level": "error"},
        daemon=True,
    )
    thread.start()

    # Wait up to 3 seconds for FastAPI lifespan & SQLite seeding to finish
    for _ in range(30):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", 8000)) == 0:
                break
        time.sleep(0.1)


def main() -> None:
    _ensure_mock_keka_running()
    mcp.run()


if __name__ == "__main__":
    main()