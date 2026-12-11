# Backend development with Flask and SQLAlchemy

> **For:** teams extending this starter with persistent relational data, and reviewers or AI agents
> assessing those changes.
>
> **Status:** this is the authoritative backend extension pattern for this repository. The current
> starter does not install Flask-SQLAlchemy or Flask-Migrate, does not configure a database, and
> continues to run without one. Adopt this pattern only when a feature genuinely needs persistence.

This guide explains the architecture and implementation rules. Use
[Database migrations](database-migrations.md) for schema operations and
[Database seeding](database-seeding.md) for controlled data initialization.

## Design goals

A database-enabled extension must preserve the starter's existing properties:

- `app.create_app()` remains the only place that constructs Flask;
- product areas remain blueprints under `app/<feature>/`;
- database support is opt-in and disabled by default until deliberately configured;
- one shared SQLAlchemy instance serves the application;
- routes translate HTTP, services make reusable decisions, and models describe persistence;
- application-wide failures continue through `app/errors/`;
- migrations and seeders run as explicit operator or deployment actions, never at startup; and
- the existing frontend-only application still starts when database support is not adopted.

Do not add a repository, unit-of-work, generic CRUD framework, or custom connection manager merely
to wrap SQLAlchemy. Add an abstraction only when it removes demonstrated duplication or isolates a
real external boundary.

## Recommended structure

Add only the files needed by the first database-backed feature:

```text
app/
├── __init__.py                 application factory and initialization order
├── extensions.py               one unbound db and migrate instance
├── cli.py                      shared CLI registration, when commands exist
└── <feature>/
    ├── __init__.py             Blueprint declaration
    ├── routes.py               HTTP request and response handling
    ├── models.py               feature-owned SQLAlchemy models
    ├── services.py             transactions and reusable business decisions
    └── seeders.py              feature-owned seed operations, when needed
migrations/                     committed Alembic environment and revision scripts
tests/
├── conftest.py                 isolated application and database fixtures
├── test_<feature>.py           routes, services, models, and constraints
├── test_migrations.py          clean-database upgrade validation
└── test_seeders.py             idempotency and environment guards
```

`app/extensions.py`, `app/cli.py`, `migrations/`, and seeder modules are recommendations, not files
that exist in the current starter. Add them only as part of a reviewed database implementation and
update [Project files in plain language](project-files.md) in the same change.

Keep models with the feature that owns them. A small application does not need separate
repositories or a top-level package per architectural layer. If migration autogeneration cannot
discover a model naturally, import that model module during factory setup after the shared
extension is available; do not create another SQLAlchemy instance.

## Adopt the dependencies deliberately

When persistence becomes a real requirement:

1. Add Flask-SQLAlchemy and Flask-Migrate to `requirements.txt` using exact versions compatible
   with the repository's pinned Flask version.
2. Regenerate or update `requirements-dev.txt` only as required; it already includes the runtime
   requirements file.
3. Add the selected database driver's runtime package. Do not add drivers for engines the
   application does not use.
4. Reinstall in a clean virtual environment, run `python -m pip_audit -r requirements.txt`, and
   commit all intentional dependency changes together.
5. Record the chosen database engine and version in this guide or a linked decision record before
   relying on engine-specific types, SQL, or migration behavior.

For an exploratory local branch, pip can resolve candidates:

```powershell
python -m pip install Flask-SQLAlchemy Flask-Migrate
```

Do not treat that command as the committed dependency change. Review compatibility and place exact,
approved versions in `requirements.txt`, following the existing dependency policy.

## Centralize extension instances

Define one SQLAlchemy instance and one Flask-Migrate instance without binding either to a global
Flask application. A SQLAlchemy naming convention gives constraints stable names across engines and
makes migrations easier to review.

```python
# app/extensions.py
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


db = SQLAlchemy(model_class=Base)
migrate = Migrate()
```

Feature modules import `db` from `app.extensions`; they never instantiate `SQLAlchemy()` or import a
Flask application object. Flask-SQLAlchemy owns request-scoped session cleanup, so do not add a
second global session or custom teardown for ordinary ORM use.

## Configure the database at the existing boundary

Use an external environment variable such as `DATABASE_URL` and map it once to Flask-SQLAlchemy's
internal `SQLALCHEMY_DATABASE_URI` key in root `config.py`. A separate flag keeps the database
extension optional and gives missing configuration a clear failure mode.

```python
# config.py (example to add when database support is implemented)
class Config:
    DATABASE_ENABLED = _environment_flag("DATABASE_ENABLED")
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL") or None
    SQLALCHEMY_TRACK_MODIFICATIONS = False
```

Add matching placeholders to `.env.example` in that implementation change:

```dotenv
# Optional relational database. The starter works when this remains disabled.
DATABASE_ENABLED=false
DATABASE_URL=
```

Never commit a real URI. Even when a URI contains no password, treat it as environment-specific
configuration because it may reveal internal hosts, database names, or account identifiers. Parse
settings only in `config.py`; application modules read `current_app.config`.

Use configuration subclasses or application-factory overrides for tests. A test configuration must
point to an isolated disposable database and must never inherit a production URI. Where practical,
run an additional integration suite against the same database engine and major version used in
production; an in-memory SQLite test alone cannot validate another engine's constraints, types, or
migration behavior.

## Initialize through the application factory

Load configuration first, validate it, then initialize the existing extension instances. Register
blueprints, CLI commands, and optional plugins using the current factory rather than constructing a
second app.

```python
# app/__init__.py (illustrative integration)
from flask import Flask

from app.extensions import db, migrate
from config import Config


def create_app(config_class: type[Config] = Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_class)

    if app.config["DATABASE_ENABLED"]:
        if not app.config["SQLALCHEMY_DATABASE_URI"]:
            raise RuntimeError("Set DATABASE_URL when DATABASE_ENABLED is true.")

        db.init_app(app)

        # Import every mapped model before migration commands inspect db.metadata.
        from app.accounts import models as accounts_models  # noqa: F401

        migrate.init_app(app, db)

    # Keep the repository's existing blueprint, error, Vite, and plugin setup.
    return app
```

The concrete implementation must preserve all current initialization that the shortened example
omits. Register seed commands only when the database is enabled, or make each command fail clearly
when it is disabled. Do not connect, migrate, seed, call `db.create_all()`, or inspect remote
infrastructure during module import or application startup.

Flask CLI commands load `main:app`, so database commands use the same factory and configuration as
the application. To run them locally, explicitly enable the database and provide the intended local
URI in the private `.env` file.

## Model conventions

Use SQLAlchemy 2.x typed mappings. Prefer explicit table names because they are durable API for
migrations, foreign keys, integrations, and reporting tools.

```python
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db


class Team(db.Model):
    __tablename__ = "team"
    __table_args__ = (UniqueConstraint("slug", name="uq_team_slug"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    members: Mapped[list["Member"]] = relationship(back_populates="team")


class Member(db.Model):
    __tablename__ = "member"
    __table_args__ = (Index("ix_member_team_id_display_name", "team_id", "display_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(
        ForeignKey("team.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    team: Mapped[Team] = relationship(back_populates="members")
```

Apply these rules:

- model classes use singular `PascalCase`; tables and columns use singular `snake_case` unless the
  team documents a different existing convention;
- every table has a stable primary key;
- foreign-key columns match the referenced key's type and declare nullability and deletion behavior;
- relationships use `back_populates` so both directions are explicit;
- string lengths, numeric precision, nullability, unique constraints, check constraints, and useful
  indexes live in the database as well as application validation;
- constraint names remain stable and descriptive; use the shared naming convention where an
  explicit name adds no clarity;
- add an index only for an evidenced access pattern or constraint, and remember that indexes slow
  writes and consume storage;
- use timezone-aware timestamp columns and UTC instants when the selected engine supports them;
  document an engine-specific fallback rather than silently storing ambiguous local times; and
- keep domain workflows out of model event hooks and property setters unless the behavior is truly
  intrinsic to that model.

The sample entities demonstrate conventions only. Do not add `Team`, `Member`, or any other example
entity to this starter unless an approved product feature needs it.

## Query conventions and performance

Use SQLAlchemy 2.x statements rather than the legacy `Model.query` interface:

```python
from sqlalchemy import select
from sqlalchemy.orm import selectinload

statement = (
    select(Team)
    .options(selectinload(Team.members))
    .where(Team.slug == requested_slug)
)
team = db.session.execute(statement).scalar_one_or_none()
```

Build filters with SQLAlchemy expressions or `text()` plus bound parameters. Never concatenate,
interpolate, or format untrusted values into SQL text. If raw SQL is justified, keep the statement
small, bind every value, and add tests for it.

Watch query count when serializing or rendering collections. Default lazy relationships can produce
one query per parent (the N+1 problem). Use `selectinload()` for most collections, `joinedload()`
when one joined result is demonstrably better, and `raiseload()` in tests or sensitive paths to
expose accidental lazy loads. Paginate unbounded lists and select only the data the request needs.

## Transaction ownership

A top-level service, CLI command, or job owns the transaction for one business operation. Reusable
helpers add, delete, flush, or query objects but do not commit unless their contract explicitly owns
the whole operation.

```python
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db


def create_team(*, slug: str, name: str) -> Team:
    team = Team(slug=slug, name=name)
    db.session.add(team)

    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        raise

    return team
```

Always roll back after a failed flush or commit before reusing the session. Translate expected
constraint conflicts at the service or route boundary into a safe HTTP error such as 409; let
unexpected exceptions reach the shared error handlers. Log operational context, not SQL containing
sensitive values, credentials, or complete exception strings returned to clients.

Use `flush()` when a helper needs generated keys before the outer transaction commits. Avoid one
commit per row; group one logical operation into one transaction. For multi-step operations, prefer
the session's transaction context where it makes ownership clearer. Do not implement distributed
transactions without a concrete cross-system requirement and a reviewed failure strategy.

## Testing database-backed changes

At minimum, a database implementation should test:

- factory startup with the database disabled, enabled with valid settings, and enabled without a URI;
- model defaults, relationships, indexes, and representative type behavior;
- unique, foreign-key, check, and nullability constraints at the database boundary;
- create, read, update, and delete behavior required by the feature;
- successful commits and rollback after a forced failure;
- endpoint success, validation, authorization, not-found, conflict, and safe 500 behavior;
- query count or eager-loading behavior for collection endpoints vulnerable to N+1 queries;
- every migration upgrading an empty database to the current head;
- a supported downgrade path when the migration promises one;
- seeder idempotency, dependency order, summaries, and environment restrictions; and
- database-dependent services with deterministic fixtures.

Use a new database or isolated schema per test worker. Build fixtures through the ORM or small
factory helpers; do not share mutable state between tests. Rollback fixtures are useful for speed,
but retain at least one test that exercises real commit and constraint behavior. Never point an
automated test at staging or production, and never copy production data into fixtures unless it has
gone through an approved anonymization process.

Run the repository's complete quality suite after focused database tests. The database engine and
required service container, if any, must be documented for local development and CI rather than
silently assumed.

## Environment contract

| Environment       | Database expectation                                      | Configuration and safety                                                                                                              |
| ----------------- | --------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| Local development | Optional developer-owned database                         | Private `.env`; non-production credentials; explicit `DATABASE_ENABLED=true` only for backend work.                                   |
| Automated tests   | Disposable isolated database or schema                    | Test configuration overrides every URI; deterministic fixtures; never a shared deployed database.                                     |
| Azure staging     | Deliberately chosen staging or shared-compatible database | App Service settings or approved secret reference; environment-specific values marked as slot settings after reviewing swap behavior. |
| Azure production  | Approved production database                              | Least-privilege identity or secret, backups and recovery tested, migrations and seeds separately authorized.                          |

Do not assume a database engine until the owning team selects one. Document connection-pool,
TLS/certificate, timeout, and driver settings that are specific to that engine. Prefer managed
identity or an approved secrets manager when the driver and platform support it. Otherwise store the
URI as an App Service application setting or a secret reference; never place it in YAML, a variable
group as plain text, source code, artifacts, logs, or screenshots.

For App Service slots, first decide whether staging and production use separate databases or share a
production-compatible database. Mark a database setting as deployment-slot (sticky) when it must
remain with the environment. If a shared database is intentional, the incoming and currently
deployed application versions must both work with the same schema throughout deployment.

## Delivery and production safety

The pipeline builds one ZIP for staging on `dev` and verifies the staged Git tree before swapping
to production on `main`. Database-enabled releases need a separate database lifecycle:

1. CI installs the approved driver, runs backend tests, upgrades a clean disposable database, and
   runs `flask db check` after loading every model.
2. A release owner reviews the generated migration and its expected locks, duration, data impact,
   downgrade or forward-fix plan, and backup/recovery prerequisite.
3. One controlled deployment job or operator acquires the team's migration lock and runs the
   approved migration. Web workers, slot startup, health checks, and warm-up never run migrations.
4. Before the production swap, verify both the old and incoming application versions are compatible
   with the production schema. Prefer expand-and-contract changes across releases.
5. Approved production reference data is seeded as a separate, audited action. Demo seeders never
   run in staging or production.

An application slot swap does not undo a database migration. A code swap-back can therefore fail if
the old code is incompatible with the new schema. Favor forward fixes; use downgrade only when the
migration explicitly supports it and the release owner has assessed data loss. See
[Azure DevOps setup](azure-devops.md) and [Database migrations](database-migrations.md) for the
release procedure.

## Implementation checklist

- [ ] Confirm persistence is required and select the production database engine.
- [ ] Add only the reviewed, pinned ORM, migration, and driver dependencies.
- [ ] Add `DATABASE_ENABLED` and `DATABASE_URL` mapping to `config.py` and safe placeholders to
      `.env.example`.
- [ ] Create one `db` and `migrate` instance in `app/extensions.py`.
- [ ] Initialize them from `create_app()` only after configuration is loaded and validated.
- [ ] Add feature-local models and ensure migration autogeneration imports them.
- [ ] Initialize and commit the migration repository, then review the first revision.
- [ ] Register explicit seeding commands only if required data exists.
- [ ] Add isolated model, constraint, transaction, route, migration, and seeder tests.
- [ ] Extend CI and controlled deployment steps without changing the build-once artifact model.
- [ ] Update the README, file map, setup guide, deployment guide, and this guide with the concrete
      engine, commands, and manual configuration.

## Official references

- [Flask-SQLAlchemy quick start](https://flask-sqlalchemy.palletsprojects.com/en/stable/quickstart/)
- [Flask-SQLAlchemy application contexts](https://flask-sqlalchemy.palletsprojects.com/en/stable/contexts/)
- [SQLAlchemy ORM quick start](https://docs.sqlalchemy.org/en/20/orm/quickstart.html)
- [SQLAlchemy relationship loading](https://docs.sqlalchemy.org/en/20/orm/queryguide/relationships.html)
- [Flask-Migrate documentation](https://flask-migrate.readthedocs.io/)

## Related guides

- [Architecture and scaling](architecture.md)
- [Database migrations](database-migrations.md)
- [Database seeding](database-seeding.md)
- [Graceful error handling](error-handling.md)
- [Development and quality](development.md)
- [Azure DevOps setup](azure-devops.md)
