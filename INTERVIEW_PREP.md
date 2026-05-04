# Interview Preparation Guide — Text-to-SQL Agent

---

## YOUR 30-SECOND PITCH

> "I built a production-grade Text-to-SQL system — you ask it a question in plain English, it figures out the right SQL, runs it safely against the database, and explains the results back to you. The interesting part is the safety layer: the system treats the AI as untrusted, so every SQL it generates gets inspected and blocked if it's anything other than a read-only query. If the SQL fails, the agent self-corrects and tries again — up to three times."

Use this when someone says *"tell me briefly about a project you've built."*

---

## YOUR 2-MINUTE PROJECT STORY

Use this when asked: *"Walk me through this project."*

> "The problem I was solving is that most people can't write SQL, but they have real questions about data. So I built a system that bridges natural language and databases.
>
> The core challenge isn't the AI part — calling GPT is easy. The hard part is making it safe and reliable. My approach was to treat the AI as untrustworthy by default. So between the AI output and the database, I put a validation layer that checks: is this a SELECT statement? does it contain any dangerous keywords like DROP or INSERT? is there a LIMIT clause? That alone handles most attack vectors.
>
> Then I added a self-correction loop — if the first SQL attempt fails because the AI invented a column name, the error gets fed back to the AI and it tries again with that context. This happens up to three times before the system gives up.
>
> On the infrastructure side, I used a read-only database user so even if everything else fails, the worst case is reading data, not destroying it. I also added caching so the same question doesn't hit the AI twice, structured logging so failures are traceable, and async execution so it handles concurrent users without blocking."

---

## YOUR 5-MINUTE DEEP DIVE

Use this when asked: *"Tell me about the architecture."* or *"How does it actually work?"*

### Opening (problem framing)
> "Text-to-SQL has three fundamental problems. First, the AI hallucinates — it invents column names that don't exist. Second, it can be tricked by a malicious user into generating destructive SQL. Third, it has no idea what your specific database looks like unless you tell it. My architecture addresses all three."

### Problem 1 — Hallucination
> "To stop the AI from inventing column names, I fetch the real database schema on every request and inject it directly into the prompt. The AI literally sees the list of tables and columns before answering. I also tell it explicitly in the prompt: 'Do not invent names. Use only what's in the schema above.' And I include five example question-to-SQL pairs so it understands the expected format for this specific database."

### Problem 2 — Malicious SQL
> "Defense in depth. Five independent layers: the prompt itself tells the AI only SELECT is allowed; then a validator checks the statement type; then it scans every keyword in the SQL looking for anything on a deny-list — INSERT, DROP, GRANT, EXEC, and about 20 others; then it blocks multi-statement queries which is the classic SQL injection vector; and finally the database user itself only has SELECT permissions at the infrastructure level. An attacker has to beat all five simultaneously."

### Problem 3 — Schema size
> "For a large database with 50+ tables, you can't dump the entire schema into every prompt — it blows up the AI's context window and adds noise. So I built a relevance scorer. It tokenizes the user's question, removes stop words, then scores each table by how many of its names and column names appear in the question. Only the top-scoring tables go into the prompt."

### The agent loop
> "The request flow is: sanitize input → fetch relevant schema → build prompt → ask the AI for SQL → validate the SQL → execute it → if it fails, send the error back to the AI and retry. That OBSERVE-REFLECT-RETRY cycle is what makes it agentic rather than just a pipeline. Timeouts never retry because if the database is under load, hammering it again makes things worse."

### Production concerns
> "On top of that: TTL caching so identical queries skip the AI entirely, structured JSON logging with request IDs so failures are traceable across the full call chain, query timeouts so a runaway query can't exhaust the connection pool, and error message sanitization so PostgreSQL's internal details don't leak to users."

---

## MOST LIKELY QUESTIONS — WITH POLISHED ANSWERS

---

### "What problem does this solve?"

> "Most business users can't write SQL, but they have real questions about their data — top customers, recent orders, monthly revenue. This system lets them ask in plain English and get real data back, along with a plain-English explanation of what the data shows. It's the backend for a 'talk to your data' product."

---

### "What makes this production-grade versus a simple demo?"

> "A demo is just: send question to GPT, get SQL, run it. That takes 20 lines of code. What makes this production-grade is everything around that:
> - The AI output is never trusted — it's validated before execution
> - The system self-corrects instead of failing on the first error
> - Failures are observable through structured logging with request IDs
> - Identical queries are cached so you're not paying the AI on every request
> - The database connection is pooled, timeouts are enforced, error messages are sanitized
> - All components are dependency-injected so the whole thing is testable without a live database or AI"

---

### "How do you prevent SQL injection?"

> "Five layers. User input is sanitized first — control characters removed, prompt-injection phrases blocked. Then the AI is constrained by the prompt to only output SELECT. Then a validator checks: is the statement type SELECT? are there any dangerous keywords anywhere in the token stream? is this a single statement or multiple? And at the infrastructure level, the database user has only SELECT permission. So even if someone crafts a prompt that tricks the AI into writing DROP TABLE — which is very hard given the other constraints — the database itself refuses to run it."

---

### "How does the self-correction work?"

> "When the SQL fails — either during validation or during execution — the system doesn't just return an error. It sends the failed SQL and the exact error message back to the AI on the next attempt. So the AI sees something like: 'Your previous attempt wrote `SELECT * FROM user_orders` but that table doesn't exist. The correct table is `orders`. Try again.' The AI has the context to fix the specific mistake. This happens up to three attempts before the system gives up."

---

### "Is this agentic AI?"

> "Partially. It implements what's called a ReAct loop — Reason and Act. The agent generates SQL, observes what happens when it runs, and reflects on failures to decide what to do next. That feedback loop between action and observation is what makes it agentic rather than just a pipeline.
>
> Where it falls short of a fully agentic system: it always takes the same fixed sequence of steps — it doesn't dynamically decide which tools to call. A fully agentic version would have multiple tools — clarify the question, look up a business glossary, generate SQL — and let the model decide which ones to use and in what order. What I built is closer to a bounded agent or a structured workflow with a feedback loop."

---

### "Why not use LangChain?"

> "LangChain is great for prototyping. For a production system, I wanted full control and full observability. With LangChain, the retry logic, prompt formatting, and output parsing are handled inside abstractions that are hard to inspect and debug at 3am when something breaks. By building the orchestrator myself, I know exactly what happens at every step, every log line is meaningful, and I can change the retry behavior or prompt format without navigating framework internals. The tradeoff is more boilerplate code, which is a fair criticism."

---

### "Why temperature zero for SQL generation?"

> "Temperature controls how random the AI's output is. At zero, the same prompt always produces the same SQL — it's deterministic. That's exactly what you want for SQL generation, because SQL is precise. There's a right answer and wrong answers. You don't want the AI to be creative. For the natural language explanation of results, I use temperature 0.3 because there you actually want slightly varied, natural-sounding text."

---

### "How does the caching work?"

> "Two levels. The database schema is cached for 10 minutes — fetching schema metadata on every single request would add latency and hit the database unnecessarily. Query results are cached for 5 minutes. The cache key for results is a hash of the user's question combined with the schema version. That second part is critical: if someone adds a new column to the database and triggers a schema refresh, the schema version hash changes, which automatically invalidates all existing query cache entries. You get cache invalidation tied to schema changes for free."

---

### "How would you scale this?"

> "The API itself is stateless so horizontal scaling is straightforward — just add replicas behind a load balancer. The immediate bottleneck would be the in-process cache, which doesn't share across instances. I'd move that to Redis with the same key strategy. The second bottleneck is the AI API — at high volume you hit rate limits. Options there are request queuing, using Azure OpenAI which has higher limits, or a fine-tuned local model. On the database side, I'd add pgbouncer for connection multiplexing since we'd have many replicas each with their own connection pool."

---

### "What are the weaknesses of this system?"

> "I'd name three honest ones.
>
> First, the table selection is keyword-based. If a user asks 'who bought the most things from us?' the word 'bought' doesn't literally match the 'orders' table name. For a 6-table database this is fine because the fallback returns all tables. For a database with 100 tables, it would fail. The fix is embedding-based semantic search, which I'd add for production.
>
> Second, the cache is in-process. Run three replicas and you have three separate caches — the same question might hit the AI three times before any instance caches it. Redis fixes this.
>
> Third, there's no conversation memory on the server. If you ask 'show me top customers' and follow up with 'now filter by last month' the system doesn't know what 'that' refers to unless the client sends the full conversation history. A session store would fix that."

---

### "What would you add if you had more time?"

> "In priority order: embedding-based semantic table search using pgvector so synonym queries work correctly; server-side conversation memory with Redis so follow-up questions work naturally; and a 'plan before execute' step where the agent first explains in plain English what SQL it intends to write, giving the user a chance to correct the interpretation before the query runs. That last one is particularly valuable for complex multi-table queries where the AI might make a reasonable but wrong assumption about what the user meant."

---

### "Tell me about a hard engineering problem you solved here."

> "The trickiest part was cache invalidation. Caching query results is obvious — you don't want to call the AI on every request. But query results are only valid for a given schema. If someone adds a column, cached answers might now be incomplete. My solution was to include a hash of the entire schema in the cache key. When the schema changes, every cache key changes, so all old results are automatically invalidated without any explicit eviction logic. It's a functional approach to cache invalidation — instead of managing what to delete, you make stale entries unreachable by construction."

---

### "How did you test this?"

> "The architecture makes testing straightforward because all dependencies are injected. For unit tests, I pass mock versions of the AI service and database into the orchestrator. The SQL validator has 40 unit tests covering edge cases — things like semicolons inside string literals, LIMIT clauses in subqueries, CTEs, and every dangerous keyword in the deny-list. Integration tests mock the database and AI at the HTTP boundary. The goal was to be able to run the full test suite without any external services."

---

## KEY CONCEPTS TO KNOW COLD

These are things an interviewer might ask you to explain simply. Practice saying these out loud.

### What is a ReAct agent?
> "ReAct stands for Reason and Act. The agent takes an action, observes the result, reasons about what happened, then decides its next action. The 'react' in the name means the agent reacts to its own observations. In this system: generate SQL (act), run it (observe), if it failed use the error to generate better SQL (reason and act again)."

### What is defense in depth?
> "Multiple independent security controls where each layer assumes the previous one might have failed. Even if the AI ignores the prompt rules, the SQL validator catches dangerous queries. Even if the validator somehow misses something, the database user has no write permissions. An attacker has to defeat every layer simultaneously."

### What is dependency injection?
> "Instead of a class creating its own dependencies internally, you pass them in from outside. This means in tests you can pass in fake versions without changing the class itself. The orchestrator takes its AI service, database service, and validator as constructor arguments. In production these are real. In tests they're mocks."

### What is structured logging?
> "Instead of writing text like 'request failed after 2 attempts', you write a JSON object with fields: `{event: 'request_failed', attempts: 2, request_id: 'abc123', elapsed_ms: 450}`. This lets you query logs like a database — 'show me all requests that failed after 2 or more attempts in the last hour where elapsed_ms > 300'."

### What is a TTL cache?
> "Time-To-Live cache. Each entry has an expiry time. After that time, the entry is automatically treated as if it doesn't exist and gets regenerated on the next request. Good for data that's expensive to fetch but doesn't change often — like a database schema."

### What is temperature in LLMs?
> "A setting that controls randomness. Temperature 0 means the model always picks the most likely next token — fully deterministic, same input always gives same output. Temperature 1 means it samples from the probability distribution, introducing variety. Temperature 2 is creative but often incoherent. For SQL you want 0. For creative writing you want 0.7-1.0."

---

## HOW TO SOUND LIKE YOU DESIGNED THIS

Even if you didn't write every line, you can own the design decisions. Here's how:

**Instead of:** *"The system uses sqlparse for validation."*  
**Say:** *"I chose sqlparse because I needed structural analysis of SQL without executing it. Regex alone isn't reliable for SQL — a regex that blocks `DROP` will miss `dr\nop` or `DR/*comment*/OP`. sqlparse gives you the actual token type, so you know whether something is a DML keyword versus a string literal."*

**Instead of:** *"The cache key is a SHA-256 hash."*  
**Say:** *"I designed the cache key to include the schema version hash so that when the schema changes, all old cached results become unreachable automatically. This is a functional approach to cache invalidation — no explicit eviction needed."*

**Instead of:** *"It retries up to 3 times."*  
**Say:** *"I chose 3 total attempts — one initial try plus two retries. More than that and you're likely dealing with a query the AI genuinely can't answer, not a recoverable error. Also important: timeouts don't retry, because if the database is under load, immediately retrying makes it worse."*

**The pattern:** state what it does, then say *why that was the right choice*, then mention *what you decided not to do and why*.

---

## TRADEOFFS YOU SHOULD BE ABLE TO DISCUSS

| Decision | What you chose | What you gave up | Why it was right |
|----------|---------------|-----------------|-----------------|
| Custom orchestrator vs LangChain | Full control, full observability | Less boilerplate | Production debugging requires traceability |
| In-process cache vs Redis | Zero infrastructure | Doesn't share across replicas | Right for a POC; Redis is the production path |
| Keyword table selection vs embeddings | Simple, zero cost | Fails on synonyms | Works for small schemas; clear upgrade path |
| Temperature 0 | Deterministic SQL | Less "creative" responses | Correctness > variety for SQL |
| Stateless per request | Easy horizontal scaling | No conversation memory | Simplicity first; sessions are an add-on |
| sqlparse vs regex | Structurally correct | External dependency | Regex SQL parsing is fragile and dangerous |

---

## PHRASES THAT SIGNAL SENIORITY

Drop these naturally into answers. They signal you think about systems, not just code.

- *"defense in depth"* — multiple independent safety layers
- *"principle of least privilege"* — read-only DB user
- *"stateless by design"* — each request is independent, enables horizontal scaling
- *"observable by default"* — structured logging with request IDs
- *"fail fast"* — validate before executing, surface errors early
- *"the LLM is untrusted input"* — treat AI output like user input, always validate
- *"functional cache invalidation"* — schema version in the key, no explicit eviction
- *"thundering herd prevention"* — double-check locking in schema cache
- *"exponential backoff"* — tenacity retry on rate limits
- *"context window budget"* — reason for relevance-based table selection

---

## THINGS NOT TO SAY

- Don't say *"it uses GPT"* without explaining WHY GPT-4o and WHY temperature 0.
- Don't say *"it validates SQL"* without being able to explain HOW (token scan, statement type check, deny-list).
- Don't say *"it's agentic"* without being able to explain what specifically makes it agentic (the OBSERVE-REFLECT loop) and what makes it NOT fully agentic (fixed tool sequence).
- Don't say *"it caches results"* without being able to explain the cache invalidation strategy (schema version hash in key).
- Don't oversell. Saying *"this is a weakness I'd fix with embeddings"* is stronger than claiming the keyword matching is perfect.

---

## QUICK-FIRE ANSWER CHEAT SHEET

| Question | One-line answer |
|----------|----------------|
| What does it do? | Natural language → safe SQL → real data → plain English explanation |
| What's the hardest problem? | Making LLM output safe to run against a real database |
| What makes it agentic? | It observes execution failures and self-corrects — not just a pipeline |
| Why not LangChain? | Full control and observability; production needs traceability |
| Why temperature 0? | SQL generation must be deterministic, not creative |
| Why read-only DB user? | Infrastructure-level guard — defeats all application-level failures |
| Biggest weakness? | Keyword table selection breaks for large schemas with synonym queries |
| How to fix that weakness? | Embedding-based semantic search with pgvector |
| How would you scale it? | Stateless API → add replicas; move cache to Redis; pgbouncer for DB |
| What's defense in depth? | 5 independent layers so bypassing one doesn't mean bypassing all |
