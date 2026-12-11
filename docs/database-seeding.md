# Database seeding

> **For:** developers and release owners adding controlled initial or sample data.
>
> **Prerequisite:** implement the optional database pattern in
> [Backend development with Flask and SQLAlchemy](backend-development.md). The `flask seed` examples
> below are a recommended interface, not commands available in the current starter. They must be
> implemented, registered, tested, and documented before use.

A seeder is an explicit Flask CLI operation that inserts known data through the application's shared
SQLAlchemy extension. A good seeder is repeatable, reports what it did, refuses unsafe environments,
and never treats a deployed database as disposable.

Seeders do not run from application imports, `create_app()`, Gunicorn startup, health checks,
migration startup, deployment-slot warm-up, or ordinary requests.

## Classify the data first

| Category         | Purpose                                                               | Where and how it runs                                                                             |
| ---------------- | --------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------- |
| Reference data   | Required lookup values or system configuration with stable identities | Idempotent seeder in approved environments, or a data migration when tied to one schema revision. |
| Development data | Clearly fictional records that make local work easier                 | Local development only; guarded from staging and production.                                      |
| Test data        | Minimal deterministic state for one automated test or suite           | Test fixtures or factories against an isolated database, not a shared CLI seed.                   |
| Production data  | Explicitly approved initialization required by a release or operator  | Narrow production-safe command, separately authorized, audited, and verified.                     |

Do not call ordinary customer, transaction, or operational records “seed data.” Importing or
modifying business data requires its own validated workflow, authorization, and audit design.

## Recommended structure

Keep seed logic close to the feature that owns the data and keep CLI parsing at the application
boundary:

```text
app/
├── cli.py
└── <feature>/
    ├── models.py
    └── seeders.py
tests/
└── test_seeders.py
```

Each feature seeder returns a small result such as inserted, skipped, and updated counts. A central
command calls feature seeders in a declared dependency order. Do not make seed order depend on file
discovery, dictionary accidents, or database row order.

## Register a Flask CLI command group

This example shows the intended command surface and transaction boundary. Adapt the imported
feature functions to real approved data rather than adding sample entities to the starter.

```python
# app/cli.py
import click
from flask import current_app
from flask.cli import AppGroup

from app.extensions import db
from app.lookups.seeders import seed_reference_data
from app.samples.seeders import seed_demo_data

seed_cli = AppGroup("seed", help="Seed approved database data.")


def _run_seed(operation):
    try:
        result = operation()
        db.session.commit()
    except Exception as error:
        db.session.rollback()
        raise click.ClickException("Seed operation failed; transaction rolled back.") from error

    click.echo(
        f"inserted={result.inserted} "
        f"updated={result.updated} "
        f"skipped={result.skipped}"
    )


@seed_cli.command("reference")
@click.option(
    "--confirm-production",
    is_flag=True,
    help="Acknowledge an approved production reference-data operation.",
)
def reference(confirm_production: bool) -> None:
    environment = current_app.config["APP_ENV"]
    if environment in {"development", "test"}:
        pass
    elif environment == "production" and confirm_production:
        pass
    else:
        raise click.ClickException(
            "Reference seeding is not allowed in this environment. Production additionally "
            "requires --confirm-production and release approval."
        )
    _run_seed(seed_reference_data)


@seed_cli.command("demo")
def demo() -> None:
    if current_app.config["APP_ENV"] not in {"development", "test"}:
        raise click.ClickException("Demo data is allowed only in development or test.")
    _run_seed(seed_demo_data)


@seed_cli.command("all")
def all_for_development() -> None:
    if current_app.config["APP_ENV"] not in {"development", "test"}:
        raise click.ClickException("The combined seed is a development/test convenience only.")

    # Declare dependency order: required lookups before records that reference them.
    _run_seed(seed_reference_data)
    _run_seed(seed_demo_data)
```

Register the group from `create_app()` after database initialization:

```python
from app.cli import seed_cli

app.cli.add_command(seed_cli)
```

The `all` example intentionally refuses production. In production, operators should run only the
specific approved command, such as `seed reference --confirm-production`, rather than a convenience
bundle whose scope may grow later. A confirmation flag is an additional guard, not a substitute for
deployment-environment approval, least-privilege database access, backup/recovery planning, and a
reviewed change ticket.

If seed steps must succeed or fail together, use one outer transaction for all steps rather than the
example's per-operation commits. Document that atomicity choice and test rollback at the selected
boundary. Feature helpers must not commit independently.

## Make a seeder idempotent

Use a stable identifier, natural key, or database unique constraint to find an existing row. Do not
use display text that administrators may legitimately edit.

```python
from dataclasses import dataclass

from sqlalchemy import select

from app.extensions import db
from app.lookups.models import Status


@dataclass(frozen=True)
class SeedResult:
    inserted: int = 0
    updated: int = 0
    skipped: int = 0


REFERENCE_STATUSES = (
    {"code": "active", "default_label": "Active"},
    {"code": "inactive", "default_label": "Inactive"},
)


def seed_reference_data() -> SeedResult:
    inserted = 0
    skipped = 0

    for item in REFERENCE_STATUSES:
        existing = db.session.execute(
            select(Status).where(Status.code == item["code"])
        ).scalar_one_or_none()

        if existing is not None:
            # Preserve administrator-edited labels; existence is enough.
            skipped += 1
            continue

        db.session.add(Status(code=item["code"], label=item["default_label"]))
        inserted += 1

    return SeedResult(inserted=inserted, skipped=skipped)
```

Back the lookup with a unique constraint on `Status.code`. The pre-check makes repeated execution
clear; the database constraint protects against races. Handle a concurrent unique conflict by
rolling back the command and reporting failure or by using a reviewed engine-appropriate upsert.
Never silently convert an unexpected conflict into success.

The example inserts only missing rows and preserves existing fields. If a reference value must be
updated, list the exact managed fields and intended old/new values, increment the updated count, and
test that unrelated business or administrator-managed fields remain untouched.

## Seeder requirements

Every committed seeder must:

- use stable identities protected by unique constraints where appropriate;
- be safe to execute repeatedly without duplicate rows;
- state whether it inserts, skips, or updates an existing record;
- report inserted, updated, and skipped counts at a useful scope;
- run feature operations in a documented dependency order;
- use one clear transaction boundary and roll it back on failure;
- validate its allowed environments before changing data;
- use the shared `db.session` and SQLAlchemy expressions or bound parameters;
- contain no passwords, API keys, tokens, production connection strings, or real personal data; and
- have tests for a first run, repeated run, partial pre-existing state, and forced failure.

Seeders must not:

- drop or create tables, truncate data, or delete rows as a reset strategy;
- silently overwrite existing business data;
- weaken database constraints to make sample data load;
- hash passwords with a home-grown algorithm or store plaintext passwords;
- read a production database during tests;
- infer production authorization merely from `APP_ENV`; or
- run automatically because the application or a deployment slot started.

If a development scenario needs a password, prefer an explicit local-only account workflow. When a
password fixture is genuinely required, use the application's approved password-hashing component,
use a clearly non-production value, and ensure the demo seeder cannot run in a deployed environment.

## Environment safeguards

Use a positive allowlist for demo data, not a test such as “environment is not production.” Unknown,
misspelled, staging, and future environment names must fail closed. Keep production authorization in
the release platform as well as in command-level guards.

| Environment       | Reference command                            | Demo command                       | Test data                                   |
| ----------------- | -------------------------------------------- | ---------------------------------- | ------------------------------------------- |
| Local development | Allowed when configured                      | Allowed                            | Prefer fixtures for tests                   |
| Automated test    | Allowed only inside isolated test setup      | Allowed only when a test covers it | Created by deterministic fixtures/factories |
| Azure staging     | Only when explicitly approved for staging    | Refused                            | Never                                       |
| Azure production  | Separate approval plus explicit confirmation | Refused                            | Never                                       |

For staging, add an explicit configuration or command policy if reference seeding is needed; do not
reuse the production confirmation blindly. Production and staging credentials should have only the
permissions the approved operation requires.

## Tests

Use an isolated database and assert both return summaries and stored rows:

1. The first reference run inserts the expected records.
2. A second run inserts nothing and reports the records as skipped.
3. Partial pre-existing state produces only the missing records.
4. Existing administrator- or business-managed fields are not overwritten.
5. A duplicate or forced exception rolls back every change inside the command's transaction.
6. Dependency order satisfies foreign keys without disabling constraints.
7. Demo and combined commands refuse staging, production, and unknown environments.
8. Production reference seeding refuses execution without both the command guard and the external
   approval assumed by the test seam.
9. CLI exit codes and messages are useful and contain no secrets.

Use Flask's CLI test runner for command-level behavior and direct function tests for feature seeders.
Keep fixtures small and deterministic. Avoid asserting auto-incremented IDs when a stable code is the
seeder's real identity.

## Seeder or Alembic data migration?

Choose an Alembic data migration when all of the following are true:

- the data change is required for the schema to move safely to one specific revision;
- every database must receive it exactly once in migration order;
- it can be deterministic using the schema as it exists at that revision; and
- it is small enough to run safely within the reviewed migration plan.

Examples include backfilling a new column before adding a non-null constraint or transforming a
code value that a same-release schema constraint requires.

Choose a standalone seeder when the operation is independently repeatable, environment-specific,
operator-invoked, or maintains reference values that may be checked again later. Examples include
installing missing lookup codes or adding clearly fictional local demo records.

Do not import current ORM models into historical Alembic revisions. Models evolve, while a revision
must remain reproducible. Use Alembic's connection and SQLAlchemy Core definitions appropriate to
that revision. Conversely, a present-day seeder should use the application's current models and
shared session.

## Operational commands

After the command group is implemented and registered, developers can use:

```powershell
# Required lookup data; production also requires the reviewed confirmation option.
flask --app main:app seed reference

# Fictional local development data; refuses deployed environments.
flask --app main:app seed demo

# Development/test convenience in declared dependency order; refuses production.
flask --app main:app seed all
```

A production example is intentionally explicit:

```powershell
flask --app main:app seed reference --confirm-production
```

Do not run that command merely because it appears in documentation. Confirm the target database,
exact application revision, approval, expected record counts, backup/recovery posture, and operator
identity first. Record the result and verify the inserted or skipped stable identifiers.

## Related guides

- [Backend development with Flask and SQLAlchemy](backend-development.md)
- [Database migrations](database-migrations.md)
- [Development and quality](development.md)
- [Azure DevOps setup](azure-devops.md)
