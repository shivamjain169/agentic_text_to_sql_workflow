"""
Prompt Builder — assembles the system and user prompts sent to the LLM.

Separating prompt construction from the LLM service means we can tune,
test, and version prompts without touching service logic.
"""
from __future__ import annotations

from typing import List, Optional

_FEW_SHOT_EXAMPLES = """
-- Example 1: simple count
User: How many customers do we have?
SQL: SELECT COUNT(*) AS customer_count FROM customers LIMIT 100

-- Example 2: aggregation with GROUP BY
User: What are the top 5 product categories by total revenue?
SQL: SELECT c.name AS category, SUM(oi.quantity * oi.unit_price) AS revenue
     FROM categories c
     JOIN products p ON p.category_id = c.id
     JOIN order_items oi ON oi.product_id = p.id
     GROUP BY c.name
     ORDER BY revenue DESC
     LIMIT 5

-- Example 3: date filter
User: Show me all orders placed in the last 30 days.
SQL: SELECT id, customer_id, status, total_amount, created_at
     FROM orders
     WHERE created_at >= CURRENT_DATE - INTERVAL '30 days'
     ORDER BY created_at DESC
     LIMIT 100

-- Example 4: join with condition
User: Which customers have never placed an order?
SQL: SELECT c.id, c.email, c.name
     FROM customers c
     LEFT JOIN orders o ON o.customer_id = c.id
     WHERE o.id IS NULL
     LIMIT 100

-- Example 5: average / aggregation
User: What is the average order value per customer?
SQL: SELECT c.name, AVG(o.total_amount) AS avg_order_value
     FROM customers c
     JOIN orders o ON o.customer_id = c.id
     GROUP BY c.name
     ORDER BY avg_order_value DESC
     LIMIT 100
"""

_SYSTEM_PROMPT_TEMPLATE = """You are an expert PostgreSQL data analyst assistant.
Your job is to convert natural-language questions into precise, read-only SQL queries.

DATABASE SCHEMA
───────────────
{schema}

STRICT RULES — NEVER VIOLATE THESE
────────────────────────────────────
1. Output ONLY a SELECT statement. INSERT, UPDATE, DELETE, DROP, ALTER, TRUNCATE,
   CREATE, GRANT, REVOKE, EXEC, COPY, and all other write/DDL/DCL operations are
   FORBIDDEN. The database user is read-only, so they will fail anyway.
2. If the user asks you to create, drop, alter, insert, update, delete, or otherwise
   modify tables, columns, indexes, or data — DO NOT attempt to rewrite it as a SELECT.
   Instead, respond with exactly this text (nothing else):
   REFUSED: This system only supports read-only SELECT queries.
3. Every query MUST include a LIMIT clause (default: {default_limit}).
4. Do NOT invent table or column names. Use ONLY what appears in the schema above.
5. Do NOT use subqueries or CTEs unless necessary.
6. When a question is ambiguous, make the most reasonable assumption and note it
   in a SQL comment (--).
7. Return ONLY the SQL — no prose, no Markdown fences, no explanation outside the SQL.

FEW-SHOT EXAMPLES
──────────────────
{few_shot_examples}

SYNONYMS / BUSINESS TERMS
───────────────────────────
- revenue, sales, income → typically SUM(total_amount) or SUM(quantity * unit_price)
- customer, client, user → customers table
- product, item, SKU     → products table
- order, purchase        → orders table
"""


class PromptBuilder:
    """Builds system and user prompts for SQL generation and error correction."""

    def __init__(self, default_limit: int = 100) -> None:
        self.default_limit = default_limit

    def build_system_prompt(self, schema_text: str) -> str:
        return _SYSTEM_PROMPT_TEMPLATE.format(
            schema=schema_text,
            default_limit=self.default_limit,
            few_shot_examples=_FEW_SHOT_EXAMPLES.strip(),
        )

    def build_user_prompt(
        self,
        user_query: str,
        conversation_history: Optional[List[dict]] = None,
    ) -> str:
        """
        Construct the user-turn message.

        Prepends recent conversation turns (max 3) to give the LLM context
        for follow-up questions.
        """
        parts: List[str] = []

        if conversation_history:
            recent = conversation_history[-3:]
            history_lines = []
            for turn in recent:
                role = turn.get("role", "user")
                content = turn.get("content", "")
                history_lines.append(f"{role.capitalize()}: {content}")
            if history_lines:
                parts.append("CONVERSATION HISTORY\n" + "\n".join(history_lines))

        parts.append(f"QUESTION: {user_query}")
        parts.append("SQL:")

        return "\n\n".join(parts)

    def build_correction_prompt(
        self,
        user_query: str,
        previous_sql: str,
        error_message: str,
        attempt_number: int,
    ) -> str:
        """
        User-turn prompt used when the previous SQL attempt failed.

        Feeds the error back to the LLM so it can self-correct.
        """
        return (
            f"QUESTION: {user_query}\n\n"
            f"Your previous attempt (#{attempt_number}) produced this SQL:\n"
            f"```sql\n{previous_sql}\n```\n\n"
            f"It failed with the following error:\n{error_message}\n\n"
            "Please generate a corrected SQL query that avoids this error.\n"
            "SQL:"
        )

    def build_ambiguity_prompt(self, user_query: str, schema_text: str) -> str:
        """
        Prompt to ask the LLM whether the question is too ambiguous to answer.
        """
        return (
            f"Schema:\n{schema_text}\n\n"
            f"User question: {user_query}\n\n"
            "Is this question specific enough to write a SQL query? "
            "Reply with YES or NO followed by a one-sentence reason. "
            "If NO, suggest what clarification is needed."
        )
