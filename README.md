# repo-template-python

*A paved-road repository scaffolder for Python on GitHub Actions.*

The Python sibling of [`repo-template-dotnet`](https://github.com/eastarc-security/repo-template-dotnet), built on
[Copier](https://copier.readthedocs.io/) so generated repositories stay connected to the template:
a fix here reaches them through `copier update`.

Its defaults are the conventions already used in EastArc and FlyS3c Python projects: Python 3.12, uv with a
hash-pinned lockfile, ruff (including the bandit `S` rules), strict mypy, pytest with warnings as
errors and a coverage gate, pip-audit, and a non-root container image.

## What a generated repository gets

| | |
|---|---|
| **Project** | `pyproject.toml` (uv, hatchling), `<package>/` with `py.typed`, tests, `.python-version` |
| **Service** (`app_type: service`) | FastAPI app with a `/healthz` endpoint, pydantic-settings config (`<PACKAGE>_*` env vars, `.env.example`), API docs disabled outside development, two-stage Dockerfile running as a non-root user, allow-list `.dockerignore` |
| **Library** (`app_type: library`) | A typed module and its tests; no server, no container |
| **CI** | A thin `ci.yml` calling SHA-pinned reusable workflows here: `python / Lint, type-check and test`, `python / Container build` (services), `actions / Workflow analysis` (zizmor), `secrets / Secret scan` (gitleaks over git history), `security / SAST` (Semgrep Code) and `supply-chain / SCA` (Semgrep Supply Chain), both via [`eastarc-security/workflows`](https://github.com/eastarc-security/workflows) |
| **Supply chain** | `uv.lock` with hashes; `exclude-newer = "7 days"` so brand-new releases are not adopted; pip-audit on exactly what is locked; Dependabot for uv, Actions, Docker and pre-commit with a 7-day cooldown |
| **Guardrails** | `CODEOWNERS`, PR template with a security checklist, pre-commit (gitleaks, ruff, zizmor, hygiene) |
| **AI assistants** | `CLAUDE.md` for Claude Code and `.github/copilot-instructions.md` for GitHub Copilot code review |

## Quick start

```powershell
winget install --id astral-sh.uv -e        # once
uv tool install copier                      # once
git clone https://github.com/eastarc-security/repo-template-python.git
# profiles/eastarc.yml for eastarc-security repositories, profiles/flys3c.yml for personal ones
copier copy --data-file repo-template-python/profiles/eastarc.yml https://github.com/eastarc-security/repo-template-python.git ./my-project
cd my-project
uv lock                                     # creates uv.lock — commit it
git init -b main; git add -A; git commit -m "Initial commit from repo-template-python"
gh repo create eastarc-security/my-project --private --source . --push
# personal repos only (the org has an organization secret):
# gh secret set SEMGREP_APP_TOKEN
```

The wizard asks for the project name, package name, description, owner (`@FlyS3c`), service or
library, Python version and coverage threshold. Everything else comes from the profile.

To receive template changes later, from a clean working tree in the generated repository:

```bash
copier update --defaults --data-file <path>/profiles/flys3c.yml
```

## The tier model

| Tier | Where it lives | Examples |
|---|---|---|
| 1 — per repository | the wizard | project name, service or library, coverage threshold |
| 2 — per account/org | `profiles/*.yml` | where the reusable workflows live and the SHA they are pinned to, Semgrep edition |
| 3 — everywhere | `.github/workflows/_*.yml` here | tool versions, rulesets, the order of checks |

## Releasing

The reusable workflows are pinned by commit SHA in every generated repository. After a change to
`.github/workflows/_*.yml` is merged:

```bash
git tag -a workflows/vX.Y.Z -m workflows/vX.Y.Z && git push origin workflows/vX.Y.Z
gh api repos/eastarc-security/repo-template-python/commits/workflows/vX.Y.Z --jq .sha   # -> workflow_ref in profiles/flys3c.yml
```

Template-only changes take a plain `vX.Y.Z` tag; `copier update` picks up the latest.

## Access

This repository is **public** in `eastarc-security`, so organization and personal FlyS3c repositories
call the same reusable workflows. It holds no secrets; callers pass their own `SEMGREP_APP_TOKEN` to the
jobs that need it. Only organization members with write access can change it, `main` and release tags
are protected by rulesets, and every caller pins a commit SHA.

## Semgrep Supply Chain and Dependabot

Both run, deliberately. Dependabot opens pull requests to update vulnerable or outdated packages.
Supply Chain reads `uv.lock` and reports whether a vulnerable function is actually reachable from the
code, which is what decides whether a pull request is blocked. Enable Supply Chain for the Semgrep
deployment (Semgrep → Settings → Products); without it the `SCA` check fails rather than passing empty.

## Development

```bash
uv tool install copier zizmor ; pip install pyyaml
python tests/generation_check.py          # generates every scenario and runs its full toolchain
python tests/generation_check.py --fast   # structure and validators only
```

CI (`template-ci.yml`) runs the same script, builds and probes the service image, and runs zizmor on
this repository's workflows.
