import os
from contextlib import contextmanager

import mysql.connector
from dotenv import load_dotenv

load_dotenv()


@contextmanager
def get_connection():
    """Open a MySQL connection and always close it."""

    conn = mysql.connector.connect(
        host=os.getenv("MYSQL_HOST", "127.0.0.1"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        database=os.getenv("MYSQL_DATABASE", "company_management"),
        user=os.getenv("MYSQL_USER", "root"),
        password=os.getenv("MYSQL_PASSWORD"),
        connection_timeout=10,
    )

    try:
        yield conn
    finally:
        conn.close()


def fetch_all(sql: str, params: tuple = ()) -> list[dict]:
    """Execute a read query and return dictionaries."""

    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(sql, params)
            return cursor.fetchall()
        finally:
            cursor.close()


def fetch_one(sql: str, params: tuple = ()) -> dict | None:
    """Execute a read query and return one dictionary."""

    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(sql, params)
            return cursor.fetchone()
        finally:
            cursor.close()


def execute_insert(sql: str, params: tuple = ()) -> int:
    """Insert a record and return its generated ID."""

    with get_connection() as conn:
        cursor = conn.cursor()

        try:
            cursor.execute(sql, params)
            conn.commit()
            return cursor.lastrowid
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()


def execute_update(sql: str, params: tuple = ()) -> int:
    """Execute an update and return the affected row count."""

    with get_connection() as conn:
        cursor = conn.cursor()

        try:
            cursor.execute(sql, params)
            affected = cursor.rowcount
            conn.commit()
            return affected
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
