# Step-by-Step Guide for Member 8

## Files Created

- `README.md`
- `.gitattributes`
- `docker-compose.yml`
- `.github/CODEOWNERS`
- `.github/workflows/ci.yml`
- `docs/commit-commands.md`
- `docs/step-by-step-guide-for-member-8.md`

## How to Run Docker

1. Make sure Docker Engine and Docker Compose are installed.
2. Start the infrastructure:

```bash
docker compose up -d
```

3. Check status and health:

```bash
docker compose ps
```

4. Stop the infrastructure when finished:

```bash
docker compose down
```

## How CI Works

The GitHub Actions workflow runs on every push and pull request to `main`.

It performs these checks:

1. Sets up Python 3.11
2. Installs `requirements.txt` dependencies only if that file exists
3. Installs `ruff`, `black`, and `pytest`
4. Runs linting with `ruff`
5. Runs formatting checks with `black --check`
6. Runs tests with `pytest`, while allowing the repository to have no tests yet
7. Validates the Docker Compose file and runs a Docker Compose build check

## How to Contribute

1. Create a new feature branch.
2. Make only the changes required for your assigned task.
3. Run the local verification commands before pushing.
4. Push your branch and open a pull request to `main`.
5. Wait for CI and code owner review before merging.
