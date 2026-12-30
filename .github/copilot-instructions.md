# Review guidance

## Project

A [Copier](https://copier.readthedocs.io/) template for Python repositories, plus the reusable workflows those repositories call.
This file guides review of **this template repository**. It is not copied into generated repos
(`_subdirectory: template`); what they get is under `template/`.

- `template/`: files rendered into every generated repository (Jinja; conditional files are
  selected by templated file names).
- `copier.yml`: the questions, defaults and validators.
- `profiles/`: answer files (`eastarc.yml`, `flys3c.yml`) that pin generated repos to a release of
  this repository by commit SHA.
- `.github/workflows/_*.yml`: reusable workflows generated repositories call: `_python-ci.yml` (uv, ruff, mypy, pytest, pip-audit, optional container build),
  `_semgrep.yml`, `_semgrep-sca.yml`, `_secrets.yml`, `_workflow-analysis.yml`.

The repository is public, and generated repositories run these workflows with their own secrets.

## What to prioritize

Report findings with a concrete failure scenario (the answers or event that make it wrong). In order:

1. **Required checks must not silently pass.** Check names (`python / ...` or `dotnet / ...`,
   `actions / Workflow analysis`, `security / SAST`, `supply-chain / SCA`, `secrets / Secret scan`)
   are a contract with rulesets: renaming one silently un-requires it. A job-level `if:` that skips
   a required check counts as **passing** on GitHub; gate inside the job or fail instead.
2. **Workflow security.** Third-party actions pinned by full SHA; least `permissions:` per job (a
   caller's permissions cap the called workflow); no `${{ }}` interpolation into `run:`
   (pass through `env:`); secrets forwarded by name, never `secrets: inherit`;
   `persist-credentials: false` on checkout; jobs that need secrets handle Dependabot PRs, which
   receive none.
3. **Pins and releases.** `eastarc-security/workflows/*` references are SHA-pinned with a version
   comment. Profiles move only to a tagged commit of this repository. Release tags are immutable:
   a fix is a new tag, never a moved one.
4. **Every generated combination.** A change under `template/` must render and pass for every
   answer combination; check Jinja conditionals for the "off" branches too (no dangling references
   to a file or job that is not generated). New questions need validators, and a question used by
   `copier update` must be recorded in the answers file (no `when: false`).
5. **Generated-repo security defaults** are not weakened: Dependabot cooldown, locked and
   hash-verified dependency installs, gitleaks pre-commit, Semgrep blocking rules.
- **Generated service defaults**: the Dockerfile runs as a non-root user, `.dockerignore` stays an allow-list, FastAPI docs stay disabled outside development, and `uv sync --locked` (never an unlocked install) is used everywhere.
6. **Tests.** A template or validator change needs coverage in `tests/generation_check.py` (every scenario generates, then passes its own toolchain; `--fast` for structure and validators).
   A change to the optional `_python-ci.yml` inputs (`postgres-image`, `db-setup-script`,
   `audit-ignore-file`) needs a case in `tests/ci_inputs_check.py`: inputs must stay off by default,
   images digest-pinned, paths inside the repository, and every audit exception reasoned.

## What to skip

Formatting that ruff, zizmor and actionlint enforce. Style in generated example output. Do not
suggest moving checks behind job-level `if:` conditions, or replacing SHA pins with tags.
