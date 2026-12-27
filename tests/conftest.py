import os
import sys
from datetime import date

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from hr.access import resolve_caller  # noqa: E402
from hr.audit import AuditLog  # noqa: E402
from hr.data.repository import SqliteRepository  # noqa: E402
from hr.registry import ToolRunner  # noqa: E402

AS_OF = date(2026, 12, 15)
DANISH = "danishe7@mohitdel7outlook.onmicrosoft.com"        # EMP-0032, IT, employee
APPROVER = "approver@mohitdel7outlook.onmicrosoft.com"      # EMP-0039, Danish's manager
HR_HEAD = "hr.director@example.com"                          # EMP-0001, Director of HR


@pytest.fixture(scope="session")
def repo():
    return SqliteRepository()


@pytest.fixture
def runner(repo, tmp_path):
    return ToolRunner(repo, AS_OF, AuditLog(str(tmp_path / "audit.db")))


@pytest.fixture(scope="session")
def danish(repo):
    return resolve_caller(repo, DANISH)


@pytest.fixture(scope="session")
def approver(repo):
    return resolve_caller(repo, APPROVER)


@pytest.fixture(scope="session")
def hr_head(repo):
    return resolve_caller(repo, HR_HEAD)
