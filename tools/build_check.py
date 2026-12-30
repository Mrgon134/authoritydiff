#!/usr/bin/env python3
"""Generate .chainguard/ci/authority-diff.yaml from authoritydiff.py.

Single source of truth: the scanner embedded in the Check is byte-identical
to ../authoritydiff.py, so copying the .chainguard folder into an unseen
repo works with zero other files, and the two can never drift (a test
extracts the embedded copy and diffs it).
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCANNER = (ROOT / "authoritydiff.py").read_text()
assert "AUTHORITYDIFF_EOF" not in SCANNER

HEADER = """\
# AuthorityDiff: block a PR that silently grants itself new authority.
# Diffs authority facts (workflow permissions, triggers, secrets, agent/MCP
# config, install scripts, container privilege, guardrails) between the PR
# base and head. Pre-existing authority never blocks; only what this PR adds
# does. No network access. The scanner is embedded below, so this one file
# is the whole install.
#
# Install (directory layout): copy this file to .chainguard/ci/authority-diff.yaml
# Install (single-file layout): copy it to .chainguard/authority-diff.yaml
# It appears on PRs as: presubmit / authority-diff / authority-diff
# Blocking by design. To trial it without blocking merges, add
# `advisory: true` to the check, then remove it once your repo is clean.
version: 1
environment:
  packages: [bash, busybox, git, python-3.12]

checks:
  authority-diff:
    description: >-
      Fails a PR that adds new authority the base branch did not have:
      write-all/write scopes, pull_request_target, new secret access,
      unpinned actions, curl|sh, muted or neutered tests, new MCP servers,
      agent allow-all permissions or approval-bypass instructions, install
      lifecycle scripts, root/privileged/host-network containers, and
      removal or weakening of CODEOWNERS or other Chainguard checks.
      Pre-existing authority does not block.
    shell: bash
    script: |
      set -o pipefail
      cat > /var/tmp/authoritydiff.py <<'AUTHORITYDIFF_EOF'
"""

FOOTER = """\
      AUTHORITYDIFF_EOF
      # CHAINGUARD_BASE_REVISION is the PR base commit. The scanner exits 0
      # (pass/skip), 1 (new authority found) or 2 (tool error, fail loudly).
      python3 /var/tmp/authoritydiff.py
    timeout: 5m
"""


def build():
    indented = "\n".join("      " + line if line else ""
                         for line in SCANNER.rstrip("\n").splitlines())
    return HEADER + indented + "\n" + FOOTER


if __name__ == "__main__":
    out = ROOT / ".chainguard" / "ci" / "authority-diff.yaml"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build())
    print("wrote", out, len(build()), "bytes")
