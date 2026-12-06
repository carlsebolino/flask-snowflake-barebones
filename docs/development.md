# Development and quality

## Tool ownership

Each file type has one formatter so tools do not fight each other.

| Content              | Linting   | Formatting |
| -------------------- | --------- | ---------- |
| Python               | Ruff      | Ruff       |
| Jinja HTML           | djLint    | djLint     |
| JavaScript           | ESLint    | Prettier   |
| SCSS/CSS             | Stylelint | Prettier   |
| JSON, Markdown, YAML | —         | Prettier   |
| Python dependencies  | pip-audit | —          |
| npm dependencies     | npm audit | —          |

Jinja templates are excluded from Prettier because generic HTML parsers do not fully understand
Jinja control blocks. djLint is configured with the Jinja profile in `pyproject.toml`.

### Jinja formatting and linting

Run the formatter after changing templates:

```powershell
python -m djlint app/templates --reformat
```

Run both non-mutating checks before committing:

```powershell
python -m djlint app/templates --check
python -m djlint app/templates --lint
```

VS Code associates every HTML file under `app/templates` with the `Jinja HTML` language mode,
recommends the djLint extension, and uses djLint as that language's default formatter. Plain HTML
outside the templates folder continues to use Prettier.

Open `flask-snowflake-barebones` itself as the VS Code folder. If you open its parent `dev_env`
folder instead, this repository's `.vscode/settings.json` is not applied automatically. After
installing the recommended extensions, run **Developer: Reload Window** once. When a template is
open, the lower-right language indicator should say **Jinja HTML**, and the status bar should show
**djLint**. If it says **HTML**, click the language indicator and choose **Jinja HTML**.

Developers can use **Format Document** (`Shift+Alt+F`), format on save, or the **Format: Jinja
templates** task. The **Quality: templates** task and Azure validation pipeline use the same
`--check` and `--lint` commands.

## Shared VS Code behavior

Commit `.vscode/extensions.json`, `settings.json`, `launch.json`, and `tasks.json`. After cloning,
VS Code offers the same extensions to every developer and formats supported files on save. The Ruff
and ESLint code actions apply safe fixes; the **Quality: all checks** task mirrors CI.

Workspace settings do not install Python or npm packages. Every developer still runs the first-time
setup in the README. When the team upgrades a tool, update its pinned version and the lockfile in the
same pull request.

## Dependency changes

Python runtime packages belong in `requirements.txt`; local and CI-only packages belong in
`requirements-dev.txt`. Keep both files small and pinned. After a change, install from scratch in a
fresh virtual environment when practical and run `pip-audit`.

Use npm for browser packages:

```powershell
npm install bootstrap@latest
npm install --save-dev vite@latest
```

Commit both `package.json` and `package-lock.json`. CI intentionally uses `npm ci`, which fails when
they disagree and installs the exact dependency tree from the lockfile.

## Environment values

To introduce a value such as an API timeout:

1. Add `API_TIMEOUT_SECONDS=30` to `.env.example`.
2. Parse it once in `Config`, for example
   `API_TIMEOUT_SECONDS = int(os.environ.get("API_TIMEOUT_SECONDS", "30"))`.
3. Read `current_app.config["API_TIMEOUT_SECONDS"]` in application code.
4. Add the deployed value to both App Service slot settings when environments differ.
5. Add a test for invalid or security-sensitive behavior.

Never put passwords, connection strings, tokens, or private keys in an example file, VS Code setting,
test fixture copied from production, pipeline YAML, or Copilot prompt.

`.flaskenv` is committed because it contains only shared, non-secret Flask CLI behavior. It sets
`FLASK_RUN_PORT=5001`; keep private values in the ignored `.env` file instead.

## Definition of done

A pull request is ready when:

- new behavior is covered by tests;
- Ruff, djLint, ESLint, Stylelint, and formatting checks pass;
- production assets build successfully;
- Python and npm audits have no high-severity failure;
- configuration and architecture changes update the relevant docs;
- generated `app/static/dist` files and local `.env` files are not committed.
