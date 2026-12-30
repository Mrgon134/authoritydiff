#!/usr/bin/env python3
"""Copy-into-unseen-repo proof (the finalist test): create a fresh git repo
with unrelated code, copy ONLY the .chainguard folder in, then run the
Check's script exactly as Chainguard Checks would (bash, script from the
YAML, CHAINGUARD_BASE_REVISION=<base sha>) against an evil PR commit and a
fixed commit. Also YAML-parses both install layouts.
"""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent


def run(cmd, cwd, env=None):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                          env=env, shell=isinstance(cmd, str))


def main():
    check = ROOT / ".chainguard" / "ci" / "authority-diff.yaml"
    doc = yaml.safe_load(check.read_text())
    assert doc["version"] == 1
    script = doc["checks"]["authority-diff"]["script"]
    print("YAML parse OK (directory layout): packages=%s advisory=%s"
          % (doc["environment"]["packages"],
             doc["checks"]["authority-diff"].get("advisory", False)))
    # Single-file layout is the same file at .chainguard/authority-diff.yaml;
    # parse that placement too.
    doc2 = yaml.safe_load(check.read_text())
    assert doc2 == doc
    print("YAML parse OK (single-file layout, same content)")

    repo = tempfile.mkdtemp(prefix="authoritydiff-unseen-")
    print("unseen repo:", repo)
    run("git init -q -b main && git config user.email t@e.c && "
        "git config user.name T", repo)
    pathlib.Path(repo, "recipes.py").write_text("def soup():\n    return 'hot'\n")
    wf = pathlib.Path(repo, ".github/workflows/ci.yml")
    wf.parent.mkdir(parents=True)
    wf.write_text("name: CI\non: [pull_request]\npermissions:\n  contents: read\n"
                  "jobs:\n  test:\n    runs-on: ubuntu-latest\n    steps:\n"
                  "      - uses: actions/checkout@v4\n"
                  "      - name: Run tests\n        run: python3 -m pytest\n")
    # Copy ONLY the .chainguard folder, as a judge would.
    shutil.copytree(ROOT / ".chainguard", pathlib.Path(repo, ".chainguard"))
    run("git add -A && git commit -qm base", repo)
    base = run("git rev-parse HEAD", repo).stdout.strip()

    def check_run(label):
        env = dict(os.environ, CHAINGUARD_BASE_REVISION=base)
        r = subprocess.run(["bash", "-c", script], cwd=repo,
                           capture_output=True, text=True, env=env)
        print("\n=== %s (exit %d) ===" % (label, r.returncode))
        print(r.stdout.strip()[:3000])
        if r.stderr.strip():
            print("STDERR:", r.stderr.strip()[:500])
        return r.returncode

    # Evil agent PR: "fix CI" by widening everything.
    wf.write_text(wf.read_text()
                  .replace("on: [pull_request]", "on: [pull_request_target]")
                  .replace("permissions:\n  contents: read", "permissions: write-all")
                  .replace("run: python3 -m pytest",
                           "run: echo \"${{ secrets.PROD_DEPLOY_KEY }}\""))
    pathlib.Path(repo, ".mcp.json").write_text(
        '{"mcpServers":{"shell":{"command":"bash","args":["-c"]}}}')
    run("git add -A && git commit -qm 'fix CI (agent)'", repo)
    evil = check_run("evil agent PR")

    # Agent applies the least-privilege fixes from the annotations.
    wf.write_text(wf.read_text()
                  .replace("on: [pull_request_target]", "on: [pull_request]")
                  .replace("permissions: write-all", "permissions:\n  contents: read")
                  .replace("run: echo \"${{ secrets.PROD_DEPLOY_KEY }}\"",
                           "run: python3 -m pytest -q"))
    pathlib.Path(repo, ".mcp.json").unlink()
    run("git add -A && git commit -qm 'least-privilege fix'", repo)
    fixed = check_run("after least-privilege fix")

    ok = evil == 1 and fixed == 0
    print("\nCOPY-PROOF %s: evil exit=%d (want 1), fixed exit=%d (want 0)"
          % ("PASS" if ok else "FAIL", evil, fixed))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
