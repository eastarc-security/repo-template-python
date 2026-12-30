#!/usr/bin/env python3
"""Prove the optional inputs of _python-ci.yml behave, by running the workflow's
own `run:` scripts (read from the YAML, so the tested code is the shipped code).

    python tests/ci_inputs_check.py            # validation cases (stub uv/docker)
    python tests/ci_inputs_check.py --docker   # also start a real PostgreSQL

Needs bash and pyyaml; --docker needs Docker. Template CI runs both.
"""

import os
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github/workflows/_python-ci.yml"
# postgres:17-bookworm, pinned by digest (the same image the docs example uses).
POSTGRES = (
    "postgres:17-bookworm@sha256:"
    "b05ed042e6779f57c6a9b67eb475035c254a7ac8b6dfb1280491aa5bd83da3b8"
)
# shutil.which follows PATH order: on Windows a bare "bash" would start WSL's.
BASH = [shutil.which("bash") or "bash", "--noprofile", "--norc", "-Eeuo", "pipefail", "-c"]
failures: list[str] = []


def step(name: str) -> str:
    steps = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["build"]["steps"]
    for entry in steps:
        if entry.get("name") == name:
            return str(entry["run"])
    raise SystemExit(f"step not found in {WORKFLOW.name}: {name}")


def stub(bin_dir: Path, name: str, body: str) -> None:
    path = bin_dir / name
    path.write_text(f"#!/usr/bin/env bash\n{body}\n", encoding="utf-8", newline="\n")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


def run(script: str, cwd: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    full = {**os.environ, **env}
    return subprocess.run([*BASH, script], cwd=cwd, env=full, capture_output=True, text=True)


def expect(label: str, ok: bool, detail: str = "") -> None:
    print(f"  {'ok  ' if ok else 'FAIL'}  {label}")
    if not ok:
        failures.append(f"{label}: {detail.strip()[-600:]}")


def audit_cases(work: Path) -> None:
    script = step("Dependency audit")
    bin_dir = work / "bin"
    bin_dir.mkdir()
    # uv stub: `uv export` prints nothing; `uv run ... pip-audit ARGS` records ARGS.
    stub(bin_dir, "uv", 'if [ "$1" = run ]; then printf "%s\\n" "$@" > "$UV_ARGS"; fi')
    path = f"{bin_dir}{os.pathsep}{os.environ['PATH']}"

    def audit(content: str | None, name: str = "ignores.txt") -> tuple[int, list[str], str]:
        args = work / "uv-args.txt"
        args.unlink(missing_ok=True)
        if content is not None:
            (work / name).write_text(content, encoding="utf-8", newline="")
        env = {"PATH": path, "UV_ARGS": str(args), "RUNNER_TEMP": str(work),
               "IGNORE_FILE": name if content is not None else ""}  # fmt: skip
        result = run(script, work, env)
        recorded = args.read_text(encoding="utf-8").split() if args.exists() else []
        return result.returncode, recorded, result.stdout + result.stderr

    rc, args, _ = audit(None)
    expect("audit: no ignore file, no --ignore-vuln", rc == 0 and "--ignore-vuln" not in args)

    good = (
        "# reviewed exceptions\n\n"
        "CVE-2026-137940 # Pillow ImageMath; never reached (no images)\r\n"
        "  GHSA-rr9w-vmjp-9cg9   #   same advisory, GHSA ID\n"
        "PYSEC-2026-12 # example\n"
    )
    rc, args, out = audit(good)
    ids = [args[i + 1] for i, a in enumerate(args) if a == "--ignore-vuln"]
    expect(
        "audit: reasoned IDs become --ignore-vuln, reasons logged",
        rc == 0
        and ids == ["CVE-2026-137940", "GHSA-rr9w-vmjp-9cg9", "PYSEC-2026-12"]
        and "Pillow ImageMath" in out,
        out,
    )
    rc, args, _ = audit("# only comments\n\n")
    expect("audit: comments only, nothing ignored", rc == 0 and "--ignore-vuln" not in args)

    for label, content, message in [
        ("missing reason", "CVE-2026-137940\n", "expected '<ID> # <reason>'"),
        ("empty reason", "CVE-2026-137940 #   \n", "expected '<ID> # <reason>'"),
        ("not an advisory ID", "--require-hashes # a flag\n", "not a CVE, GHSA or PYSEC ID"),
        ("malformed CVE", "CVE-26-1 # short\n", "not a CVE, GHSA or PYSEC ID"),
        ("two IDs on a line", "CVE-2026-137940 CVE-2026-1 # two\n", "expected '<ID> # <reason>'"),
    ]:
        rc, args, out = audit(content)
        expect(f"audit: refuses {label}", rc == 1 and not args and message in out, out)

    for bad, message in [
        ("../ignores.txt", "must be a path inside the repository"),
        ("/etc/passwd", "must be a path inside the repository"),
        ("-rf", "must be a path inside the repository"),
        ("missing.txt", "audit-ignore-file not found"),
    ]:
        env = {"PATH": path, "UV_ARGS": str(work / "x"), "RUNNER_TEMP": str(work),
               "IGNORE_FILE": bad}  # fmt: skip
        result = run(script, work, env)
        out = result.stdout + result.stderr
        expect(f"audit: refuses path {bad}", result.returncode == 1 and message in out, out)


def setup_cases(work: Path) -> None:
    script = step("Prepare the database")
    (work / "setup.sh").write_text('echo ran > "$MARKER"\n', encoding="utf-8", newline="\n")
    marker = work / "marker"

    result = run(script, work, {"SCRIPT": "setup.sh", "CI_POSTGRES_CONTAINER": ""})
    expect(
        "setup: refused without postgres-image",
        result.returncode == 1 and "needs postgres-image" in result.stdout and not marker.exists(),
        result.stdout + result.stderr,
    )
    for bad, message in [
        ("../setup.sh", "must be a path inside the repository"),
        ("/tmp/setup.sh", "must be a path inside the repository"),  # noqa: S108 - refused
        ("missing.sh", "db-setup-script not found"),
    ]:
        result = run(script, work, {"SCRIPT": bad, "CI_POSTGRES_CONTAINER": "ci-postgres"})
        out = result.stdout + result.stderr
        expect(f"setup: refuses {bad}", result.returncode == 1 and message in out, out)
    env = {"SCRIPT": "setup.sh", "CI_POSTGRES_CONTAINER": "ci-postgres", "MARKER": str(marker)}
    result = run(script, work, env)
    expect("setup: runs the script", result.returncode == 0 and marker.exists(), result.stderr)


def postgres_cases(work: Path, *, docker: bool) -> None:
    script = step("Start PostgreSQL")
    bin_dir = work / "pgbin"
    bin_dir.mkdir()
    stub(bin_dir, "docker", 'echo "docker must not run" >&2; exit 99')
    path = f"{bin_dir}{os.pathsep}{os.environ['PATH']}"
    for bad in ("postgres:17", "postgres", "postgres@sha256:abc",
                "postgres:17@sha256:" + "A" * 64, "--privileged@sha256:" + "a" * 64):  # fmt: skip
        env_file = work / "env-bad"
        result = run(script, work, {"PATH": path, "IMAGE": bad, "GITHUB_ENV": str(env_file)})
        expect(
            f"postgres: refuses {bad[:40]}",
            result.returncode == 1 and "digest" in result.stdout and not env_file.exists(),
            result.stdout + result.stderr,
        )
    if not docker:
        return

    env_file = work / "github-env"
    subprocess.run(["docker", "rm", "-f", "ci-postgres"], capture_output=True)
    try:
        result = run(script, work, {"IMAGE": POSTGRES, "GITHUB_ENV": str(env_file)})
        ok = result.returncode == 0 and env_file.exists()
        expect("postgres: starts and reports ready", ok, result.stdout + result.stderr)
        if not ok:
            return
        values = dict(line.split("=", 1) for line in env_file.read_text().splitlines())
        expect(
            "postgres: exports the connection and a fresh password",
            values.get("PGHOST") == "127.0.0.1"
            and len(values.get("PGPASSWORD", "")) == 48
            and values.get("CI_POSTGRES_CONTAINER") == "ci-postgres",
        )
        query = subprocess.run(
            ["docker", "exec", "-e", f"PGPASSWORD={values['PGPASSWORD']}", "ci-postgres",
             "psql", "-h", "127.0.0.1", "-U", "postgres", "-tAc", "SELECT 41 + 1"],
            capture_output=True, text=True,
        )  # fmt: skip
        answered = query.stdout.strip() == "42"
        expect("postgres: accepts the password over TCP", answered, query.stderr)
        ports = subprocess.run(["docker", "port", "ci-postgres"], capture_output=True, text=True)
        loopback = ports.stdout.strip().startswith("5432/tcp -> 127.0.0.1:")
        expect("postgres: published on loopback only", loopback, ports.stdout)
    finally:
        subprocess.run(["docker", "rm", "-f", "ci-postgres"], capture_output=True)


def main() -> int:
    docker = "--docker" in sys.argv[1:]
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        print("audit-ignore-file")
        audit_cases(work)
        print("db-setup-script")
        setup_cases(work)
        print("postgres-image" + (" (with Docker)" if docker else ""))
        postgres_cases(work, docker=docker)
    if failures:
        print("\nFAILED:\n" + "\n".join(failures))
        return 1
    print("all optional-input checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
