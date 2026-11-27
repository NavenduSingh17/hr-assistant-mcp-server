from pathlib import Path
import sqlite3

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = str(BASE_DIR / "mock_keka_db.db")

def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn

def init_and_seed_db() -> None:
    conn = get_connection()
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS employees (
            id TEXT PRIMARY KEY,
            employeeNumber TEXT UNIQUE NOT NULL,
            firstName TEXT NOT NULL,
            lastName TEXT NOT NULL,
            displayName TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            mobileNumber TEXT,
            department TEXT NOT NULL,
            jobTitle TEXT NOT NULL,
            location TEXT NOT NULL,
            reportingManagerId TEXT,
            dateJoined TEXT NOT NULL,
            employmentStatus TEXT NOT NULL,
            lastWorkingDay TEXT
        );

        CREATE TABLE IF NOT EXISTS leave_balances (
            id TEXT PRIMARY KEY,
            employeeId TEXT NOT NULL,
            leaveTypeId TEXT NOT NULL,
            leaveTypeName TEXT NOT NULL,
            availableBalance REAL NOT NULL,
            consumedLeaves REAL NOT NULL,
            FOREIGN KEY (employeeId) REFERENCES employees(id)
        );

        CREATE TABLE IF NOT EXISTS leave_requests (
            id TEXT PRIMARY KEY,
            employeeId TEXT NOT NULL,
            requestedBy TEXT NOT NULL,
            fromDate TEXT NOT NULL,
            toDate TEXT NOT NULL,
            fromSession INTEGER NOT NULL,
            toSession INTEGER NOT NULL,
            leaveTypeId TEXT NOT NULL,
            reason TEXT NOT NULL,
            note TEXT,
            status INTEGER NOT NULL DEFAULT 0,
            cancelRejectReason TEXT,
            createdAt TEXT NOT NULL,
            FOREIGN KEY (employeeId) REFERENCES employees(id)
        );

        CREATE TABLE IF NOT EXISTS tickets (
            id TEXT PRIMARY KEY,
            employeeId TEXT NOT NULL,
            category TEXT NOT NULL,
            subject TEXT NOT NULL,
            description TEXT NOT NULL,
            priority TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Open',
            assignedTo TEXT,
            resolutionNote TEXT,
            createdAt TEXT NOT NULL,
            FOREIGN KEY (employeeId) REFERENCES employees(id)
        );
        """
    )

    existing = cur.execute("SELECT COUNT(*) FROM employees").fetchone()[0]
    if existing == 0:
        employees = [
            ("emp_001", "EMP-001", "Vikram", "Mehta", "Vikram Mehta", "vikram.mehta@example.com", "+91-9899999901", "Engineering", "VP of Engineering", "Bengaluru", None, "2022-03-15", "Working", None),
            ("emp_002", "EMP-002", "Ananya", "Rao", "Ananya Rao", "ananya.rao@example.com", "+91-9899999902", "Human Resources", "HR Manager", "Bengaluru", None, "2022-06-01", "Working", None),
            ("emp_003", "EMP-003", "Rohan", "Desai", "Rohan Desai", "rohan.desai@example.com", "+91-9899999903", "Engineering", "Senior Backend Engineer", "Bengaluru", "emp_001", "2023-01-10", "Working", None),
            ("emp_004", "EMP-004", "Priya", "Nair", "Priya Nair", "priya.nair@example.com", "+91-9899999904", "Product", "Product Manager", "Mumbai", "emp_001", "2023-08-21", "Working", None),
            ("emp_005", "EMP-005", "Karthik", "Iyer", "Karthik Iyer", "karthik.iyer@example.com", "+91-9899999905", "IT Operations", "IT Systems Lead", "Bengaluru", "emp_002", "2023-02-14", "Working", None),
        ]
        cur.executemany(
            """
            INSERT INTO employees (
                id, employeeNumber, firstName, lastName, displayName, email,
                mobileNumber, department, jobTitle, location, reportingManagerId,
                dateJoined, employmentStatus, lastWorkingDay
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            employees,
        )

        leave_balances = [
            ("lb_001", "emp_001", "lt_casual", "Casual Leave", 12.0, 0.0),
            ("lb_002", "emp_001", "lt_sick", "Sick Leave", 12.0, 0.0),
            ("lb_003", "emp_001", "lt_earned", "Earned Leave", 18.0, 0.0),
            ("lb_004", "emp_002", "lt_casual", "Casual Leave", 11.0, 1.0),
            ("lb_005", "emp_002", "lt_sick", "Sick Leave", 12.0, 0.0),
            ("lb_006", "emp_002", "lt_earned", "Earned Leave", 16.0, 2.0),
            ("lb_007", "emp_003", "lt_casual", "Casual Leave", 8.0, 4.0),
            ("lb_008", "emp_003", "lt_sick", "Sick Leave", 10.0, 2.0),
            ("lb_009", "emp_003", "lt_earned", "Earned Leave", 15.0, 0.0),
            ("lb_010", "emp_004", "lt_casual", "Casual Leave", 10.0, 2.0),
            ("lb_011", "emp_004", "lt_sick", "Sick Leave", 9.0, 3.0),
            ("lb_012", "emp_004", "lt_earned", "Earned Leave", 12.0, 3.0),
            ("lb_013", "emp_005", "lt_casual", "Casual Leave", 10.0, 2.0),
            ("lb_014", "emp_005", "lt_sick", "Sick Leave", 12.0, 0.0),
            ("lb_015", "emp_005", "lt_earned", "Earned Leave", 15.0, 0.0),
        ]
        cur.executemany(
            """
            INSERT INTO leave_balances (
                id, employeeId, leaveTypeId, leaveTypeName, availableBalance, consumedLeaves
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            leave_balances,
        )

        leave_requests = [
            ("LR-001", "emp_003", "emp_003", "2026-12-04", "2026-12-05", 0, 1, "lt_casual", "Attending family wedding in Pune", None, 0, None, "2026-11-20T10:30:00Z"),
            ("LR-002", "emp_004", "emp_004", "2026-11-27", "2026-11-27", 0, 1, "lt_sick", "Dental appointment", None, 0, None, "2026-11-22T09:15:00Z"),
            ("LR-003", "emp_005", "emp_005", "2026-11-10", "2026-11-11", 0, 1, "lt_casual", "Personal travel", None, 1, None, "2026-11-01T14:00:00Z"),
        ]
        cur.executemany(
            """
            INSERT INTO leave_requests (
                id, employeeId, requestedBy, fromDate, toDate, fromSession, toSession,
                leaveTypeId, reason, note, status, cancelRejectReason, createdAt
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            leave_requests,
        )

        tickets = [
            ("TKT-001", "emp_003", "IT Hardware", "External monitor flickering", "Dell 27-inch monitor disconnects intermittently via USB-C.", "Medium", "Open", "emp_005", None, "2026-11-21T11:00:00Z"),
            ("TKT-002", "emp_004", "Access & ID", "VPN access for staging cluster", "Need production-read VPN profile enabled.", "High", "In Progress", "emp_005", None, "2026-11-22T15:20:00Z"),
            ("TKT-003", "emp_003", "Payroll", "Tax declaration proof upload issue", "Portal throws timeout when uploading HRA receipts.", "Low", "Resolved", "emp_002", "Increased upload limit and verified receipt.", "2026-11-18T16:45:00Z"),
        ]
        cur.executemany(
            """
            INSERT INTO tickets (
                id, employeeId, category, subject, description, priority,
                status, assignedTo, resolutionNote, createdAt
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            tickets,
        )

    conn.commit()
    conn.close()


if __name__ == "__main__":
    init_and_seed_db()
    print(f"Database initialized and seeded at {DB_PATH}")
