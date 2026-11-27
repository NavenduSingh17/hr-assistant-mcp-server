from contextlib import asynccontextmanager
from fastapi import FastAPI, Header, HTTPException, Query
from typing import Optional
import asyncio

from datetime import date, datetime, timezone, timedelta
from pathlib import Path
import sqlite3
import uuid

from mock_keka_server.mock_keka_schemas import KekaResponse, EmployeeCreate, EmployeeUpdate, LeaveActionUpdate, LeaveRequestCreate, TicketCreate, TicketUpdate
from mock_keka_server.seed_mock_keka_db import init_and_seed_db

async def _daily_status_sync_worker():
    while True:
        conn = get_connection()
        try:
            conn.execute(
                """
                UPDATE employees
                SET employmentStatus = 'Relieved'
                WHERE employmentStatus = 'Notice Period'
                  AND lastWorkingDay IS NOT NULL
                  AND lastWorkingDay <= ?
                """,
                (date.today().isoformat(),),
            )
            conn.commit()
        finally:
            conn.close()
        await asyncio.sleep(86400)  # Check daily (or 3600 for daily)

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_and_seed_db()
    task = asyncio.create_task(_daily_status_sync_worker())
    yield
    task.cancel()

app = FastAPI(
    title="Mock Keka HRIS & Operations API",
    version="1.1.0",
    lifespan=lifespan,
)


MOCK_VALID_TOKEN = "mock_keka_oauth_token_2026"

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = str(BASE_DIR / "mock_keka_db.db")


# ==============================================================================
# HELPERS
# ==============================================================================
def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn

def get_next_sequential_id(conn: sqlite3.Connection, table: str, column: str, prefix: str) -> str:
    query = f"SELECT {column} FROM {table} WHERE {column} LIKE ? ORDER BY CAST(SUBSTR({column}, INSTR({column}, '-') + 1) AS INTEGER) DESC LIMIT 1"
    row = conn.execute(query, (f"{prefix}-%",)).fetchone()
    if row and row[column]:
        last_num = int(row[column].split("-")[1])
        return f"{prefix}-{last_num + 1:03d}"
    return f"{prefix}-001"  # Fallback

def verify_bearer_token(authorization: Optional[str]) -> None:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Bearer token")
    token = authorization.split(" ", 1)[1].strip()
    if token != MOCK_VALID_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid or expired access token")

def resolve_employee_id(conn: sqlite3.Connection, emp_identifier: str, field_name: str = "Employee") -> str:
    row = conn.execute(
        "SELECT id FROM employees WHERE id = ? OR employeeNumber = ?",
        (emp_identifier, emp_identifier),
    ).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail=f"{field_name} '{emp_identifier}' not found")
    return row["id"]

def _calculate_leave_days(
    from_date: date | str, to_date: date | str, from_session: int, to_session: int
) -> float:
    """
    Calculate total leave days accounting for half-day sessions.
    Sessions: 0 = FirstHalf, 1 = SecondHalf.
    - Same day: (0, 1) -> 1.0 day; (0, 0) or (1, 1) -> 0.5 day.
    - Multi-day: full days minus 0.5 if starting in SecondHalf (1) or ending in FirstHalf (0).
    """

    start = date.fromisoformat(from_date) if isinstance(from_date, str) else from_date
    end = date.fromisoformat(to_date) if isinstance(to_date, str) else to_date

    if end < start:
        raise HTTPException(status_code=400, detail="toDate cannot be earlier than fromDate")
    if start == end and from_session == 1 and to_session == 0:
        raise HTTPException(
            status_code=400,
            detail="On a single-day leave, fromSession cannot be SecondHalf (1) while toSession is FirstHalf (0)",
        )

    total_days = float((end - start).days + 1)
    if from_session == 1:
        total_days -= 0.5
    if to_session == 0:
        total_days -= 0.5
    return total_days


# ==============================================================================
# OAUTH2 TOKEN ENDPOINT (Mimics Keka /connect/token)
# ==============================================================================
@app.post("/connect/token")
def connect_token():
    return {
        "access_token": MOCK_VALID_TOKEN,
        "expires_in": 3600,
        "token_type": "Bearer",
        "scope": "kekaapi",
    }


# ==============================================================================
# HRIS EMPLOYEES (/api/v1/hris/employees)
# ==============================================================================
@app.get("/api/v1/hris/employees", response_model=KekaResponse)
def list_employees(
    search: Optional[str] = Query(None, description="Filter by name, email, or department"),
    department: Optional[str] = Query(None),
    authorization: Optional[str] = Header(None),
):
    verify_bearer_token(authorization)
    conn = get_connection()
    query = "SELECT * FROM employees WHERE 1=1"
    params = []

    if search:
        query += " AND (displayName LIKE ? OR email LIKE ? OR employeeNumber LIKE ?)"
        term = f"%{search}%"
        params.extend([term, term, term])
    if department:
        query += " AND LOWER(department) = LOWER(?)"
        params.append(department)

    rows = [dict(r) for r in conn.execute(query, params).fetchall()]
    conn.close()
    return KekaResponse(data=rows, message=f"Retrieved {len(rows)} employee(s)")


@app.get("/api/v1/hris/employees/{employee_id}", response_model=KekaResponse)
def get_employee(employee_id: str, authorization: Optional[str] = Header(None)):
    verify_bearer_token(authorization)
    conn = get_connection()
    row = conn.execute(
        "SELECT * FROM employees WHERE id = ? OR employeeNumber = ?",
        (employee_id, employee_id),
    ).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail=f"Employee '{employee_id}' not found")
    return KekaResponse(data=dict(row))


@app.post("/api/v1/hris/employees", response_model=KekaResponse)
def create_employee(payload: EmployeeCreate, authorization: Optional[str] = Header(None)):
    verify_bearer_token(authorization)
    conn = get_connection()
    emp_id = f"emp_{uuid.uuid4().hex[:8]}"
    emp_number = payload.employeeNumber or get_next_sequential_id(
        conn, "employees", "employeeNumber", "EMP"
    )
    display_name = payload.displayName or f"{payload.firstName} {payload.lastName}"
    manager_id = None
    if payload.reportingManagerId:
        manager_id = resolve_employee_id(conn, payload.reportingManagerId, "Reporting manager")

    try:
        conn.execute(
            """
            INSERT INTO employees (
                id, employeeNumber, firstName, lastName, displayName, email,
                mobileNumber, department, jobTitle, location, reportingManagerId,
                dateJoined, employmentStatus, lastWorkingDay
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                emp_id,
                emp_number,
                payload.firstName,
                payload.lastName,
                display_name,
                payload.email,
                payload.mobileNumber,
                payload.department,
                payload.jobTitle,
                payload.location,
                manager_id,
                payload.dateJoined.isoformat(),
                payload.employmentStatus,
                None
            ),
        )
        # Seed default leave balances for the newly onboarded employee
        default_leaves = [
            (f"lb_{uuid.uuid4().hex[:6]}", emp_id, "lt_casual", "Casual Leave", 12.0, 0.0),
            (f"lb_{uuid.uuid4().hex[:6]}", emp_id, "lt_sick", "Sick Leave", 12.0, 0.0),
            (f"lb_{uuid.uuid4().hex[:6]}", emp_id, "lt_earned", "Earned Leave", 15.0, 0.0),
        ]
        conn.executemany(
            """
            INSERT INTO leave_balances (
                id, employeeId, leaveTypeId, leaveTypeName, availableBalance, consumedLeaves
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            default_leaves,
        )
        conn.commit()
    except Exception as exc:
        conn.close()
        raise HTTPException(status_code=400, detail=f"Could not create employee: {exc}")

    created = dict(conn.execute("SELECT * FROM employees WHERE id = ?", (emp_id,)).fetchone())
    conn.close()
    return KekaResponse(data=created, message=f"Employee {emp_number} created successfully")


@app.put("/api/v1/hris/employees/{employee_id}", response_model=KekaResponse)
def update_employee(
    employee_id: str,
    payload: EmployeeUpdate,
    authorization: Optional[str] = Header(None),
):
    verify_bearer_token(authorization)
    conn = get_connection()
    existing = conn.execute(
        "SELECT * FROM employees WHERE id = ? OR employeeNumber = ?",
        (employee_id, employee_id),
    ).fetchone()
    if not existing:
        conn.close()
        raise HTTPException(status_code=404, detail=f"Employee '{employee_id}' not found")

    updates = {k: v for k, v in payload.model_dump(mode="json").items() if v is not None}

    # Default lastWorkingDay to +30 days when entering Notice Period without a custom date
    if updates.get("employmentStatus") == "Notice Period" and "lastWorkingDay" not in updates:
        updates["lastWorkingDay"] = (date.today() + timedelta(days=30)).isoformat()
    elif updates.get("employmentStatus") == "Relieved" and "lastWorkingDay" not in updates:
        updates["lastWorkingDay"] = date.today().isoformat()

    # If a custom lastWorkingDay is today or in the past, mark as Relieved immediately
    if updates.get("lastWorkingDay") and updates["lastWorkingDay"] <= date.today().isoformat():
        updates["employmentStatus"] = "Relieved"

    if updates:
        if "reportingManagerId" in updates:
            updates["reportingManagerId"] = resolve_employee_id(conn, updates["reportingManagerId"], "Reporting manager")
        set_clause = ", ".join(f"{col} = ?" for col in updates.keys())
        conn.execute(
            f"UPDATE employees SET {set_clause} WHERE id = ?",
            [*updates.values(), existing["id"]],
        )
        conn.commit()

    updated = dict(conn.execute("SELECT * FROM employees WHERE id = ?", (existing["id"],)).fetchone())
    conn.close()
    return KekaResponse(data=updated, message="Employee updated successfully")


# ==============================================================================
# TIME & LEAVES (/api/v1/time/leavebalance & /api/v1/time/leaverequests)
# ==============================================================================
@app.get("/api/v1/time/leavebalance/{employee_id}", response_model=KekaResponse)
def get_leave_balance(employee_id: str, authorization: Optional[str] = Header(None)):
    verify_bearer_token(authorization)
    conn = get_connection()
    emp = conn.execute(
        "SELECT id FROM employees WHERE id = ? OR employeeNumber = ?",
        (employee_id, employee_id),
    ).fetchone()
    if not emp:
        conn.close()
        raise HTTPException(status_code=404, detail=f"Employee '{employee_id}' not found")

    rows = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM leave_balances WHERE employeeId = ?", (emp["id"],)
        ).fetchall()
    ]
    conn.close()
    return KekaResponse(data=rows)


@app.get("/api/v1/time/leaverequests", response_model=KekaResponse)
def list_leave_requests(
    status: Optional[int] = Query(None, description="0=Pending, 1=Approved, 2=Rejected, 3=Cancelled"),
    employeeId: Optional[str] = Query(None),
    authorization: Optional[str] = Header(None),
):
    verify_bearer_token(authorization)
    conn = get_connection()
    query = """
        SELECT lr.*, e.displayName AS employeeName, e.employeeNumber
        FROM leave_requests lr
        JOIN employees e ON lr.employeeId = e.id
        WHERE 1=1
    """
    params = []
    if status is not None:
        query += " AND lr.status = ?"
        params.append(status)
    if employeeId:
        query += " AND (lr.employeeId = ? OR e.employeeNumber = ?)"
        params.extend([employeeId, employeeId])

    rows = [dict(r) for r in conn.execute(query, params).fetchall()]
    conn.close()
    return KekaResponse(data=rows)


@app.post("/api/v1/time/leaverequests", response_model=KekaResponse)
def create_leave_request(payload: LeaveRequestCreate, authorization: Optional[str] = Header(None)):
    verify_bearer_token(authorization)
    requested_days = _calculate_leave_days(
        payload.fromDate, payload.toDate, payload.fromSession, payload.toSession
    )
    conn = get_connection()
    emp_id = resolve_employee_id(conn, payload.employeeId)
    req_by_id = resolve_employee_id(conn, payload.requestedBy, "Requester")

    # Check overlapping Pending (0) or Approved (1) requests
    overlap = conn.execute(
        "SELECT id, fromDate, toDate FROM leave_requests WHERE employeeId = ? AND status IN (0, 1) AND NOT (toDate < ? OR fromDate > ?)",
        (emp_id, payload.fromDate.isoformat(), payload.toDate.isoformat()),
    ).fetchone()
    if overlap:
        conn.close()
        raise HTTPException(
            status_code=400,
            detail=f"Overlaps with existing leave {overlap['id']} ({overlap['fromDate']} to {overlap['toDate']})",
        )

    # Check available balance
    bal = conn.execute(
        "SELECT availableBalance FROM leave_balances WHERE employeeId = ? AND leaveTypeId = ?",
        (emp_id, payload.leaveTypeId),
    ).fetchone()
    if not bal:
        conn.close()
        raise HTTPException(status_code=400, detail=f"No leave balance found for leave type '{payload.leaveTypeId}'")
    if bal["availableBalance"] < requested_days:
        conn.close()
        raise HTTPException(
            status_code=400,
            detail=f"Insufficient leave balance: requested {requested_days} day(s), available {bal['availableBalance']} day(s)",
        )

    lr_id = get_next_sequential_id(conn, "leave_requests", "id", "LR")
    created_at = datetime.now(timezone.utc).isoformat()

    conn.execute(
        """
        INSERT INTO leave_requests (
            id, employeeId, requestedBy, fromDate, toDate, fromSession, toSession,
            leaveTypeId, reason, note, status, cancelRejectReason, createdAt
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, NULL, ?)
        """,
        (
            lr_id,
            emp_id,
            req_by_id,
            payload.fromDate.isoformat(),
            payload.toDate.isoformat(),
            payload.fromSession,
            payload.toSession,
            payload.leaveTypeId,
            payload.reason,
            payload.note,
            created_at,
        ),
    )
    conn.commit()
    created = dict(conn.execute("SELECT * FROM leave_requests WHERE id = ?", (lr_id,)).fetchone())
    conn.close()
    return KekaResponse(data=created, message=f"Leave request {lr_id} ({requested_days} day(s)) submitted")


@app.put("/api/v1/time/leaverequests/{request_id}", response_model=KekaResponse)
def action_leave_request(
    request_id: str,
    payload: LeaveActionUpdate,
    authorization: Optional[str] = Header(None),
):
    verify_bearer_token(authorization)
    conn = get_connection()
    
    lr = conn.execute("SELECT * FROM leave_requests WHERE id = ?", (request_id,)).fetchone()

    if not lr:
        conn.close()
        raise HTTPException(status_code=404, detail=f"Leave request '{request_id}' not found")

    current_status = lr["status"]
    target_status = payload.status
    status_labels = {0: "Pending", 1: "Approved", 2: "Rejected", 3: "Cancelled"}

    # Define allowed state machine transitions:
    # Pending (0) -> Approved (1), Rejected (2), Cancelled (3)
    # Approved (1) -> Cancelled (3)
    allowed_transitions = {
        0: {1, 2, 3},
        1: {3},
        2: set(),
        3: set(),
    }

    if target_status not in allowed_transitions.get(current_status, set()):
        conn.close()
        raise HTTPException(
            status_code=400,
            detail=f"Cannot transition leave request from '{status_labels[current_status]}' to '{status_labels[target_status]}'",
        )

    if target_status in (2, 3) and not (payload.cancelRejectReason and payload.cancelRejectReason.strip()):
        conn.close()
        raise HTTPException(
            status_code=400,
            detail=f"cancelRejectReason is required when marking a leave as {status_labels[target_status]}",
        )    

    leave_days = _calculate_leave_days(lr["fromDate"], lr["toDate"], lr["fromSession"], lr["toSession"])

    # Deduct balance: Pending (0) -> Approved (1)
    if current_status == 0 and target_status == 1:
        bal = conn.execute(
            "SELECT availableBalance FROM leave_balances WHERE employeeId = ? AND leaveTypeId = ?",
            (lr["employeeId"], lr["leaveTypeId"]),
        ).fetchone()

        if not bal or bal["availableBalance"] < leave_days:
            conn.close()
            avail = bal["availableBalance"] if bal else 0.0
            raise HTTPException(
                status_code=400,
                detail=f"Cannot approve: requires {leave_days} day(s), but employee only has {avail} day(s) available",
            )
    
        conn.execute(
            """
            UPDATE leave_balances
            SET availableBalance = availableBalance - ?, consumedLeaves = consumedLeaves + ?
            WHERE employeeId = ? AND leaveTypeId = ?
            """,
            (leave_days, leave_days, lr["employeeId"], lr["leaveTypeId"]),
        )

    # Restore balance if an Approved (1) leave is later Cancelled (3)
    elif current_status == 1 and target_status == 3:
        conn.execute(
            """ 
            UPDATE leave_balances
            SET availableBalance = availableBalance + ?, consumedLeaves = MAX(0, consumedLeaves - ?)
            WHERE employeeId = ? AND leaveTypeId = ?
            """,
            (leave_days, leave_days, lr["employeeId"], lr["leaveTypeId"]),
        )

    conn.execute(
        "UPDATE leave_requests SET status = ?, cancelRejectReason = ? WHERE id = ?",
        (payload.status, payload.cancelRejectReason, request_id),
    )

    conn.commit()
    updated = dict(conn.execute("SELECT * FROM leave_requests WHERE id = ?", (request_id,)).fetchone())
    conn.close()
    return KekaResponse(
        data=updated,
        message=f"Leave request {request_id} ({leave_days} day(s)) marked as {status_labels[target_status]}",
    )

@app.get("/api/v1/time/leavebalance", response_model=KekaResponse)
def list_all_leave_balances(
    department: Optional[str] = Query(None, description="Optional filter by department"),
    authorization: Optional[str] = Header(None),
):
    verify_bearer_token(authorization)
    conn = get_connection()
    query = """
        SELECT lb.*, e.displayName AS employeeName, e.employeeNumber, e.department
        FROM leave_balances lb
        JOIN employees e ON lb.employeeId = e.id
        WHERE 1=1
    """
    params = []
    if department:
        query += " AND LOWER(e.department) = LOWER(?)"
        params.append(department)

    rows = [dict(r) for r in conn.execute(query, params).fetchall()]
    conn.close()
    return KekaResponse(data=rows)


# ==============================================================================
# HELPDESK TICKETS (/api/v1/helpdesk/tickets)
# ==============================================================================
@app.get("/api/v1/helpdesk/tickets", response_model=KekaResponse)
def list_tickets(
    status: Optional[str] = Query(None),
    priority: Optional[str] = Query(None),
    employeeId: Optional[str] = Query(None, description="Filter by ticket creator ID or employeeNumber"),
    assignedTo: Optional[str] = Query(None, description="Filter by assignee ID or employeeNumber"),
    # Added employeeId and assignedTo filters to list_tickets to allow queries like "Show my open tickets" or "Tickets assigned to Karthik"
    authorization: Optional[str] = Header(None),
):
    verify_bearer_token(authorization)
    conn = get_connection()
    query = """
        SELECT t.*, e.displayName AS employeeName, e.employeeNumber
        FROM tickets t
        JOIN employees e ON t.employeeId = e.id
        LEFT JOIN employees a ON t.assignedTo = a.id
        WHERE 1=1
    """
    params = []
    if status:
        query += " AND LOWER(t.status) = LOWER(?)"
        params.append(status)
    if priority:
        query += " AND LOWER(t.priority) = LOWER(?)"
        params.append(priority)
    if employeeId:
        query += " AND (t.employeeId = ? OR e.employeeNumber = ?)"
        params.extend([employeeId, employeeId])
    if assignedTo:
        query += " AND (t.assignedTo = ? OR a.employeeNumber = ?)"
        params.extend([assignedTo, assignedTo])

    rows = [dict(r) for r in conn.execute(query, params).fetchall()]
    conn.close()
    return KekaResponse(data=rows)


@app.post("/api/v1/helpdesk/tickets", response_model=KekaResponse)
def create_ticket(payload: TicketCreate, authorization: Optional[str] = Header(None)):
    verify_bearer_token(authorization)
    conn = get_connection()
    emp = conn.execute(
        "SELECT id FROM employees WHERE id = ? OR employeeNumber = ?",
        (payload.employeeId, payload.employeeId),
    ).fetchone()
    if not emp:
        conn.close()
        raise HTTPException(status_code=404, detail=f"Employee '{payload.employeeId}' not found")

    tkt_id = get_next_sequential_id(conn, "tickets", "id", "TKT")
    created_at = datetime.now(timezone.utc).isoformat()
    conn.execute(
        """
        INSERT INTO tickets (
            id, employeeId, category, subject, description, priority,
            status, assignedTo, resolutionNote, createdAt
        ) VALUES (?, ?, ?, ?, ?, ?, 'Open', 'emp_005', NULL, ?)
        """,
        (
            tkt_id,
            emp["id"],
            payload.category,
            payload.subject,
            payload.description,
            payload.priority,
            created_at,
        ),
    )
    conn.commit()
    created = dict(conn.execute("SELECT * FROM tickets WHERE id = ?", (tkt_id,)).fetchone())
    conn.close()
    return KekaResponse(data=created, message=f"Ticket {tkt_id} created")


@app.put("/api/v1/helpdesk/tickets/{ticket_id}", response_model=KekaResponse)
def update_ticket(
    ticket_id: str,
    payload: TicketUpdate,
    authorization: Optional[str] = Header(None),
):
    verify_bearer_token(authorization)
    conn = get_connection()
    existing = conn.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
    if not existing:
        conn.close()
        raise HTTPException(status_code=404, detail=f"Ticket '{ticket_id}' not found")

    updates = {k: v for k, v in payload.model_dump().items() if v is not None}
    if updates:
        if "assignedTo" in updates:
            updates["assignedTo"] = resolve_employee_id(conn, updates["assignedTo"], "Assignee")
        set_clause = ", ".join(f"{col} = ?" for col in updates.keys())
        conn.execute(
            f"UPDATE tickets SET {set_clause} WHERE id = ?",
            [*updates.values(), ticket_id],
        )
        conn.commit()

    updated = dict(conn.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone())
    conn.close()
    return KekaResponse(data=updated, message=f"Ticket {ticket_id} updated")
