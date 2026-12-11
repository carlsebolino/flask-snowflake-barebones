# Azure DevOps setup

> **For:** repository administrators, release owners, and reviewers responsible for Azure delivery.
>
> **Before starting:** understand the application files in the
> [project file reference](project-files.md), then complete the quality setup in
> [Development and quality](development.md).

A merge to `dev` runs Quality, builds one deployment ZIP, and deploys it to the App Service
`staging` slot. A merge to `main` runs Quality, verifies that staging has the same Git tree as
`main`, then automatically swaps `staging` into `production`.

| Git event or run               | Pipeline behavior                                      |
| ------------------------------ | ------------------------------------------------------ |
| Pull request to `dev`          | Quality only                                           |
| CI run after a merge to `dev`  | Quality, publish `webapp.zip`, deploy to `staging`     |
| Pull request to `main`         | Quality only                                           |
| CI run after a merge to `main` | Quality, verify staging's Git tree, swap to production |
| Manually queued run            | Quality only                                           |

The source-branch check still requires pull requests to `main` to come from `dev`. Azure branch
policies protect `dev` from direct pushes by ordinary contributors. The CI trigger sees any push to
`dev`, including a merge or an administrator push that bypasses branch policy. With batching enabled,
successive merges can be included in the same deployment. A `main` CI run uses the artifact already
deployed to staging and skips packaging. Production promotion uses a regular pipeline job with no
separate deployment approval. PR reviews are governed by the branch policies below.

## 1. Create Azure resources

1. Create a Linux App Service plan and Web App using Python 3.12.
2. Add a deployment slot named `staging`.
3. Set the following application settings on `staging` and `production`. Give each slot its own
   secret and mark environment-specific settings as deployment-slot settings (sticky).
   - `APP_ENV=production`
   - `SECRET_KEY=<a generated secret for the slot>`
   - `SCM_DO_BUILD_DURING_DEPLOYMENT=1`
4. Leave `VITE_DEV_SERVER_URL` unset in Azure. The pipeline builds static assets into the package.
5. Configure `/health` as the health-check path on both slots.

`APP_ENV=production` enables the app's secure deployed-server safeguards on both slots.

`DEPLOYED_APP_GIT_TREE` is managed by the pipeline. Keep it as an ordinary, swappable app setting
so it follows the deployed code between slots. Older `DEPLOYED_GIT_TREE` markers are ignored. The
first production promotion requires a successful `dev` deployment using this version of the
pipeline.

The optional Entra ID and Snowflake plugins remain off unless their feature flags are added to App
Service Configuration. When enabling them, add the settings listed in
[Optional Entra ID and Snowflake OAuth plugins](optional-entra-snowflake.md) to each slot that uses them.
Mark secrets, exact redirect URIs, and other environment-specific values as deployment-slot settings.
Enabling Entra in Azure also requires an importable `ENTRA_USER_STORE_FACTORY` backed by shared
encrypted storage. Production-mode startup rejects the local in-memory store before the two-worker
Gunicorn command starts serving requests.

The pipeline uses the following Linux App Service startup command. `main:app` means “load the Flask
application named `app` from the root `main.py` module.”

```text
gunicorn --bind=0.0.0.0:8000 --workers=2 --timeout=120 main:app
```

The chosen App Service plan must support deployment slots. Give the staging slot its own external
service credentials; slot isolation is lost if it reuses production data credentials.

## 2. Create Azure DevOps resources

1. In **Project settings → Service connections**, create an Azure Resource Manager connection scoped
   to the resource group. Grant access only to this pipeline when possible.
2. Replace every `YOUR-AZURE-SERVICE-CONNECTION` in the pipeline with its exact name. The connection
   needs permission to deploy to staging, read and update staging app settings, and swap the slots.
3. In **Pipelines → Library**, create a variable group named `flask-app-shared` with:
   - `azureWebAppName`: the Web App name, without the slot suffix;
   - `azureResourceGroup`: the containing resource group.
4. The YAML already links `flask-app-shared`; authorize the pipeline to use it when Azure DevOps
   prompts during the first run.
5. Create the `flask-development` Azure DevOps environment for staging deployment history. Leave
   manual approvals unconfigured for this environment.
6. Create a pipeline from the repository's existing `azure-pipelines.yml` and authorize it to use
   `flask-development`. Run it once manually to verify the Quality stage. The first merge to `dev`
   exercises packaging and deployment.

The production job runs directly in Azure Pipelines, so the legacy `flask-production` environment
is no longer needed for this pipeline. If a run still waits for approval, inspect Azure DevOps
**Approvals and checks** on the service connection and variable group, and on `flask-development`
for staging runs. Those checks live outside the YAML. Coordinate any changes to shared resource
checks with their owners.

Microsoft documents the [AzureWebApp task and slot deployment](https://learn.microsoft.com/azure/app-service/deploy-azure-pipelines)
and [environment approvals and checks](https://learn.microsoft.com/azure/devops/pipelines/process/approvals).

## 3. Require quality checks for pull requests to dev and main

Azure Repos does not honor a YAML `pr` trigger. PR validation is a target-branch Build validation
policy, which is why the YAML contains `pr: none`.

Configure these steps separately on both target branches, first `dev` and then `main`:

1. Open **Repos → Branches**.
2. Open the branch menu, then select **Branch policies**.
3. Under **Build validation**, add this pipeline with:
   - Trigger: **Automatic**
   - Policy requirement: **Required**
   - Build expiration: **Immediately when `dev` is updated** (safest) or a short period agreed by
     the target branch
   - Display name: `Required application quality checks`
4. Enable **Require a minimum number of reviewers**. Start with one for a small team and two for
   production-sensitive work. Enable vote reset when new changes are pushed.
5. Enable **Check for comment resolution** as required.
6. Enable **Check for linked work items** as required if the team uses Azure Boards.
7. Limit merge types to the team's chosen history style; squash merge is easiest for beginners.

The same Quality stage also runs for pushes to `dev` and `main` because both branches
are listed under the YAML `trigger`. It runs Ruff, Ruff formatting, djLint, pytest with coverage,
ESLint, Stylelint, Prettier, a Vite production-build check, pip-audit, and npm audit. A failure blocks
the PR and prevents staging deployment or production promotion on a CI run.

See Microsoft's [Azure Repos PR trigger behavior](https://learn.microsoft.com/azure/devops/pipelines/repos/azure-repos-git)
and [build validation guidance](https://learn.microsoft.com/azure/devops/repos/git/secure-repositories-pull-requests).

## 4. Enforce pull-request-only merges to dev and main

The previous section applies the same required policy to both branches. Adding any required branch
policy causes Azure Repos to require a pull request for ordinary contributors, but permissions must
also prevent bypasses.

For both `dev` and `main`:

1. Open **Project settings → Repositories → this repository → Security**.
2. Select the branch and the `Contributors` group.
3. Set **Bypass policies when pushing** to **Deny**.
4. Set **Bypass policies when completing pull requests** to **Deny**.
5. Set **Force push (rewrite history, delete branches and tags)** to **Deny**.
6. Leave normal **Contribute** and **Contribute to pull requests** permissions allowed.
7. Give bypass permission only to a small emergency administrator group with an audited process.

On `main`, use the same required Build validation pipeline. The YAML check additionally requires the
PR source to be `dev`, giving the flow `feature/* → dev → main`. Branch policies protect a target
branch and do not natively restrict the PR source branch, so the pipeline performs that final rule.

Test the setup with a non-admin account:

1. Direct-push a harmless commit to `dev`; Azure Repos should reject it.
2. Open `feature/policy-test → dev`; validation should start automatically and block merge until it
   passes and receives approval.
3. Open `feature/policy-test → main`. Validation should fail at the source-branch check.
4. Open `dev → main`; validation should run normally.

Microsoft's [branch policy overview](https://learn.microsoft.com/azure/devops/repos/git/branch-policies-overview)
explains the pull-request requirement, and its [pull-request permissions guide](https://learn.microsoft.com/azure/devops/repos/git/about-pull-requests)
describes how protected branches reject direct changes.

## 5. Day-to-day staging deployment and production promotion

1. Branch from `dev`: `git switch -c feature/short-description dev`.
2. Push the feature branch and open a PR to `dev`.
3. Complete the PR after review and validation. The `dev` CI run executes Quality, publishes
   `webapp.zip`, and deploys that artifact to staging.
4. Confirm the deployment in the pipeline run and verify the staging URL, `/health`, and the
   feature you are releasing.
5. Open and merge a PR from `dev` to `main` after review and validation. The resulting `main` CI
   run reruns Quality, compares staging's recorded Git tree with `main`, and swaps the slots on an
   exact match. A squash merge can change the commit ID while keeping the Git tree identical.
6. Confirm the swap in the pipeline run and verify the production URL, `/health`, and the feature.

```text
dev merge → Quality → publish webapp.zip → deploy and record staging tree
main merge → Quality → verify staging tree → swap staging into production
pull requests → Quality
```

Both branches use the same `Deploy` stage with a sequential lock. This serializes staging
deployments and production swaps from this pipeline. A `dev` deployment marks the staging tree
as `pending` until the ZIP deploy succeeds. A missing, pending, or mismatched tree stops promotion.
Check the staging run and deploy the matching revision before retrying the failed `main` CI run's
Deploy stage. Keep other deployment pipelines and manual slot operations out of the release window.

After a swap, staging holds the previous production version until another deployment. To roll back
the application, confirm staging still holds that version before swapping back. See Microsoft's
[App Service swap and rollback instructions](https://learn.microsoft.com/azure/app-service/deploy-staging-slots#roll-back-a-swap).

## 6. Future database-enabled releases

The current starter has no required relational database, Flask-SQLAlchemy dependency, migration
repository, or seed commands. Do not add database tasks to `azure-pipelines.yml` until a reviewed
feature implements the optional pattern in
[Backend development with Flask and SQLAlchemy](backend-development.md). Preserve the single ZIP
from `dev` and the verified swap from `main`. A future release that needs a schema change must
complete its controlled migration before the application swap.

### Decide the environment topology first

Record whether the staging slot and production use separate databases or intentionally share a
database:

- **Separate databases:** use separate credentials and mark each database setting as an App Service
  deployment-slot setting so it stays with its intended environment during a swap. Validate the
  exact migration against staging, but recognize that production remains a separate execution.
- **Shared database:** both the currently deployed and incoming application versions can run at the
  same time against one schema. Every release must therefore use backward-compatible
  expand-and-contract migrations and explicitly test both versions' compatibility.

Provide database settings through App Service application settings, a managed identity flow, or an
approved secret reference. Do not place connection strings in pipeline YAML, application artifacts,
plain-text variable groups, or revision scripts. Confirm slot-stickiness deliberately; a slot swap
must not move an environment-specific database credential to the wrong slot.

### Extend CI without using a deployed database

The Quality stage for database-enabled code should provision a disposable database or isolated
schema using the selected test engine, then:

1. install the pinned driver, Flask-SQLAlchemy, and Flask-Migrate dependencies;
2. run model, constraint, CRUD, transaction, endpoint, query-loading, and business-logic tests;
3. run `flask --app main:app db upgrade` against a clean database;
4. run `flask --app main:app db current` and `flask --app main:app db check`;
5. run seeder idempotency, rollback, dependency-order, and environment-guard tests; and
6. destroy the disposable database or schema even when validation fails.

Never aim CI at staging or production. Where practical, use the same engine and major version as
production so SQLite or another substitute does not hide dialect, constraint, or migration
differences. Keep these validations inside the existing Quality stage so pull requests to both
`dev` and `main` receive the same gates.

### Execute migrations as one controlled action

Keep database migration execution separate from application package deployment and initialization.
Add a deployment job or documented operator step only after the owning team defines:

- an Azure DevOps environment approval for the target database;
- an exclusive deployment lock, database advisory lock, or equivalent control that prevents two
  jobs from migrating concurrently;
- least-privilege credentials and the exact reviewed application revision used for the command;
- backup and restore prerequisites, recovery-time and recovery-point expectations, and abort rules;
- observability for migration duration, locks, errors, and the resulting database revision; and
- a forward-fix, supported downgrade, or restore plan that acknowledges possible data loss.

The authorized job runs `flask --app main:app db upgrade` once and verifies the resulting revision and
application health before deploying code that requires that schema. Gunicorn startup, `create_app()`,
health checks, slot warm-up, and every web instance must remain migration-free. Retries must inspect
the recorded revision while holding the single-run lock.

### Coordinate schema and slot swaps

Prefer expand-and-contract releases:

1. expand the schema with additions that are safe for the old application;
2. deploy code that tolerates both old and new shapes, then backfill and verify as needed; and
3. remove old structures only in a later release after every deployed version has stopped using
   them.

Before a production release that changes the schema, prove both the current production application and
the incoming staging application are compatible with the production schema. A swap-back leaves the
database at its current revision, which may be incompatible with the previous application. Favor a
forward corrective release. Use `flask db downgrade` only when that exact revision has a reviewed,
tested, approved, and non-destructive downgrade path.

### Keep seeding explicit

Production seeders run as a separate audited deployment action after migration compatibility is
verified. Execute only the named approved reference-data command, record inserted, updated, and
skipped counts, and require the safeguards in [Database seeding](database-seeding.md). Never run demo
or combined development seeders in staging or production, and never trigger a seeder from application
startup or slot warm-up.

These are documented future controls, not current pipeline behavior. Implementing them requires a
separate reviewed change to dependencies, configuration, tests, Azure resources or service
connections, environment approvals/locks, and `azure-pipelines.yml`. Repository instructions do not
grant access to create or modify those external resources.

## Related guides

- [Architecture and scaling](architecture.md)
- [Backend development with Flask and SQLAlchemy](backend-development.md)
- [Database migrations](database-migrations.md)
- [Database seeding](database-seeding.md)
- [Development and quality](development.md)
- [Project files in plain language](project-files.md)
