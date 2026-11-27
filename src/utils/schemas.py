from pydantic import BaseModel, Field
from typing import Optional, List, Any, Literal
from datetime import date


# --- Keka Standard Response Wrapper ---
class KekaResponse(BaseModel):
    succeeded: bool = True
    message: Optional[str] = "Success"
    errors: Optional[List[str]] = None
    data: Any = None


# --- Employees (/api/v1/hris/employees) ---
class EmployeeCreate(BaseModel):
    employeeNumber: Optional[str] = Field(
        None, description="Optional employee code (auto-generated as EMP-XXX if omitted)"
    )
    firstName: str
    lastName: str
    displayName: Optional[str] = None
    email: str
    mobileNumber: Optional[str] = None
    department: str
    jobTitle: str
    location: str = "Bengaluru"
    reportingManagerId: Optional[str] = None
    dateJoined: date        # FastAPI auto-validates YYYY-MM-DD
    employmentStatus: Literal["Working", "Probation", "Notice Period", "Relieved"] = "Working"


class EmployeeUpdate(BaseModel):
    department: Optional[str] = None
    jobTitle: Optional[str] = None
    location: Optional[str] = None
    mobileNumber: Optional[str] = None
    reportingManagerId: Optional[str] = None
    employmentStatus: Optional[Literal["Working", "Probation", "Notice Period", "Relieved"]] = None
    lastWorkingDay: Optional[date] = None


# --- Leaves (/api/v1/time/leaverequests) ---
# Keka Enums: Status: 0=Pending, 1=Approved, 2=Rejected, 3=Cancelled
class LeaveRequestCreate(BaseModel):
    employeeId: str
    requestedBy: str
    fromDate: date          # FastAPI auto-validates YYYY-MM-DD
    toDate: date            # FastAPI auto-validates YYYY-MM-DD
    fromSession: Literal[0, 1] = Field(0, description="0=FirstHalf, 1=SecondHalf")
    toSession: Literal[0, 1] = Field(1, description="0=FirstHalf, 1=SecondHalf")
    leaveTypeId: Literal["lt_casual", "lt_sick", "lt_earned"]
    reason: str
    note: Optional[str] = None


class LeaveActionUpdate(BaseModel):
    status: Literal[1, 2, 3] = Field(..., description="1=Approved, 2=Rejected, 3=Cancelled")
    cancelRejectReason: Optional[str] = None


# --- Helpdesk Tickets (/api/v1/helpdesk/tickets) ---
class TicketCreate(BaseModel):
    employeeId: str
    category: Literal["IT Hardware", "Access & ID", "Payroll", "Facilities", "Software"]
    subject: str
    description: str
    priority: Literal["Low", "Medium", "High", "Urgent"] = "Medium"


class TicketUpdate(BaseModel):
    status: Optional[Literal["Open", "In Progress", "Resolved", "Closed"]] = None
    assignedTo: Optional[str] = None
    resolutionNote: Optional[str] = None

