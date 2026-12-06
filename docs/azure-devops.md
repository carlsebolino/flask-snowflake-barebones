# Azure DevOps setup

> **For:** repository administrators, release owners, and reviewers responsible for Azure delivery.
>
> **Before starting:** understand the application files in the
> [project file reference](project-files.md), then complete the quality setup in
> [Development and quality](development.md).

The pipeline has one promotion model:

| Git event                         | Pipeline behavior                               | Purpose                      |
| --------------------------------- | ----------------------------------------------- | ---------------------------- |
| Pull request to `dev`             | Quality stage only                              | Validate feature integration |
| Push/merge to `dev`               | Quality, build one ZIP, deploy it to `staging`  | Shared development testing   |
| Pull request from `dev` to `main` | Quality stage only                              | Production promotion review  |
| Push/merge to `main`              | Quality, approval, swap `staging` to production | Promote the tested artifact  |

Pull requests never deploy. `main` accepts promotion pull requests only from `dev`; the pipeline's
first quality check rejects any other source branch targeting `main`.

Only a successful non-PR `dev` run publishes the `webapp.zip` deployment artifact. The pipeline
deploys that ZIP to the App Service `staging` slot. A `main` run does not create or download another
ZIP: after its own quality checks and production approval, it swaps the live staging slot into
production. This means the code tested in staging is the code that receives production traffic.

## 1. Create Azure resources

1. Create a Linux App Service plan and Web App using Python 3.12.
2. Add a deployment slot named `staging`.
3. In **Configuration → Application settings**, set the following on production:
   - `APP_ENV=production`
   - `SECRET_KEY=<a generated secret>`
   - `SCM_DO_BUILD_DURING_DEPLOYMENT=1`
4. Set the following on the staging slot and mark environment-specific values as deployment-slot
   settings (sticky):
   - `APP_ENV=development`
   - `SECRET_KEY=<a different generated secret>`
   - `SCM_DO_BUILD_DURING_DEPLOYMENT=1`
5. Do not set `VITE_DEV_SERVER_URL` in Azure. The pipeline builds static assets into the package.
6. Configure the health-check path as `/health` for production and the slot.

The optional Entra ID and Snowflake plugins remain off unless their feature flags are added to App
Service Configuration. When enabling them, add the settings listed in
[Optional Entra ID and Snowflake OAuth plugins](optional-entra-snowflake.md) to both environments.
Mark secrets, exact redirect URIs, and other environment-specific values as deployment-slot settings
so a production swap does not exchange them. Replace the local in-memory token store before using
the two-worker Gunicorn command below.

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
2. Replace `YOUR-AZURE-SERVICE-CONNECTION` in the `AzureWebApp@1` deployment task and the
   `AzureAppServiceManage@0` swap task with its exact name. Azure resource checks resolve service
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

## Related guides

- [Architecture and scaling](architecture.md)
- [Development and quality](development.md)
- [Project files in plain language](project-files.md)

## 5. Day-to-day release flow

1. Branch from `dev`: `git switch -c feature/short-description dev`.
2. Push the feature branch and open a PR to `dev`.
3. Fix checks and review comments, then complete the PR. The resulting `dev` build runs Quality,
   creates the only deployment ZIP, publishes it, and deploys it to the staging slot.
4. Verify the staging URL and `/health`. This is the exact deployed code that will be promoted.
5. Open a PR from `dev` to `main`.
6. After review and successful PR checks, complete it. The `main` branch build runs Quality again,
   waits at the production-environment approval, then swaps staging with production. It does not
   rebuild or download a deployment artifact.
7. Verify production and `/health`. After the swap, staging holds the previous production version.
   If verification fails, run the swap again to restore that previous version while the team prepares
   a corrective PR.

## 6. Why the pipeline builds only once

Rebuilding on `main` could resolve dependencies or produce frontend assets differently from the ZIP
already tested in staging. Building only on `dev` removes that difference:

```text
dev quality → build webapp.zip once → deploy staging → verify
main PR quality → main branch quality → approval → swap staging ↔ production
```

The `npm run check` command in Quality still performs a Vite build check on both branches and their
PRs, but it does not publish a deployment artifact. Only the `Package` stage on `dev` publishes
`webapp.zip`.

App Service warms the source slot before routing production traffic. After a successful swap, the
former production app is available in staging, which makes an immediate swap-back possible. See
Microsoft's [App Service deployment-slot behavior](https://learn.microsoft.com/azure/app-service/deploy-staging-slots)
and the [`AzureAppServiceManage@0` swap task](https://learn.microsoft.com/azure/devops/pipelines/tasks/reference/azure-app-service-manage-v0).
