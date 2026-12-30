"""Local compliance scan for the bridge audit V3 package.

The scan is read only for repository files. Reports are written only to
the selected output directory, which may be a temporary directory, so a
checkpoint run never rewrites tracked audit files or dirties the tree.
"""

from __future__ import annotations

import argparse
import ast
import difflib
import hashlib
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKSPACE = ROOT / "workspace"


def read_text(path):
    return path.read_text(encoding="utf-8")


def source_files():
    files = sorted((WORKSPACE / "bridges").glob("*.py"))
    files += sorted((WORKSPACE / "config").glob("*.py"))
    files += [WORKSPACE / "manage.py", WORKSPACE / "seed_bridges.py"]
    return [path for path in files if path.name != "__init__.py"]


def duplicate_line_rate(files):
    lines = []
    for path in files:
        for raw in read_text(path).splitlines():
            line = raw.strip()
            if not line:
                continue
            if re.fullmatch(r"[{}()\[\],:]+", line):
                continue
            if line.startswith("import ") or line.startswith("from "):
                continue
            lines.append(line)
    unique = len(set(lines))
    rate = 1.0 - (unique / len(lines)) if lines else 0.0
    return rate, len(lines), unique


def reachable_bridge_modules():
    package = WORKSPACE / "bridges"
    by_name = {path.stem: path for path in package.glob("*.py")}
    entry_files = [
        WORKSPACE / "config" / "wsgi.py",
        WORKSPACE / "config" / "asgi.py",
        WORKSPACE / "config" / "urls.py",
        WORKSPACE / "manage.py",
        WORKSPACE / "seed_bridges.py",
        WORKSPACE / "bridges" / "__init__.py",
    ]
    stack = []
    for entry in entry_files:
        if not entry.exists():
            continue
        tree = ast.parse(read_text(entry), filename=str(entry))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                if node.level == 1 and entry.parent == package:
                    if node.module:
                        stack.append(node.module.split(".")[0])
                    else:
                        stack.extend(alias.name.split(".")[0] for alias in node.names)
                elif node.module == "bridges":
                    stack.extend(alias.name.split(".")[0] for alias in node.names)
                elif node.module and node.module.startswith("bridges."):
                    stack.append(node.module.split(".")[1])
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.startswith("bridges."):
                        stack.append(alias.name.split(".")[1])
    seen = set()
    while stack:
        name = stack.pop()
        if name in seen or name not in by_name:
            continue
        seen.add(name)
        tree = ast.parse(read_text(by_name[name]), filename=str(by_name[name]))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level == 1:
                if node.module:
                    stack.append(node.module.split(".")[0])
                else:
                    for alias in node.names:
                        stack.append(alias.name.split(".")[0])
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.startswith("bridges."):
                        stack.append(alias.name.split(".")[1])
            elif (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and node.value.startswith("bridges.")
            ):
                stack.append(node.value.split(".")[1])
    return seen, set(by_name)


def duplicate_files(paths):
    by_hash = {}
    for path in paths:
        if not path.is_file() or path.stat().st_size == 0:
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        by_hash.setdefault(digest, []).append(str(path.relative_to(ROOT)))
    return [sorted(rows) for rows in by_hash.values() if len(rows) > 1]


def patch_similarity():
    reference = ROOT / "solution" / "reference.patch"
    alternate = ROOT / "solution" / "alt_impl.patch"
    if not reference.exists() or not alternate.exists():
        return None
    return difflib.SequenceMatcher(
        None, read_text(reference), read_text(alternate)
    ).ratio()


def patch_applies(name):
    result = subprocess.run(
        ["git", "apply", "--check", f"solution/{name}"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode == 0


def milestone_errors():
    errors = []
    dag_path = ROOT / "milestones" / "DAG.json"
    if not dag_path.exists():
        return ["milestones/DAG.json is missing"]
    dag = json.loads(read_text(dag_path))
    nodes = {row["id"]: row for row in dag.get("milestones", [])}
    visiting = set()
    visited = set()

    def visit(node_id):
        if node_id in visiting:
            errors.append(f"milestone cycle at {node_id}")
            return
        if node_id in visited:
            return
        if node_id not in nodes:
            errors.append(f"unknown milestone {node_id}")
            return
        visiting.add(node_id)
        for dependency in nodes[node_id].get("depends_on", []):
            visit(dependency)
        visiting.remove(node_id)
        visited.add(node_id)

    for node_id in nodes:
        visit(node_id)
        checkpoint = ROOT / str(nodes[node_id].get("checkpoint", ""))
        script = checkpoint / "verify.sh"
        if not script.exists():
            errors.append(f"checkpoint script missing for {node_id}")
            continue
        text = read_text(script)
        if "export PYTHONDONTWRITEBYTECODE=1" not in text:
            errors.append(f"checkpoint {node_id} lacks bytecode export")
        if (
            "python3 -B" not in text
            and '"$PYTHON_BIN" -B' not in text
            and "run_verifier.sh" not in text
        ):
            errors.append(f"checkpoint {node_id} lacks python3 -B")
        if re.search(r"\|\s*tail\b", text):
            errors.append(f"checkpoint {node_id} pipes into tail")
    return errors


def pinned_packages(path):
    pins = {}
    for line in read_text(path).splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "==" in line:
            name, version = line.split("==", 1)
            pins[name.strip().lower().replace("_", "-")] = version.strip()
    return pins


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default=str(ROOT / "audit"))
    args = parser.parse_args(argv)
    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    files = source_files()
    src_bytes = sum(path.stat().st_size for path in files)
    rate, line_count, unique_lines = duplicate_line_rate(files)
    reachable, all_modules = reachable_bridge_modules()
    orphans = sorted(all_modules - reachable - {"__init__"})
    repo_files = [
        path
        for path in ROOT.rglob("*")
        if path.is_file()
        and ".git" not in path.parts
        and "__pycache__" not in path.parts
        and ".ruff_cache" not in path.parts
        and "staticfiles" not in path.parts
        and path.name != "SHA256SUMS"
        and path.suffix != ".pyc"
    ]
    duplicates = duplicate_files(repo_files)
    similarity = patch_similarity()
    dockerfile = read_text(ROOT / "Dockerfile")
    compose = read_text(ROOT / "docker-compose.yml")
    instruction = read_text(ROOT / "instruction.md")
    readme = read_text(ROOT / "README.md")
    task_yaml = read_text(ROOT / "task.yaml")
    docs = "\n".join([instruction, readme, task_yaml])
    workspace_text = "\n".join(
        read_text(path)
        for path in sorted(WORKSPACE.rglob("*"))
        if path.is_file() and path.suffix in (".py", ".js", ".css", ".html")
    )
    spdx = json.loads(read_text(ROOT / "audit" / "spdx_inventory.json"))
    components = spdx.get("components", [])
    spdx_by_name = {
        str(row.get("name", "")).lower().replace("_", "-"): row
        for row in components
    }
    lock_pins = pinned_packages(ROOT / "requirements.lock")
    verifier_pins = pinned_packages(ROOT / "requirements-verifier.txt")
    spdx_missing = sorted(
        name
        for name in list(lock_pins) + list(verifier_pins)
        if name not in spdx_by_name
    )
    copyleft = [
        row.get("name")
        for row in components
        if re.search(r"\b(GPL|AGPL|LGPL|MPL)\b", str(row.get("spdx", "")))
    ]
    def trial_tokens(path):
        total = 0
        for raw in read_text(path).splitlines():
            try:
                row = json.loads(raw)
            except ValueError:
                continue
            if isinstance(row, dict):
                total += int(row.get("input_tokens") or 0)
                total += int(row.get("output_tokens") or 0)
        return total

    fake_trial = []
    for path in repo_files:
        if path.name == "model_trial.py":
            fake_trial.append(str(path.relative_to(ROOT)))
        elif path.name in ("model_trial_log.jsonl", "trace.jsonl"):
            if trial_tokens(path) <= 0:
                fake_trial.append(str(path.relative_to(ROOT)))
        elif path.name == "model_trial_report.md":
            log = path.with_name("model_trial_log.jsonl")
            if not log.exists() or trial_tokens(log) <= 0:
                fake_trial.append(str(path.relative_to(ROOT)))
    copy_lines = [
        line for line in dockerfile.splitlines() if line.startswith("COPY ")
    ]
    forbidden_copy = [
        "tests/", "verifier/", "solution/", "checkpoints/", "audit/",
        "verification/",
    ]
    solve_block = ""
    if "  solve:" in compose:
        solve_block = compose.split("  solve:", 1)[1].split("  verify:", 1)[0]
    banned_punct = re.search("[\u2014\u2013\u2022\u2192]|^- \\*\\*", docs, flags=re.MULTILINE)

    checks = {}
    checks["src_files_at_least_12"] = len(files) >= 12
    checks["src_bytes_at_least_52kb"] = src_bytes >= 52000
    checks["duplicate_line_rate_at_most_0_20"] = rate <= 0.20
    checks["orphan_modules_zero"] = not orphans
    checks["duplicate_files_zero"] = not duplicates
    checks["no_fake_trial_files"] = not fake_trial
    checks["patch_similarity_below_0_45"] = (
        similarity is not None and similarity < 0.45
    )
    checks["reference_patch_applies"] = patch_applies("reference.patch")
    checks["alt_patch_applies"] = patch_applies("alt_impl.patch")
    checks["dockerfile_installs_lock"] = (
        "pip install --no-cache-dir -r /app/requirements.lock" in dockerfile
    )
    checks["dockerfile_copy_allowlist"] = all(
        not any(marker in line for marker in forbidden_copy)
        for line in copy_lines
    )
    checks["compose_internal_network"] = (
        "driver: bridge" in compose and "internal: true" in compose
    )
    checks["compose_verify_has_network"] = (
        "network_mode" not in compose.split("  verify:")[1]
    )
    checks["compose_solve_isolated"] = (
        'network_mode: "none"' in solve_block and "read_only: true" in solve_block
    )
    checks["compose_live_images"] = (
        "postgres:16.4-alpine" in compose and "redis:7.2-alpine" in compose
    )
    checks["compose_healthchecks"] = (
        "pg_isready -h 127.0.0.1" in compose
        and "redis-cli" in compose
        and "/healthz/" in compose
    )
    checks["compose_verify_live_env"] = all(
        marker in compose
        for marker in (
            "POSTGRES_HOST: db",
            "API_BASE_URL: http://api:8000",
            "REQUIRE_LIVE_INFRA:",
            "service_healthy",
            "./verifier:/verifier:ro",
            "./workspace:/candidate:ro",
            "REDIS_HOST: cache",
            "live_infra_check.py",
        )
    )
    checks["compose_solve_mounts_source_only"] = (
        "./workspace:/workspace" in solve_block
        and "./verifier" not in solve_block
        and "./solution" not in solve_block
        and "./audit" not in solve_block
    )
    checks["lock_pins_real_drivers"] = (
        lock_pins.get("pg8000") == "1.31.2"
        and lock_pins.get("django") == "5.1.4"
        and "django-pg8000" in lock_pins
        and lock_pins.get("redis") == "5.2.1"
    )
    checks["spdx_covers_all_pins"] = not spdx_missing
    checks["spdx_zero_copyleft"] = not copyleft
    checks["docs_no_banned_punctuation"] = banned_punct is None
    checks["docs_describe_live_stack"] = all(
        marker in docs for marker in ("pg8000", "PostgreSQL", "Redis", "docker compose")
    )
    checks["no_spoiler_comments"] = not re.search(
        r"deliberate defect|known defects|spoiler|TODO|FIXME",
        workspace_text,
        flags=re.IGNORECASE,
    )
    checks["milestones_valid"] = not milestone_errors()

    report = {
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "src_files": len(files),
        "src_bytes": src_bytes,
        "duplicate_line_rate": round(rate, 6),
        "source_lines": line_count,
        "unique_lines": unique_lines,
        "orphan_modules": orphans,
        "duplicate_files": duplicates,
        "patch_similarity": round(similarity, 6) if similarity else None,
        "spdx_missing": spdx_missing,
        "copyleft_components": copyleft,
        "fake_trial_files": fake_trial,
        "milestone_errors": milestone_errors(),
    }
    (out_dir / "compliance_scan.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    lines = [f"compliance scan: {report['status']}"]
    for name in sorted(checks):
        lines.append(f"{'ok' if checks[name] else 'FAIL'}: {name}")
    lines.append(f"src_files={len(files)} src_bytes={src_bytes}")
    lines.append(f"duplicate_line_rate={rate:.6f}")
    lines.append(f"patch_similarity={similarity}")
    (out_dir / "compliance_scan.txt").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )
    print("\n".join(lines))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
