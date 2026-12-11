import os
import re
import secrets
from datetime import date
from decimal import Decimal, InvalidOperation

from db import execute_insert, execute_update, fetch_all, fetch_one
from dotenv import load_dotenv

# from mcp.server import MCPServer
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.settings import AuthSettings

# from mcp.server.mcpserver import MCPServer
from mcp.server.fastmcp import FastMCP
from pydantic import AnyHttpUrl

# -----------
# Create the MCP server
# -----------

load_dotenv()

MCP_URL = os.getenv("MCP_URL", "http://127.0.0.1:8000/mcp")


MCP_BEARER_TOKEN = os.getenv("MCP_BEARER_TOKEN")


class StaticTokenVerifier(TokenVerifier):
    async def verify_token(
        self,
        token: str,
    ) -> AccessToken | None:
        if not secrets.compare_digest(
            token,
            MCP_BEARER_TOKEN,
        ):
            return None

        return AccessToken(
            token=token,
            client_id="company-streamlit-client",
            scopes=["company:access"],
            resource=MCP_URL,
        )


mcp = FastMCP(
    "Company Management",
    token_verifier=StaticTokenVerifier(),
    auth=AuthSettings(
        issuer_url=AnyHttpUrl("https://auth.example.com"),
        resource_server_url=AnyHttpUrl(MCP_URL),
        required_scopes=["company:access"],
        validate_token_resource=True,
    ),
)

ASSISTANT_GUIDELINES = """
Company Management MCP Assistant Guidelines

Purpose:
Help users retrieve and manage company information through the available
Company Management MCP tools.

Available information:
- Departments and office locations
- Employees, job titles, salaries, hire dates, and managers
- Projects, budgets, departments, dates, and statuses
- Tasks, assignees, priorities, due dates, and statuses
- Customers and their contact information
- Invoices, payment statuses, due dates, and outstanding balances

Usage guidance:
- Use the relevant MCP tool to retrieve database information.
- Treat returned database records as the source of truth.
- Do not invent employee, project, task, customer, or invoice information.
- If a tool returns no records, clearly say no matching records were found.
- Report tool errors accurately; never claim an operation succeeded if it failed.
- Format lists and financial summaries clearly.
- For invoice summaries, distinguish total billed, total paid, and outstanding.
- Creating employees, projects, or tasks and updating task status modify data.
  Follow the AI host application's confirmation and authorization policies
  before making such changes. This text alone does not enforce approval.
"""

# -----------
# Common validation helpers
# -----------


def required_text(value: str, field: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError(f"{field} cannot be empty.")
    return value


def validate_email(email: str) -> str:
    email = required_text(email, "email").lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Invalid email address.")
    return email


def validate_date(value: str | None, field: str) -> str | None:
    if value is None or value == "":
        return None
    try:
        date.fromisoformat(value)
    except ValueError:
        raise ValueError(f"{field} must be a valid YYYY-MM-DD date.")
    return value


def validate_budget(value: float) -> Decimal:
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError("Amount must be a valid number.")
    if not amount.is_finite() or amount < 0:
        raise ValueError("Amount must be a finite, non-negative amount.")
    return amount


# ----------
# 1. Departments
# ----------


@mcp.tool()
def list_departments() -> list[dict]:
    """List company departments and office locations from MySQL."""
    return fetch_all("""
        SELECT id, name, location, created_at
        FROM departments
        ORDER BY name
        """)


# ---------
# 2. Employees
# ----------
@mcp.tool()
def list_employees(
    department: str | None = None,
    city: str | None = None,
) -> list[dict]:
    """List employees, optionally filtered by department or office city.

    Use for questions about employees, job titles, salaries, managers,
    departments, or office locations. Filters are optional.
    """
    sql = """
        SELECT
            e.id,
            e.name,
            e.email,
            e.job_title,
            e.salary,
            e.hire_date,
            d.name AS department,
            d.location AS office_location,
            manager.name AS manager
        FROM employees e
        JOIN departments d ON d.id = e.department_id
        LEFT JOIN employees manager ON manager.id = e.manager_id
        WHERE 1 = 1
    """
    params = []

    if department:
        sql += " AND LOWER(d.name) = LOWER(%s)"
        params.append(department.strip())

    if city:
        sql += " AND LOWER(d.location) = LOWER(%s)"
        params.append(city.strip())

    sql += " ORDER BY e.name"
    return fetch_all(sql, tuple(params))


# ----------
# 3. Create Employee
# ----------


@mcp.tool()
def create_employee(
    name: str,
    email: str,
    department_name: str,
    job_title: str,
    salary: float,
    manager_name: str | None = None,
    hire_date: str | None = None,
) -> dict:
    """Create an employee in an existing department.

    Required: name, email, department_name, job_title, salary.
    Optional: manager_name and hire_date (YYYY-MM-DD).
    This operation inserts a record into MySQL.
    """
    name = required_text(name, "name")
    email = validate_email(email)
    department_name = required_text(department_name, "department_name")
    job_title = required_text(job_title, "job_title")
    hire_date = validate_date(hire_date, "hire_date")

    try:
        salary_amount = Decimal(str(salary))
    except (InvalidOperation, ValueError):
        raise ValueError("Salary must be a valid number.")

    if not salary_amount.is_finite() or salary_amount < 0:
        raise ValueError("Salary must be a finite, non-negative amount.")

    department = fetch_one(
        """
        SELECT id FROM departments
        WHERE LOWER(name) = LOWER(%s)
        """,
        (department_name,),
    )
    if department is None:
        raise ValueError(f"Department '{department_name}' does not exist.")

    manager_id = None
    if manager_name:
        manager = fetch_one(
            """
            SELECT id FROM employees
            WHERE LOWER(name) = LOWER(%s)
            """,
            (manager_name.strip(),),
        )
        if manager is None:
            raise ValueError(f"Manager '{manager_name}' does not exist.")
        manager_id = manager["id"]

    employee_id = execute_insert(
        """
        INSERT INTO employees
            (name, email, department_id, manager_id,
             job_title, salary, hire_date)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (
            name,
            email,
            department["id"],
            manager_id,
            job_title,
            salary_amount,
            hire_date,
        ),
    )

    return fetch_one(
        """
        SELECT
            e.id,
            e.name,
            e.email,
            e.job_title,
            e.salary,
            e.hire_date,
            d.name AS department,
            manager.name AS manager
        FROM employees e
        JOIN departments d ON d.id = e.department_id
        LEFT JOIN employees manager ON manager.id = e.manager_id
        WHERE e.id = %s
        """,
        (employee_id,),
    )


# ---------
# 4. Projects
# ----------


@mcp.tool()
def search_projects(
    status: str | None = None,
    min_budget: float | None = None,
    department: str | None = None,
) -> list[dict]:
    """Search projects by status, minimum budget, or department.

    Valid statuses: planned, active, completed, on_hold.
    """
    allowed_statuses = {"planned", "active", "completed", "on_hold"}
    if status:
        status = status.strip().lower()
        if status not in allowed_statuses:
            raise ValueError("status must be planned, active, completed, or on_hold.")

    budget = None
    if min_budget is not None:
        budget = validate_budget(min_budget)

    sql = """
        SELECT
            p.id,
            p.name,
            p.description,
            d.name AS department,
            p.budget,
            p.status,
            p.start_date,
            p.end_date
        FROM projects p
        JOIN departments d ON d.id = p.department_id
        WHERE 1 = 1
    """
    params = []

    if status:
        sql += " AND p.status = %s"
        params.append(status)
    if budget is not None:
        sql += " AND p.budget >= %s"
        params.append(budget)
    if department:
        sql += " AND LOWER(d.name) = LOWER(%s)"
        params.append(department.strip())

    sql += " ORDER BY p.budget DESC"
    return fetch_all(sql, tuple(params))


# --------
# 5. Create project
# ---------


@mcp.tool()
def create_project(
    name: str,
    department_name: str,
    budget: float,
    description: str = "",
    status: str = "planned",
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict:
    """Create a project in an existing department.

    Valid statuses: planned, active, completed, on_hold.
    Dates must use YYYY-MM-DD. This operation inserts into MySQL.
    """
    name = required_text(name, "name")
    department_name = required_text(department_name, "department_name")
    start_date = validate_date(start_date, "start_date")
    end_date = validate_date(end_date, "end_date")
    budget = validate_budget(budget)

    if start_date and end_date and end_date < start_date:
        raise ValueError("end_date cannot be earlier than start_date.")

    allowed_statuses = {"planned", "active", "completed", "on_hold"}
    status = status.strip().lower()
    if status not in allowed_statuses:
        raise ValueError("Invalid project status.")

    department = fetch_one(
        "SELECT id FROM departments WHERE LOWER(name) = LOWER(%s)",
        (department_name,),
    )
    if department is None:
        raise ValueError(f"Department '{department_name}' does not exist.")

    project_id = execute_insert(
        """
        INSERT INTO projects
            (name, description, department_id, budget,
             status, start_date, end_date)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (
            name,
            description.strip(),
            department["id"],
            budget,
            status,
            start_date,
            end_date,
        ),
    )
    return fetch_one(
        """
        SELECT p.id, p.name, p.description, d.name AS department,
               p.budget, p.status, p.start_date, p.end_date
        FROM projects p
        JOIN departments d ON d.id = p.department_id
        WHERE p.id = %s
        """,
        (project_id,),
    )


# ----------
# 6. Tasks
# ----------
@mcp.tool()
def list_tasks(
    assignee_name: str | None = None,
    status: str | None = None,
    project_name: str | None = None,
    priority: str | None = None,
) -> list[dict]:
    """List tasks filtered by assignee, status, project, or priority.

    Valid statuses: open, in_progress, completed, blocked.
    Valid priorities: low, medium, high, critical.
    """

    statuses = {"open", "in_progress", "completed", "blocked"}
    priorities = {"low", "medium", "high", "critical"}

    if status:
        status = status.strip().lower()
        if status not in statuses:
            raise ValueError("Invalid task status.")

    if priority:
        priority = priority.strip().lower()
        if priority not in priorities:
            raise ValueError("Invalid task priority.")

    sql = """
        SELECT
            t.id,
            t.title,
            t.description,
            e.name AS assignee,
            p.name AS project,
            t.status,
            t.priority,
            t.due_date,
            t.created_at,
            t.updated_at
        FROM tasks t
        JOIN employees e ON e.id = t.employee_id
        JOIN projects p ON p.id = t.project_id
        WHERE 1 = 1
    """

    params = []

    if assignee_name:
        sql += " AND LOWER(e.name) = LOWER(%s)"
        params.append(assignee_name.strip())

    if status:
        sql += " AND t.status = %s"
        params.append(status)

    if project_name:
        sql += " AND LOWER(p.name) = LOWER(%s)"
        params.append(project_name.strip())

    if priority:
        sql += " AND t.priority = %s"
        params.append(priority)

    sql += " ORDER BY t.due_date, t.id"
    return fetch_all(sql, tuple(params))


@mcp.tool()
def create_task(
    title: str,
    assignee_name: str,
    project_name: str,
    description: str = "",
    priority: str = "medium",
    due_date: str | None = None,
) -> dict:
    """Create an open task for an existing employee and project.

    Required: title, assignee_name, project_name.
    Optional: description, priority, due_date (YYYY-MM-DD).
    Valid priorities: low, medium, high, critical.
    """

    title = required_text(title, "title")
    assignee_name = required_text(assignee_name, "assignee_name")
    project_name = required_text(project_name, "project_name")
    due_date = validate_date(due_date, "due_date")

    allowed_priorities = {"low", "medium", "high", "critical"}

    priority = priority.strip().lower()
    if priority not in allowed_priorities:
        raise ValueError("Invalid task priority.")

    employee = fetch_one(
        "SELECT id FROM employees WHERE LOWER(name) = LOWER(%s)",
        (assignee_name,),
    )

    project = fetch_one(
        "SELECT id FROM projects WHERE LOWER(name) = LOWER(%s)",
        (project_name,),
    )

    if project is None:
        raise ValueError(f"Project '{project_name}' does not exist.")

    task_id = execute_insert(
        """
        INSERT INTO tasks
            (title, description, employee_id, project_id,
             status, priority, due_date)
        VALUES (%s, %s, %s, %s, 'open', %s, %s)
        """,
        (
            title,
            description.strip(),
            employee["id"],
            project["id"],
            priority,
            due_date,
        ),
    )

    return fetch_one(
        """
        SELECT
            t.id,
            t.title,
            t.description,
            e.name AS assignee,
            p.name AS project,
            t.status,
            t.priority,
            t.due_date
        FROM tasks t
        JOIN employees e ON e.id = t.employee_id
        JOIN projects p ON p.id = t.project_id
        WHERE t.id = %s
        """,
        (task_id,),
    )


@mcp.tool()
def update_task_status(task_id: int, status: str) -> dict:
    """Update an existing task's status.

    Valid statuses: open, in_progress, completed, blocked.
    This operation modifies an existing MySQL record.
    """
    allowed = {"open", "in_progress", "completed", "blocked"}
    status = status.strip().lower()
    if status not in allowed:
        raise ValueError("Invalid task status.")
    affected = execute_update(
        "UPDATE tasks SET status = %s WHERE id = %s",
        (status, task_id),
    )

    if affected == 0:
        existing = fetch_one("SELECT id FROM tasks WHERE id = %s", (task_id,))
        if existing is None:
            raise ValueError(f"Task {task_id} does not exist.")

    return fetch_one(
        """
        SELECT t.id, t.title, t.status, t.priority,
               e.name AS assignee, p.name AS project
        FROM tasks t
        JOIN employees e ON e.id = t.employee_id
        JOIN projects p ON p.id = t.project_id
        WHERE t.id = %s
        """,
        (task_id,),
    )


# ---------
# 7. Customers
# ---------
@mcp.tool()
def list_customers(city: str | None = None) -> list[dict]:
    """List customers, optionally filtered by city."""
    sql = """
        SELECT id, name, city, email, phone, created_at
        FROM customers
        WHERE 1 = 1
    """
    params = []
    if city:
        sql += " AND LOWER(city) = LOWER(%s)"
        params.append(city.strip())

    sql += " ORDER BY name"
    return fetch_all(sql, tuple(params))


# --------
# 8. Invoices
# --------


@mcp.tool()
def list_unpaid_invoices(city: str | None = None) -> list[dict]:
    """List unpaid and overdue invoices, optionally filtered by customer city."""
    sql = """
        SELECT
            i.id,
            i.invoice_number,
            c.name AS customer,
            c.city,
            i.amount,
            i.status,
            i.issue_date,
            i.due_date
        FROM invoices i
        JOIN customers c ON c.id = i.customer_id
        WHERE i.status IN ('unpaid', 'overdue')
    """
    params = []
    if city:
        sql += " AND LOWER(c.city) = LOWER(%s)"
        params.append(city.strip())

    sql += " ORDER BY i.due_date"
    return fetch_all(sql, tuple(params))


@mcp.tool()
def invoice_summary_by_customer() -> list[dict]:
    """Calculate total billed, total paid, and outstanding amounts per customer.

    Outstanding includes invoices with unpaid or overdue status.
    """
    return fetch_all("""
        SELECT
            c.id AS customer_id,
            c.name AS customer,
            c.city,
            COALESCE(SUM(i.amount), 0) AS total_billed,
            COALESCE(
                SUM(CASE WHEN i.status = 'paid' THEN i.amount ELSE 0 END), 0
            ) AS total_paid,
            COALESCE(
                SUM(
                    CASE
                        WHEN i.status IN ('unpaid', 'overdue') THEN i.amount
                        ELSE 0
                    END
                ), 0
            ) AS outstanding_amount
        FROM customers c
        LEFT JOIN invoices i ON i.customer_id = c.id
        GROUP BY c.id, c.name, c.city
        ORDER BY outstanding_amount DESC
        """)


# ----------
# MCP Resources
# ---------
@mcp.resource("company://overview")
def company_overview() -> str:
    """Describe the company database and available information."""
    return """
    Company Management Database

    Departments: departments and office locations.
    Employees: employee information, job titles, salaries and managers.
    Projects: descriptions, budgets, departments and statuses.
    Tasks: assignments, priorities, due dates and task statuses.
    Customers: customer names, contact information and cities.
    Invoices: billing amounts, due dates and payment statuses.

    Use the available tools to query or modify records as appropriate.
    """


@mcp.resource("company://assistant-guidelines")
def assistant_guidelines() -> str:
    """Provide guidelines for an AI client using Company Management MCP tools.

    A compatible client can read this resource, but it is not automatically
    injected into an LLM system prompt by the MCP server.
    """
    return ASSISTANT_GUIDELINES


@mcp.resource("company://schema")
def company_schema() -> str:
    """Return the MySQL table and column definitions for known tables."""
    tables = [
        "departments",
        "employees",
        "projects",
        "tasks",
        "customers",
        "invoices",
    ]
    result = []
    for table in tables:
        # Table names come from the fixed allowlist above.
        rows = fetch_all(f"SHOW COLUMNS FROM `{table}`")
        columns = ", ".join(f"{row['Field']} ({row['Type']})" for row in rows)
        result.append(f"{table}: {columns}")
    return "\n".join(result)


# ----------
# Run the MCP server
# ----------

if __name__ == "__main__":
    # mcp.run(transport="stdio")
    # mcp.run(transport="streamable-http", host="127.0.0.1", port=8000)
    mcp.run(transport="streamable-http")
