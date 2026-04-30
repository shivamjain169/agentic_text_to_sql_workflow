"""Shared pytest fixtures."""
from __future__ import annotations

import os

import pytest
from httpx import AsyncClient, ASGITransport

# Use a test .env so we never need a real DB or API key in CI
os.environ.setdefault("OPENAI_API_KEY", "sk-test-key")
os.environ.setdefault("DB_HOST", "localhost")
os.environ.setdefault("DB_NAME", "textsql_test")
os.environ.setdefault("DB_USER", "readonly_user")
os.environ.setdefault("DB_PASSWORD", "password")

from app.core.config import get_settings  # noqa: E402
from app.services.sql_validator import SQLValidator  # noqa: E402
from app.services.prompt_builder import PromptBuilder  # noqa: E402


@pytest.fixture(scope="session")
def settings():
    return get_settings()


@pytest.fixture
def sql_validator(settings):
    return SQLValidator(settings)


@pytest.fixture
def prompt_builder(settings):
    return PromptBuilder(default_limit=settings.default_query_limit)


@pytest.fixture
def sample_schema_text() -> str:
    return """
Table: customers
  - id: integer [PK] NOT NULL
  - name: character varying NOT NULL
  - email: character varying NOT NULL
  - created_at: timestamp without time zone NOT NULL

Table: orders
  - id: integer [PK] NOT NULL
  - customer_id: integer [FK]
  - total_amount: numeric NOT NULL
  - status: character varying NOT NULL
  - created_at: timestamp without time zone NOT NULL

Table: order_items
  - id: integer [PK] NOT NULL
  - order_id: integer [FK]
  - product_id: integer [FK]
  - quantity: integer NOT NULL
  - unit_price: numeric NOT NULL

Table: products
  - id: integer [PK] NOT NULL
  - name: character varying NOT NULL
  - category_id: integer [FK]
  - price: numeric NOT NULL
  - stock_quantity: integer NOT NULL

Table: categories
  - id: integer [PK] NOT NULL
  - name: character varying NOT NULL
""".strip()
