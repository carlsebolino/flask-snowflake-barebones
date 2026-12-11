Hi Team,

I've established the foundational application structure and development guidelines to provide a consistent approach for everyone building on top of the application.

**1. Synchronizing your local branch**

Before implementing any new features, please ensure that your local development branch is up to date with the latest changes from the `dev` branch.

Make sure your current changes are committed or stashed before proceeding.

From your respective local feature branch, execute the following commands:

```bash
git status
git fetch origin
git switch <your-feature-branch>
git merge origin/dev
```

If there are merge conflicts, please resolve them carefully, validate your changes, and complete the merge before continuing development.

**2. Extending the application**

The base application is intentionally kept minimal to give each team the flexibility to implement its own features and business requirements.

If your functionality requires a backend or database integration, please follow the development guidelines provided in the repository.

The documentation covers the recommended implementation of:

- Flask application architecture
- Flask-SQLAlchemy for database integration
- Flask-Migrate for database schema management
- Database seeders and initialization
- Environment and configuration management
- Testing and code quality standards
- Deployment and database migration considerations

**3. Using GitHub Copilot**

Development guidelines and AI agent instructions are maintained within the repository to help ensure consistent implementation across teams.

Before using Copilot to implement a new feature, instruct it to review `AGENTS.md`, `.github/copilot-instructions.md`, and the relevant documentation under the `docs/` directory.

You may use the following prompt as a starting point:

> Review the repository's AGENTS.md, GitHub Copilot instructions, developer documentation, and existing application architecture before proceeding with the implementation.
>
> Follow the established architectural patterns, coding conventions, and development standards.
>
> If the requested functionality requires backend or database integration, follow the documented Flask, Flask-SQLAlchemy, Flask-Migrate, and database seeding guidelines.
>
> Reuse existing components and configurations whenever possible. Avoid unnecessary dependencies, duplicate implementations, unrelated refactoring, or modifications that may affect other teams' functionality.
>
> Implement the following requirement:
>
> [Insert your feature requirements here]

**4. General development expectations**

Please ensure that:

- New features are developed within your respective feature branches.
- Existing application functionality is preserved.
- Established architecture and coding conventions are followed.
- Database schema changes include corresponding migration scripts.
- Required reference data includes appropriate seeders.
- New functionality is properly tested before submitting a pull request to the `dev` branch.
- AI-generated implementations are reviewed and validated before being committed.

The objective is to maintain a shared, maintainable, and extensible application without restricting each team's ability to implement its own business requirements.

Thank you, everyone.
