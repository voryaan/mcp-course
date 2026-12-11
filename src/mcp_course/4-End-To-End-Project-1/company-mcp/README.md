# Company MCP Project

This README walks through setting up the Python environment, preparing the MySQL database, testing the MCP tools, and connecting the server to an LLM with LangChain.

## Set up the Python environment

Run these commands from the project directory:

1. Initialize the project:

   ```bash
   uv init
   ```

2. Create and activate a virtual environment:

   ```bash
   uv venv --python 3.13.9
   source .venv/bin/activate
   ```

3. Add the required dependencies and sync the environment:

   ```bash
   uv add langchain langchain-mcp-adapters langchain-openai langgraph "mcp[cli]" mysql-connector-python python-dotenv streamlit
   uv sync
   ```

4. Confirm that the packages were installed:

   ```bash
   uv run python -c "import langchain, langgraph, streamlit, mysql.connector; print('Installation successful!')"
   ```

## End-to-end project 1

### Install and start MySQL

Download the MySQL Server from [the MySQL downloads page](https://dev.mysql.com/downloads/mysql/?utm_source=chatgpt.com).

Start the server and check its status:

```bash
sudo /usr/local/mysql/support-files/mysql.server start
sudo /usr/local/mysql/support-files/mysql.server status
```

Check the root account password by connecting to MySQL:

```bash
mysql -u root -p
```

Add the MySQL binary directory to your PATH, reload your shell configuration, and check the installed version:

```bash
echo 'export PATH="/usr/local/mysql/bin:$PATH"' >> ~/.zshrc
source ~/.zshrc
mysql --version
```

Download the [MySQL Workbench application](https://dev.mysql.com/downloads/workbench/?utm_source=chatgpt.com).

### Create the MySQL database and tables

In MySQL Workbench, open a new SQL tab and run the following statements.

#### 1. Create the database

```sql
CREATE DATABASE IF NOT EXISTS company_management;

USE company_management;
```

#### 2. Create the departments table

```sql
USE company_management;

CREATE TABLE IF NOT EXISTS departments (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    location VARCHAR(100) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;
```

#### 3. Create the employees table

```sql
USE company_management;

CREATE TABLE IF NOT EXISTS employees (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    email VARCHAR(255) NOT NULL UNIQUE,
    department_id INT NOT NULL,
    manager_id INT NULL,
    job_title VARCHAR(100) NOT NULL,
    salary DECIMAL(12, 2) NOT NULL DEFAULT 0,
    hire_date DATE NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_employee_department
        FOREIGN KEY (department_id)
        REFERENCES departments(id),

    CONSTRAINT fk_employee_manager
        FOREIGN KEY (manager_id)
        REFERENCES employees(id),

    CONSTRAINT chk_employee_salary
        CHECK (salary >= 0),

    INDEX idx_employee_department (department_id),
    INDEX idx_employee_manager (manager_id)
) ENGINE=InnoDB;
```

#### 4. Create the projects table

```sql
USE company_management;

CREATE TABLE IF NOT EXISTS projects (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(150) NOT NULL UNIQUE,
    description TEXT,
    department_id INT NOT NULL,
    budget DECIMAL(14, 2) NOT NULL DEFAULT 0,
    status ENUM('planned', 'active', 'completed', 'on_hold')
        NOT NULL DEFAULT 'planned',
    start_date DATE NULL,
    end_date DATE NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_project_department
        FOREIGN KEY (department_id)
        REFERENCES departments(id),

    CONSTRAINT chk_project_budget
        CHECK (budget >= 0),

    INDEX idx_project_status (status),
    INDEX idx_project_department (department_id)
) ENGINE=InnoDB;
```

#### 5. Create the tasks table

```sql
USE company_management;

CREATE TABLE IF NOT EXISTS tasks (
    id INT AUTO_INCREMENT PRIMARY KEY,
    title VARCHAR(200) NOT NULL,
    description TEXT,
    employee_id INT NOT NULL,
    project_id INT NOT NULL,
    status ENUM('open', 'in_progress', 'completed', 'blocked')
        NOT NULL DEFAULT 'open',
    priority ENUM('low', 'medium', 'high', 'critical')
        NOT NULL DEFAULT 'medium',
    due_date DATE NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    CONSTRAINT fk_task_employee
        FOREIGN KEY (employee_id)
        REFERENCES employees(id),

    CONSTRAINT fk_task_project
        FOREIGN KEY (project_id)
        REFERENCES projects(id),

    INDEX idx_task_employee_status (employee_id, status),
    INDEX idx_task_project (project_id),
    INDEX idx_task_due_date (due_date)
) ENGINE=InnoDB;
```

#### 6. Create the customers table

```sql
USE company_management;

CREATE TABLE IF NOT EXISTS customers (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(150) NOT NULL,
    city VARCHAR(100) NOT NULL,
    email VARCHAR(255) NOT NULL UNIQUE,
    phone VARCHAR(30),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    INDEX idx_customer_city (city)
) ENGINE=InnoDB;
```

#### 7. Create the invoices table

```sql
USE company_management;

CREATE TABLE IF NOT EXISTS invoices (
    id INT AUTO_INCREMENT PRIMARY KEY,
    customer_id INT NOT NULL,
    invoice_number VARCHAR(50) NOT NULL UNIQUE,
    amount DECIMAL(14, 2) NOT NULL,
    status ENUM('unpaid', 'paid', 'overdue')
        NOT NULL DEFAULT 'unpaid',
    issue_date DATE NOT NULL,
    due_date DATE NOT NULL,
    paid_at DATETIME NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_invoice_customer
        FOREIGN KEY (customer_id)
        REFERENCES customers(id),

    CONSTRAINT chk_invoice_amount
        CHECK (amount >= 0),

    INDEX idx_invoice_customer_status (customer_id, status),
    INDEX idx_invoice_due_date (due_date)
) ENGINE=InnoDB;
```

#### 8. Verify that the tables exist

```sql
USE company_management;

SHOW TABLES;
```

### Insert sample data directly into MySQL

#### 1. Insert departments

```sql
USE company_management;

INSERT INTO departments (name, location)
VALUES
    ('Engineering', 'Hyderabad'),
    ('Data Science', 'Bengaluru'),
    ('Finance', 'Hyderabad');
```

Verify the insert:

```sql
SELECT * FROM departments;
```

#### 2. Insert employees

First, insert employees who do not have managers:

```sql
USE company_management;

INSERT INTO employees
    (name, email, department_id, manager_id, job_title, salary, hire_date)
VALUES
    ('Rahul', 'rahul@example.com', 1, NULL,
     'Engineering Manager', 150000, '2024-01-15'),

    ('Priya', 'priya@example.com', 2, NULL,
     'Data Scientist', 120000, '2024-03-10'),

    ('Meera', 'meera@example.com', 3, NULL,
     'Finance Manager', 140000, '2023-11-01');
```

Next, insert an employee who reports to Rahul:

```sql
USE company_management;

INSERT INTO employees
    (name, email, department_id, manager_id, job_title, salary, hire_date)
VALUES
    ('Arjun', 'arjun@example.com', 1, 1,
     'Backend Developer', 90000, '2025-02-01');
```

Verify the employee records:

```sql
USE company_management;

SELECT
    e.id,
    e.name,
    e.email,
    e.job_title,
    d.name AS department,
    m.name AS manager
FROM employees e
JOIN departments d ON d.id = e.department_id
LEFT JOIN employees m ON m.id = e.manager_id
ORDER BY e.id;
```

#### 3. Insert projects

```sql
USE company_management;

INSERT INTO projects
    (name, description, department_id, budget, status, start_date, end_date)
VALUES
    ('Company Portal', 'Internal employee portal', 1,
     750000, 'active', '2026-01-01', '2026-12-31'),

    ('Sales Forecasting', 'Machine learning sales forecast', 2,
     1200000, 'active', '2026-02-01', '2026-11-30'),

    ('Financial Audit', 'Annual financial audit project', 3,
     300000, 'planned', '2026-11-01', '2027-01-31');
```

#### 4. Insert tasks

```sql
USE company_management;

INSERT INTO tasks
    (title, description, employee_id, project_id,
     status, priority, due_date)
VALUES
    ('Build employee API', 'Implement employee endpoints',
     1, 1, 'open', 'high', '2026-11-15'),

    ('Build login page', 'Implement the sign-in interface',
     4, 1, 'in_progress', 'high', '2026-11-10'),

    ('Prepare forecast', 'Build the sales forecasting model',
     2, 2, 'open', 'critical', '2026-11-20'),

    ('Review financial records', 'Review audit sample records',
     3, 3, 'completed', 'medium', '2026-10-20');
```

#### 5. Insert customers

```sql
USE company_management;

INSERT INTO customers (name, city, email, phone)
VALUES
    ('Acme Technologies', 'Hyderabad',
     'billing@acme.example', '+91-9000000001'),

    ('Northstar Retail', 'Mumbai',
     'finance@northstar.example', '+91-9000000002'),

    ('Greenfield Systems', 'Hyderabad',
     'accounts@greenfield.example', '+91-9000000003');
```

#### 6. Insert invoices

```sql
USE company_management;

INSERT INTO invoices
    (customer_id, invoice_number, amount, status, issue_date, due_date)
VALUES
    (1, 'INV-1001', 150000, 'unpaid', '2026-10-01', '2026-11-05'),
    (1, 'INV-1002', 85000, 'paid', '2026-09-01', '2026-10-01'),
    (2, 'INV-1003', 220000, 'overdue', '2026-08-15', '2026-09-15'),
    (3, 'INV-1004', 95000, 'unpaid', '2026-10-05', '2026-11-12');
```

#### 7. Verify the sample data

```sql
USE company_management;

SELECT COUNT(*) AS department_count FROM departments;
SELECT COUNT(*) AS employee_count FROM employees;
SELECT COUNT(*) AS project_count FROM projects;
SELECT COUNT(*) AS task_count FROM tasks;
SELECT COUNT(*) AS customer_count FROM customers;
SELECT COUNT(*) AS invoice_count FROM invoices;
```

### Create a dedicated MySQL user for the MCP application

```sql
CREATE USER IF NOT EXISTS 'mcp_app'@'localhost'
IDENTIFIED BY 'root';

GRANT SELECT, INSERT, UPDATE
ON company_management.*
TO 'mcp_app'@'localhost';

FLUSH PRIVILEGES;
```

### Set up the Python MCP project

#### 1. Create the project files

```text
company-mcp/
├── .venv/
├── .env
├── .gitignore
├── db.py
├── server.py
└── test_server.py
```

#### 2. Configure `.env`

```dotenv
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_DATABASE=company_management
MYSQL_USER=mcp_app
MYSQL_PASSWORD=root
```

### 8. Create `db.py`: the Python-to-MySQL connection layer

1. Create `db.py` to provide the Python-to-MySQL connection layer.
2. Create `check_mysql.py`, then run it:

   ```bash
   python check_mysql.py
   ```

### 9. Create `server.py`: expose MySQL operations as MCP tools

Start the MCP Inspector:

```bash
mcp dev server.py
```

### Test the database operations through MCP

#### Test 1: Read departments

#### Test 2: Read employees with their departments and managers

Try these inputs:

```json
{
  "department": "Engineering"
}
```

```json
{
  "city": "Hyderabad"
}
```

#### Test 3: Search projects by budget

Call `search_projects` with:

```json
{
  "status": "active",
  "min_budget": 500000
}
```

#### Test 4: Find unpaid invoices for Hyderabad customers

Call `list_unpaid_invoices` with:

```json
{
  "city": "Hyderabad"
}
```

#### Test 5: Calculate the outstanding amount for each customer

Call `invoice_summary_by_customer`.

#### Test 6: Create an employee through MCP

Call `create_employee` with:

```json
{
  "name": "Vikram",
  "email": "vikram@example.com",
  "department_name": "Engineering",
  "job_title": "Backend Developer",
  "salary": 95000,
  "manager_name": "Rahul",
  "hire_date": "2026-10-22"
}
```

Then call `list_employees` again. To verify the insertion independently in MySQL Workbench, run:

```sql
SELECT
    e.id,
    e.name,
    e.email,
    d.name AS department,
    m.name AS manager
FROM employees e
JOIN departments d ON d.id = e.department_id
LEFT JOIN employees m ON m.id = e.manager_id
WHERE e.email = 'vikram@example.com';
```

#### Test 7: Create a new project

Call `create_project`.

#### Test 8: Assign a task to an employee

Call `create_task` with:

```json
{
  "title": "Build customer segmentation model",
  "assignee_name": "Priya",
  "project_name": "Customer Analytics Platform",
  "description": "Build a customer segmentation model",
  "priority": "high",
  "due_date": "2026-11-25"
}
```

Then call `list_tasks` with:

```json
{
  "assignee_name": "Priya",
  "project_name": "Customer Analytics Platform"
}
```

#### Test 9: Update the task status

Call `update_task_status` using the task ID returned by the previous call:

```json
{
  "task_id": 5,
  "status": "in_progress"
}
```

### 13. Connect the MCP server to an LLM using LangChain

1. Create `ai_assistant.py`.
2. Run the AI assistant:

   ```bash
   uv run python server.py
   ```

   In a new terminal, start the Streamlit app:

   ```bash
   streamlit run streamlit_app.py
   ```
