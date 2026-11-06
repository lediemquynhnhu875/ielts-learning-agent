# Dataset and history-import requirements

This document separates **source history** (for analytics, future grading and
memory extraction) from the minimum records that UC-05 and UC-06 need to run.
All IDs in the database are UUIDs. Keep a mapping table if a Kaggle dataset
uses integer learner, essay or question identifiers.

## Minimum runnable data for the two agents

| Table | Required fields | Why it is needed |
|---|---|---|
| `learner` | `id` | Root foreign key for all personalised records. |
| `learner_goal` | `id`, `learner_id`, `target_band`, `exam_date`, `hours_per_week`, `rest_days` | UC-05 cannot make a plan without a goal. |
| `taxonomy_error` | `code`, `label`, `description`, `taxonomy_version` | Validates and explains weakness keys. |
| `memory_entry` | `id`, `learner_id`, `weakness_key`, `skill`, `category`, `weakness`, `count`, `mastery`, `status`, `first_seen`, `last_seen` | UC-05 long-term memory and optional origin for SRS cards. |
| `srs_card` | `id`, `learner_id`, `entry_id` (nullable), `word`, `meaning`, `collocation`, `example`, `ease`, `repetitions`, `interval_days`, `due_date` | UC-06 due-card queue and SM-2 state. |

Use a card's `entry_id` only for the UUID of `memory_entry.id`; never put a
taxonomy code such as `WRT.GRA.TENSE` in that column. A card without a linked
weakness has `entry_id` empty/NULL.

For an immediately visible UC-06 review, set `due_date` to today or an earlier
date. Valid recall quality is an integer from 0 to 5.

## Full-system source history to seek on Kaggle

The current repository implements UC-05/UC-06. The following fields are the
normalised import target for the wider IELTS application (content, attempts,
grading, memory and SRS). A single public dataset will rarely contain all of
them; combine compatible datasets and retain provenance.

| Dataset domain | Fields to look for | Target tables |
|---|---|---|
| Learner/profile | stable learner ID, target band, exam date, weekly availability, rest days | `learner`, `learner_goal` |
| Content/questions | item/question ID, skill, question text/type, correct answer, passage/transcript, source/license | `content_item`, question source table, `answer` |
| Attempts | learner ID, item ID, skill, timestamp, submitted essay/transcript, audio reference, raw score | `study_session`, `attempt` |
| Objective answers | attempt ID, question ID, learner response, correct/incorrect, section/block | `answer` |
| Writing/Speaking assessments | attempt/essay ID, overall band, criterion bands (TR/TA, CC, LR, GRA, FC, PR), feedback, grader/model, timestamp | `assessment`, `grading_criterion` |
| Error annotations | attempt/essay ID, error category, error span/quote or question ID, severity, timestamp | `error_observation`, `memory_evidence` |
| Placement | learner ID, overall estimate, per-skill estimate/range/confidence, recommended focus, timestamp | `placement_result`, `placement_skill_result` |
| Vocabulary | word, definition, POS, collocation, example, CEFR/topic/source | `srs_card` seed data |
| Review events | learner/card ID, quality 0-5 or correct/incorrect, reviewed timestamp | `srs_review` |

Suggested Kaggle search terms: `IELTS writing essays band score`, `IELTS essay
feedback`, `IELTS speaking transcript`, `English learner error annotation`,
`English vocabulary collocations`, and `spaced repetition flashcards`. Prefer
datasets with a licence permitting academic use, a stable source identifier,
and annotations rather than only a final score.

## Required transformations before import

1. Generate a UUID for every source entity and preserve `external_ref` for its
   original ID. Do not use a row number as a lasting ID.
2. Normalise skills exactly to `Reading`, `Writing`, `Listening`, or
   `Speaking`; normalise timestamps to UTC ISO-8601.
3. Map raw labels to taxonomy codes, for example `tense error` to
   `WRT.GRA.TENSE`. Insert the matching `taxonomy_error` row before a
   `memory_entry` or `error_observation` references it.
4. Aggregate repeated observations into `memory_entry.count`; keep the source
   rows in `error_observation`/`memory_evidence` for auditability.
5. Do not invent SM-2 values from a generic vocabulary dataset. Seed new cards
   as `ease=2.5`, `repetitions=0`, `interval_days=1`, `due_date=<today>`.
6. Remove personal data and audio unless the dataset licence and your consent
   policy permit it. Store an `audio_uri`, not the audio blob, in this schema.

## CSV headers for a useful first import

```text
learner.csv
id,external_ref

learner_goal.csv
id,learner_id,target_band,exam_date,hours_per_week,rest_days

taxonomy_error.csv
code,node_code,taxonomy_version,label,description,deprecated,replaced_by

memory_entry.csv
id,learner_id,weakness_key,skill,category,weakness,count,mastery,status,first_seen,last_seen

srs_card.csv
id,learner_id,entry_id,word,meaning,collocation,example,ease,repetitions,interval_days,due_date
```

For PostgreSQL arrays, write `rest_days` as `{Sunday}` or
`{Saturday,Sunday}`. Use an empty value for a nullable `entry_id`.

## Import order

```text
learner -> learner_goal + taxonomy_error -> placement/content/session
-> attempt -> answer/assessment/grading_criterion/error_observation
-> memory_entry -> memory_evidence -> srs_card -> srs_review
```

The actual copy commands are in `docs/postgresql-from-scratch.md`.
