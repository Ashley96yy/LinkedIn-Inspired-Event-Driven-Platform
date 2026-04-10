# Commit Commands

## Create a Branch

```bash
git checkout main
git pull origin main
git checkout -b feature/task-1-devops-foundation
```

## Stage and Commit Changes

```bash
git add .
git commit -m "chore: add repository setup and devops foundation"
```

## Push the Branch

```bash
git push -u origin feature/task-1-devops-foundation
```

## Pull Request Workflow

1. Push your branch to GitHub.
2. Open a pull request targeting `main`.
3. Wait for CI to complete successfully.
4. Request review from the code owners responsible for the affected files.
5. Merge only after approvals and passing checks.
