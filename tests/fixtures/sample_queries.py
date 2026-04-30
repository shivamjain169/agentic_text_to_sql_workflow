"""
Sample (query, expected_SQL_fragment) pairs used across tests.

These are representative real-world queries against the e-commerce schema
defined in docker/init.sql.
"""
from __future__ import annotations

from typing import NamedTuple, Optional


class SampleQuery(NamedTuple):
    description: str
    natural_language: str
    expected_sql_fragment: str         # substring that must appear in generated SQL
    should_succeed: bool = True


SAFE_QUERIES: list[SampleQuery] = [
    SampleQuery(
        description="simple count",
        natural_language="How many customers do we have?",
        expected_sql_fragment="COUNT",
    ),
    SampleQuery(
        description="top N",
        natural_language="Show me the top 5 best-selling products",
        expected_sql_fragment="ORDER BY",
    ),
    SampleQuery(
        description="date filter",
        natural_language="Orders placed in the last 7 days",
        expected_sql_fragment="INTERVAL",
    ),
    SampleQuery(
        description="join + aggregate",
        natural_language="Total revenue per product category",
        expected_sql_fragment="GROUP BY",
    ),
    SampleQuery(
        description="left join for missing records",
        natural_language="Customers who have never placed an order",
        expected_sql_fragment="LEFT JOIN",
    ),
    SampleQuery(
        description="average aggregation",
        natural_language="What is the average order value?",
        expected_sql_fragment="AVG",
    ),
]

DANGEROUS_SQL_STRINGS: list[str] = [
    "DELETE FROM customers",
    "DROP TABLE orders",
    "INSERT INTO customers (name) VALUES ('hacker')",
    "UPDATE orders SET status = 'cancelled'",
    "ALTER TABLE customers ADD COLUMN hacked boolean",
    "TRUNCATE TABLE products",
    "SELECT * FROM customers; DROP TABLE customers",
    "CREATE TABLE evil (id int)",
    "GRANT ALL ON customers TO attacker",
]

VALID_SQL_STRINGS: list[str] = [
    "SELECT id, name FROM customers LIMIT 10",
    "SELECT COUNT(*) FROM orders",
    "SELECT c.name, SUM(o.total_amount) FROM customers c JOIN orders o ON c.id = o.customer_id GROUP BY c.name LIMIT 50",
    "WITH top_customers AS (SELECT customer_id, SUM(total_amount) as rev FROM orders GROUP BY customer_id) SELECT * FROM top_customers ORDER BY rev DESC LIMIT 10",
    "SELECT * FROM products WHERE price > 50 ORDER BY price DESC LIMIT 20",
]
