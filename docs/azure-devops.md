# Azure DevOps setup

> **For:** repository administrators, release owners, and reviewers responsible for Azure delivery.
>
> **Before starting:** understand the application files in the
> [project file reference](project-files.md), then complete the quality setup in
> [Development and quality](development.md).

The pipeline has one promotion model:

| Git event                         | Pipeline behavior                                          | Purpose                       |
| --------------------------------- | ---------------------------------------------------------- | ----------------------------- |
| Pull request to `dev`             | Quality stage only                                         | Validate feature integration  |
| Push/merge to `dev`               | Quality, build one ZIP, deploy and mark `staging`          | Shared development testing    |
| Pull request from `dev` to `main` | Quality stage only                                         | Production promotion review   |
| Push/merge to `main`              | Quality, verify staged Git tree, approval, production swap | Promote the reviewed artifact |

Pull requests never deploy. `main` accepts promotion pull requests only from `dev`; the pipeline's
first quality check rejects any other source branch targeting `main`.

Only a successful non-PR `dev` run publishes the `webapp.zip` deployment artifact. The pipeline
deploys that ZIP to the App Service `staging` slot and records the source commit and Git tree as
ordinary, swappable App Service settings. A `main` run does not create or download another ZIP. It
first compares the reviewed `main` Git tree with the marker currently attached to staging; only an
exact match can reach production approval and the slot swap. This blocks a stale staging deployment
and also blocks a newer `dev` deployment that was not part of the reviewed promotion.

## 1. Create Azure resources

1. Create a Linux App Service plan and Web App using Python 3.12.
2. Add a deployment slot named `staging`.
3. In **Configuration → Application settings**, set the following on production:
   - `APP_ENV=production`
   - `SECRET_KEY=<a generated secret>`
   - `SCM_DO_BUILD_DURING_DEPLOYMENT=1`
4. Set the following on the staging slot and mark environment-specific values as deployment-slot
   settings (sticky):
   - `APP_ENV=production`
   - `SECRET_KEY=<a different generated secret>`
   - `SCM_DO_BUILD_DURING_DEPLOYMENT=1`
5. Do not set `VITE_DEV_SERVER_URL` in Azure. The pipeline builds static assets into the package.
6. Configure the health-check path as `/health` for production and the slot.

`APP_ENV=production` means “use secure deployed-server safeguards,” not “this slot receives live
traffic.” Both Azure slots run Gunicorn and therefore use production-mode validation.

The pipeline manages `DEPLOYED_GIT_COMMIT` and `DEPLOYED_GIT_TREE`. Do not create them manually and
do not mark them as deployment-slot settings. They must swap with the deployed application content
so the marker always describes the code in that slot.

The optional Entra ID and Snowflake plugins remain off unless their feature flags are added to App
Service Configuration. When enabling them, add the settings listed in
[Optional Entra ID and Snowflake OAuth plugins](optional-entra-snowflake.md) to both environments.
Mark secrets, exact redirect URIs, and other environment-specific values as deployment-slot settings
so a production swap does not exchange them. Enabling Entra in Azure also requires an importable
`ENTRA_USER_STORE_FACTORY` backed by shared encrypted storage; production-mode startup rejects the
local in-memory store before the two-worker Gunicorn command starts serving requests.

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
2. Replace every `YOUR-AZURE-SERVICE-CONNECTION` value in the `AzureWebApp@1`, `AzureCLI@2`, and
   `AzureAppServiceManage@0` tasks with its exact name. Azure resource checks resolve service
   connections before runtime, so this value is deliberately not a variable.
3. In **Pipelines → Library**, create a variable group named `flask-app-shared` with:
   - `azureWebAppName`: the Web App name, without the slot suffix;
   - `azureResourceGroup`: the containing resource group.
4. The YAML already links `flask-app-shared`; authorize the pipeline to use it when Azure DevOps
   prompts during the first run.
5. Create a pipeline from the repository's existing `azure-pipelines.yml` and run it once manually.
   This creates the pipeline identity and confirms it can read the repository.
6. Create Azure DevOps environments named `flask-development` and `flask-production`.
7. On `flask-production`, add **Approvals and checks → Approvals** and select the production release
   owners. The pipeline will pause before production deployment until they approve it.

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

The same Quality stage also runs after every push or merge to `dev` and `main` because both branches
are listed under the YAML `trigger`. It runs Ruff, Ruff formatting, djLint, pytest with coverage,
ESLint, Stylelint, Prettier, a Vite production-build check, pip-audit, and npm audit. A failure blocks
the PR; on a branch build, it prevents packaging, deployment, or swapping.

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
3. Open `feature/policy-test → main`; validation should fail at the promotion check.
4. Open `dev → main`; validation should run normally.

Microsoft's [branch policy overview](https://learn.microsoft.com/azure/devops/repos/git/branch-policies-overview)
explains the pull-request requirement, and its [pull-request permissions guide](https://learn.microsoft.com/azure/devops/repos/git/about-pull-requests)
describes how protected branches reject direct changes.

## 5. Day-to-day release flow

1. Branch from `dev`: `git switch -c feature/short-description dev`.
2. Push the feature branch and open a PR to `dev`.
3. Fix checks and review comments, then complete the PR. The resulting `dev` build runs Quality,
   creates the only deployment ZIP, publishes it, deploys it to the staging slot, and records the
   deployed commit and Git tree on that slot.
4. Verify the staging URL and `/health`. This is the exact deployed code that will be promoted.
5. Open a PR from `dev` to `main`.
6. After review and successful PR checks, complete it. The `main` branch build runs Quality again,
   verifies that staging has the exact same Git tree, waits at the production-environment approval,
   then swaps staging with production. It does not rebuild or download a deployment artifact.
7. Verify production and `/health`. After the swap, staging holds the previous production version.
   If verification fails, an authorized release administrator can swap the slots back through the
   Azure portal as an audited emergency rollback while the team prepares a corrective PR. The normal
   promotion pipeline intentionally refuses that old staging tree.

If the revision comparison fails, do not bypass it. Confirm the intended changes are on `dev`, let a
successful `dev` build redeploy staging, test that slot again, and create or refresh the `dev` to
`main` promotion. The compared value is a Git tree hash: it represents all version-controlled file
content, regardless of whether Azure Repos completed the PR with a merge or squash commit.

## 6. Why the pipeline builds only once

Rebuilding on `main` could resolve dependencies or produce frontend assets differently from the ZIP
already tested in staging. Building only on `dev` removes that difference:

```text
dev quality → build webapp.zip once → deploy and mark staging → verify
main PR quality → main quality → exact tree check → approval → swap staging ↔ production
```

The `npm run check` command in Quality still performs a Vite build check on both branches and their
PRs, but it does not publish a deployment artifact. Only the `Package` stage on `dev` publishes
`webapp.zip`.

App Service warms the source slot before routing production traffic. The two revision markers are
ordinary app settings, so they move with the application content during the swap. After a successful
swap, the former production app and its marker are available in staging, which makes an authorized
emergency swap-back possible. See
Microsoft's [App Service deployment-slot behavior](https://learn.microsoft.com/azure/app-service/deploy-staging-slots)
and the [`AzureAppServiceManage@0` swap task](https://learn.microsoft.com/azure/devops/pipelines/tasks/reference/azure-app-service-manage-v0).

## 7. Future database-enabled releases

The current starter has no required relational database, Flask-SQLAlchemy dependency, migration
repository, or seed commands. Do not add database tasks to `azure-pipelines.yml` until a reviewed
feature implements the optional pattern in
[Backend development with Flask and SQLAlchemy](backend-development.md). Preserve the existing
single application artifact and exact-tree promotion gate when that happens.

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

The authorized job runs `flask --app main:app db upgrade` once, verifies the resulting revision and
application health, and only then permits promotion. Gunicorn startup, `create_app()`, health checks,
slot warm-up, and every web instance must remain migration-free. Retries must inspect the recorded
revision and retain the single-run lock rather than blindly starting another migration.

### Coordinate schema and slot swaps

Prefer expand-and-contract releases:

1. expand the schema with additions that are safe for the old application;
2. deploy code that tolerates both old and new shapes, then backfill and verify as needed; and
3. remove old structures only in a later release after every deployed version has stopped using
   them.

Before the production swap, prove both the current production application and the incoming staging
application are compatible with the production schema. Do not assume swapping back the application
also rolls back the database: after a schema change, the previous application may no longer be safe.
Favor a forward corrective release. Use `flask db downgrade` only when that exact revision has a
reviewed, tested, approved, and non-destructive downgrade path.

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
