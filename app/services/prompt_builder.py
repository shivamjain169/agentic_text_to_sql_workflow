"""
Prompt Builder — assembles the system and user prompts sent to the LLM.

Separating prompt construction from the LLM service means we can tune,
test, and version prompts without touching service logic.
"""
from __future__ import annotations

from typing import List, Optional

_FEW_SHOT_EXAMPLES = """
-- Example 1: simple count
User: How many claims are there in total?
SQL: SELECT COUNT(*) AS total_claims FROM domain.claim LIMIT 100

-- Example 2: aggregation with GROUP BY
User: How many claims are there per status?
SQL: SELECT "claimStatus", COUNT(*) AS claim_count
     FROM domain.claim
     GROUP BY "claimStatus"
     ORDER BY claim_count DESC
     LIMIT 100

-- Example 3: date filter
User: Show me all claims added in the last 30 days.
SQL: SELECT "claimId", "uniqueExtId", "claimStatus", "claimType", "addedAt"
     FROM domain.claim
     WHERE "addedAt" >= CURRENT_DATE - INTERVAL '30 days'
     ORDER BY "addedAt" DESC
     LIMIT 100

-- Example 4: join (note: mixed-case table names need double-quotes)
User: Show me all files with their associated claim status.
SQL: SELECT f."fileId", f."fileName", f."fileFormat", f."claimProcessStatus",
            c."uniqueExtId", c."claimType", c."claimStatus"
     FROM domain.file f
     JOIN domain.claim c ON c."claimId" = f."claimId"
     ORDER BY f."fileAddedDate" DESC
     LIMIT 100

-- Example 5: left join to find gaps
User: Which claims have no files uploaded?
SQL: SELECT c."claimId", c."uniqueExtId", c."claimStatus", c."addedAt"
     FROM domain.claim c
     LEFT JOIN domain.file f ON f."claimId" = c."claimId"
     WHERE f."fileId" IS NULL
     LIMIT 100

-- Example 6: case notes this month (mixed-case table → quoted)
User: Show recent case notes from this month.
SQL: SELECT "noteId", "claimId", note, "addedDate", "userId", "noteType"
     FROM domain."caseNote"
     WHERE "addedDate" >= date_trunc('month', CURRENT_DATE)
     ORDER BY "addedDate" DESC
     LIMIT 100

-- Example 7: user management join
User: List all active users with their roles.
SQL: SELECT u."Id", u."firstName", u."lastName", u."email", r."userRoleName"
     FROM usr."User" u
     LEFT JOIN usr."UserAccessInfo" uai ON uai."userId" = u."Id"
     LEFT JOIN usr."UserRole" r ON r."Id" = uai."userRoleId"
     WHERE u."isActive" = true
     ORDER BY u."lastName"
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
8. ALL tables must be referenced with their full schema prefix exactly as shown.
   Never omit the schema prefix.
9. Table names that contain uppercase letters MUST be double-quoted in SQL:
   domain.claim → no quotes needed (all lowercase)
   domain."caseNote" → quotes required (mixed case)
   usr."User" → quotes required (mixed case)
10. Column names that contain uppercase letters MUST also be double-quoted:
    (e.g., "claimId", "fileAddedDate", "isActive", "noteId").
    Lowercase column names (e.g., note, status, id) do not need quoting.

FEW-SHOT EXAMPLES
──────────────────
{few_shot_examples}

SYNONYMS / BUSINESS TERMS
───────────────────────────
- claim, case, record         → domain.claim table ("claimId", "claimStatus", "claimType")
- file, upload, attachment    → domain.file table ("fileId", "fileName", "fileFormat")
- document, doc               → domain.document table ("documentId", "documentName")
- page, scan                  → domain.page table ("pageId", "pageNumber")
- user, staff, employee       → usr."User" table ("Id", "firstName", "lastName", "email")
- batch, job, run             → domain.batchAudit / domain.batchFile tables
- decision, approval, denial  → domain.dssClaimDecision table
- audit, log, history, trail  → domain.audit / domain.audit_log tables
- client, tenant, org         → ref."Client" table
- extraction, OCR             → domain.extraction_tracking / domain.ocr_service_tracking
- note, comment               → domain.caseNote table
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
