"""HR tool API. Thin routes over hr.registry.ToolRunner; all logic lives in hr.tools."""
from __future__ import annotations

from functools import lru_cache
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from ..access import AccessDenied, UnknownUser
from ..audit import AuditLog
from ..config import get_settings
from ..data.repository import DatabricksRepository, SqliteRepository
from ..registry import ToolRunner, parse_aliases
from .auth import AuthError, Authenticator

app = FastAPI(title="Northgate HR tools", version="0.1.0",
              description="Read-only HR tools with Entra sign-in and role-based access. Salaries are never returned.")
bearer = HTTPBearer(auto_error=False)


@lru_cache
def get_runner() -> ToolRunner:
    s = get_settings()
    if s.data_backend == "databricks":
        repo = DatabricksRepository(s.databricks_host, s.databricks_http_path, s.databricks_token,
                                    s.databricks_catalog, s.databricks_schema)
    else:
        repo = SqliteRepository()
    return ToolRunner(repo, s.hr_as_of, AuditLog(s.audit_db), parse_aliases(s.email_aliases))


@lru_cache
def get_authenticator() -> Authenticator:
    s = get_settings()
    return Authenticator(s.auth_mode, s.entra_tenant_id, s.entra_api_client_id, s.demo_user)


def current_email(creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer),
                  x_demo_user: Optional[str] = Header(default=None),
                  auth: Authenticator = Depends(get_authenticator)) -> str:
    try:
        return auth.email(creds.credentials if creds else None, x_demo_user)
    except AuthError as e:
        raise HTTPException(e.status, e.detail)


def call(email: str, tool: str, **args):
    try:
        return get_runner().run(email, tool, args)
    except (AccessDenied, UnknownUser) as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/v1/me", tags=["self-service"])
def me(email: str = Depends(current_email)):
    return call(email, "my_profile")


@app.get("/v1/leave", tags=["leave"])
def leave(employee_id: Optional[str] = None, email: str = Depends(current_email)):
    return call(email, "leave_summary", employee_id=employee_id)


@app.get("/v1/team/leave", tags=["leave"])
def team(status: str = "Pending", email: str = Depends(current_email)):
    return call(email, "team_leave", status=status)


class LeaveCheck(BaseModel):
    start_date: str = Field(description="YYYY-MM-DD")
    working_days: int = Field(ge=1, le=60)
    leave_type: str = "Annual"
    employee_id: Optional[str] = None


@app.post("/v1/leave/check", tags=["leave"])
def leave_check(body: LeaveCheck, email: str = Depends(current_email)):
    return call(email, "check_leave_request", **body.model_dump())


@app.get("/v1/workforce/headcount", tags=["workforce"])
def headcount(dept_id: Optional[str] = None, email: str = Depends(current_email)):
    return call(email, "headcount", dept_id=dept_id)


@app.get("/v1/workforce/vacancies", tags=["workforce"])
def vacancies(dept_id: Optional[str] = None, min_days_open: Optional[int] = None, email: str = Depends(current_email)):
    return call(email, "vacancies", dept_id=dept_id, min_days_open=min_days_open)


@app.get("/v1/budget/variance", tags=["budget"])
def budget(dept_id: Optional[str] = None, quarter: Optional[str] = None, category: Optional[str] = None,
           group_by: str = "department", email: str = Depends(current_email)):
    return call(email, "budget_variance", dept_id=dept_id, quarter=quarter, category=category, group_by=group_by)


@app.get("/v1/grades/{grade}", tags=["workforce"])
def grade(grade: str, email: str = Depends(current_email)):
    return call(email, "salary_band", grade=grade)


@app.get("/v1/compliance/{check}", tags=["compliance"])
def compliance(check: str, email: str = Depends(current_email)):
    return call(email, "compliance_issues", check=check)
