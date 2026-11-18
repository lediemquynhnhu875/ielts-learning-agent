# PostgreSQL from scratch (Windows PowerShell)

## 1. Install and start PostgreSQL

Install PostgreSQL 16 or newer from the official installer. During setup keep
the port `5432`, remember the password for the `postgres` administrator, and
ensure the PostgreSQL `bin` directory is on `PATH`. Verify it:

```powershell
psql --version
```

## 2. Create the application role and database

Open PowerShell and connect as the administrator:

```powershell
psql -U postgres -h localhost
```

Run the following SQL. Replace the sample password with a unique local secret.

```sql
CREATE ROLE ielts_user LOGIN PASSWORD 'change-this-local-password';
CREATE DATABASE ielts_agent OWNER ielts_user;
\q
```

Test the application connection:

```powershell
psql "postgresql://ielts_user:change-this-local-password@localhost:5432/ielts_agent" -c "SELECT current_database(), current_user;"
```

## 3. Configure this project

Create `.env` from the supplied template and set the connection string:

```powershell
Copy-Item .env.example .env
```

```dotenv
DATABASE_URL=postgresql://ielts_user:change-this-local-password@localhost:5432/ielts_agent
```

If the password contains `@`, `:`, `/`, `?` or `#`, URL-encode it before
putting it in `DATABASE_URL`.

Install declared dependencies, then create the schema:

```powershell
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
python -m app.db.init_db
```

The schema is idempotent: running the last command again creates only missing
tables/indexes. Its SQL is version-controlled at `app/db/schema.sql`.

## 4. Import CSV data

Use `\copy`, which reads files from your laptop rather than from the database
server. Run parent tables first:

```powershell
psql $env:DATABASE_URL
```

```sql
\copy learner (id, external_ref)
  FROM 'D:/ielts-data/learner.csv' WITH (FORMAT csv, HEADER true);

\copy learner_goal (id, learner_id, target_band, exam_date, hours_per_week, rest_days)
  FROM 'D:/ielts-data/learner_goal.csv' WITH (FORMAT csv, HEADER true);

\copy taxonomy_error (code, node_code, taxonomy_version, label, description, deprecated, replaced_by)
  FROM 'D:/ielts-data/taxonomy_error.csv' WITH (FORMAT csv, HEADER true);

\copy memory_entry (id, learner_id, weakness_key, skill, category, weakness, count, mastery, status, first_seen, last_seen)
  FROM 'D:/ielts-data/memory_entry.csv' WITH (FORMAT csv, HEADER true);

\copy srs_card (id, learner_id, entry_id, word, meaning, collocation, example, ease, repetitions, interval_days, due_date)
  FROM 'D:/ielts-data/srs_card.csv' WITH (FORMAT csv, HEADER true);
```

Validate before running an agent:

```sql
SELECT learner_id, weakness_key, count, mastery, status
FROM memory_entry ORDER BY count DESC;

SELECT word, due_date, repetitions, interval_days
FROM srs_card WHERE due_date <= CURRENT_DATE ORDER BY due_date;
```

## 5. How the agents use the database

- `StudyPlannerAgent.plan_for_learner(learner_id)` loads goal, latest
  placement, actionable weakness memory and current plan; it saves a new plan.
- `SRSAgent(settings)` opens a PostgreSQL card repository by default. Its
  review transaction locks the card, applies SM-2, updates `srs_card`, and
  inserts an immutable `srs_review` history row.

Do not use the old in-memory stores from an API/application entry point; they
remain only as deterministic test doubles.
