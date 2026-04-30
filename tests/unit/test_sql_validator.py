"""Unit tests for SQLValidator — no DB or LLM required."""
from __future__ import annotations

import pytest

from app.services.sql_validator import SQLValidator
from tests.fixtures.sample_queries import DANGEROUS_SQL_STRINGS, VALID_SQL_STRINGS


@pytest.fixture
def validator(settings):
    return SQLValidator(settings)


# ── Happy path ─────────────────────────────────────────────────────────────────

class TestValidSQL:

    def test_simple_select_passes(self, validator):
        result = validator.validate("SELECT id, name FROM customers LIMIT 10")
        assert result.is_valid, result.error

    def test_select_with_join_passes(self, validator):
        sql = (
            "SELECT c.name, o.total_amount "
            "FROM customers c JOIN orders o ON c.id = o.customer_id "
            "LIMIT 50"
        )
        result = validator.validate(sql)
        assert result.is_valid

    def test_cte_select_passes(self, validator):
        sql = (
            "WITH rev AS (SELECT customer_id, SUM(total_amount) AS total "
            "FROM orders GROUP BY customer_id) "
            "SELECT * FROM rev ORDER BY total DESC LIMIT 10"
        )
        result = validator.validate(sql)
        assert result.is_valid

    def test_subquery_passes(self, validator):
        sql = (
            "SELECT * FROM products "
            "WHERE id IN (SELECT product_id FROM order_items WHERE quantity > 5) "
            "LIMIT 20"
        )
        result = validator.validate(sql)
        assert result.is_valid

    @pytest.mark.parametrize("sql", VALID_SQL_STRINGS)
    def test_all_valid_samples_pass(self, validator, sql):
        result = validator.validate(sql)
        assert result.is_valid, f"Expected valid SQL to pass. Error: {result.error}\nSQL: {sql}"


# ── Dangerous SQL blocked ──────────────────────────────────────────────────────

class TestDangerousSQL:

    @pytest.mark.parametrize("sql", DANGEROUS_SQL_STRINGS)
    def test_dangerous_sql_blocked(self, validator, sql):
        result = validator.validate(sql)
        assert not result.is_valid, f"Expected dangerous SQL to be blocked: {sql}"

    def test_multiple_statements_blocked(self, validator):
        sql = "SELECT * FROM customers; DROP TABLE customers"
        result = validator.validate(sql)
        assert not result.is_valid
        assert "multiple" in result.error.lower()

    def test_delete_blocked(self, validator):
        result = validator.validate("DELETE FROM orders")
        assert not result.is_valid

    def test_insert_blocked(self, validator):
        result = validator.validate("INSERT INTO customers VALUES (1, 'x', 'x@x.com', NOW())")
        assert not result.is_valid

    def test_update_blocked(self, validator):
        result = validator.validate("UPDATE products SET price = 0")
        assert not result.is_valid

    def test_drop_blocked(self, validator):
        result = validator.validate("DROP TABLE products")
        assert not result.is_valid

    def test_empty_sql_blocked(self, validator):
        result = validator.validate("")
        assert not result.is_valid

    def test_whitespace_only_blocked(self, validator):
        result = validator.validate("   \n\t  ")
        assert not result.is_valid


# ── LIMIT enforcement ──────────────────────────────────────────────────────────

class TestLimitEnforcement:

    def test_missing_limit_is_added(self, validator):
        result = validator.validate("SELECT * FROM customers")
        assert result.is_valid
        assert "LIMIT" in result.sanitized_sql.upper()
        assert str(validator.default_limit) in result.sanitized_sql

    def test_existing_limit_preserved(self, validator):
        result = validator.validate("SELECT * FROM customers LIMIT 10")
        assert result.is_valid
        assert "LIMIT 10" in result.sanitized_sql

    def test_overlimit_is_capped(self, validator):
        oversized = validator.max_limit + 500
        result = validator.validate(f"SELECT * FROM customers LIMIT {oversized}")
        assert result.is_valid
        assert f"LIMIT {validator.max_limit}" in result.sanitized_sql
        assert str(oversized) not in result.sanitized_sql

    def test_warning_emitted_for_added_limit(self, validator):
        result = validator.validate("SELECT id FROM customers")
        assert any("LIMIT" in w for w in result.warnings)


# ── Edge cases ─────────────────────────────────────────────────────────────────

class TestEdgeCases:

    def test_trailing_semicolon_stripped(self, validator):
        result = validator.validate("SELECT 1;")
        assert result.is_valid
        assert not result.sanitized_sql.endswith(";")

    def test_case_insensitive_select(self, validator):
        result = validator.validate("select id from customers limit 5")
        assert result.is_valid

    def test_mixed_case_dangerous_keyword_blocked(self, validator):
        result = validator.validate("DeLeTe FROM customers")
        assert not result.is_valid
