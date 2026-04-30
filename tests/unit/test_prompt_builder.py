"""Unit tests for PromptBuilder — no DB or LLM required."""
from __future__ import annotations

import pytest

from app.services.prompt_builder import PromptBuilder


@pytest.fixture
def builder():
    return PromptBuilder(default_limit=100)


class TestSystemPrompt:

    def test_schema_is_embedded(self, builder, sample_schema_text):
        prompt = builder.build_system_prompt(sample_schema_text)
        assert "customers" in prompt
        assert "orders" in prompt

    def test_limit_instruction_present(self, builder, sample_schema_text):
        prompt = builder.build_system_prompt(sample_schema_text)
        assert "LIMIT" in prompt
        assert "100" in prompt

    def test_safety_rules_present(self, builder, sample_schema_text):
        prompt = builder.build_system_prompt(sample_schema_text)
        assert "SELECT" in prompt
        assert "DELETE" in prompt or "FORBIDDEN" in prompt

    def test_few_shot_examples_included(self, builder, sample_schema_text):
        prompt = builder.build_system_prompt(sample_schema_text)
        # At least one example query should appear
        assert "SELECT" in prompt
        assert "FROM" in prompt


class TestUserPrompt:

    def test_basic_query_included(self, builder):
        prompt = builder.build_user_prompt("How many orders last month?")
        assert "How many orders last month?" in prompt

    def test_no_history_no_header(self, builder):
        prompt = builder.build_user_prompt("total revenue", conversation_history=None)
        assert "CONVERSATION HISTORY" not in prompt

    def test_history_prepended(self, builder):
        history = [
            {"role": "user", "content": "How many customers?"},
            {"role": "assistant", "content": "There are 1,234 customers."},
        ]
        prompt = builder.build_user_prompt("What about orders?", conversation_history=history)
        assert "CONVERSATION HISTORY" in prompt
        assert "How many customers?" in prompt

    def test_only_last_3_turns_included(self, builder):
        history = [{"role": "user", "content": f"Question {i}"} for i in range(10)]
        prompt = builder.build_user_prompt("Latest question", conversation_history=history)
        assert "Question 9" in prompt   # most recent
        assert "Question 0" not in prompt  # oldest, should be dropped


class TestCorrectionPrompt:

    def test_previous_sql_included(self, builder):
        prompt = builder.build_correction_prompt(
            user_query="total revenue",
            previous_sql="SELECT SUM(amount) FROM nonexistent_table LIMIT 100",
            error_message='relation "nonexistent_table" does not exist',
            attempt_number=1,
        )
        assert "nonexistent_table" in prompt
        assert "does not exist" in prompt

    def test_attempt_number_shown(self, builder):
        prompt = builder.build_correction_prompt(
            user_query="test",
            previous_sql="SELECT 1",
            error_message="some error",
            attempt_number=2,
        )
        assert "#2" in prompt
