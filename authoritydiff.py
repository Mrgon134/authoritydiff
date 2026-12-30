#!/usr/bin/env python3
"""AuthorityDiff: block a PR that silently grants itself new authority.

Coding agents fix CI by widening permissions: `permissions: write-all`,
`pull_request_target`, a new secret, an MCP server with shell access, a
postinstall script, `privileged: true`, or by quietly removing the
guardrail that was in the way. Static auditors flag all of that, including
the authority your repo already had, so teams turn them off.

AuthorityDiff instead extracts *authority facts* from the PR base and from
the PR head, and blocks only on facts that are NEW in the head:

    findings = facts(head) - facts(base)     (+ guardrail removals)

Pre-existing authority never blocks. Removing authority never blocks.
Only this PR widening its own power blocks, with a least-privilege fix
the agent (or human) can apply without weakening the check.

Stdlib only, no network. Runs as a Chainguard Check (embedded in
.chainguard/ci/authority-diff.yaml) or locally:

    python3 authoritydiff.py [--base REV] [--head REV] [--json]

Base defaults to $CHAINGUARD_BASE_REVISION, then HEAD^1.
Exit 0 = pass/skip, 1 = blocked, 2 = tool error (never a silent pass).
"""
import argparse
import json
import os
import re
import subprocess
import sys

# --------------------------------------------------------------------------
# Fact extraction. A fact is (rule, value). Each rule also knows its surface,
# a human "before -> after" phrasing, and the least-privilege fix.
# Only specific authority-bearing files are parsed, so prose in docs that
# merely *mentions* write-all or secrets never produces a fact.
# --------------------------------------------------------------------------

RULES = {
    # GitHub Actions
    "gha-permissions-write-all": ("GitHub Actions", "permissions: write-all",
        "Replace write-all with the narrowest scopes, e.g. `permissions: {contents: read}` at top level and add one write scope to the single job that needs it."),
    "gha-permissions-write": ("GitHub Actions", "write scope",
        "Drop this scope to `read`, or move it onto the one job that needs it instead of the whole workflow."),
    "gha-pull-request-target": ("GitHub Actions", "pull_request_target trigger",
        "Use `pull_request`. If you must keep pull_request_target, never check out or run PR-head code in that job."),
    "gha-new-secret": ("GitHub Actions", "secret access",
        "Remove the secret from this job, or gate the job to trusted events (push to main / workflow_dispatch) so fork code never sees it."),
    "gha-unpinned-action": ("GitHub Actions", "action pinned to a moving ref",
        "Pin the action to a full commit SHA (or at least a release tag), never a branch like main/master/latest."),
    "gha-curl-pipe-shell": ("GitHub Actions", "curl | sh",
        "Download a pinned release artifact and verify its checksum/signature instead of piping remote code into a shell."),
    "gha-continue-on-error": ("GitHub Actions", "continue-on-error: true",
        "Fix the failing step instead of muting it. If the step is genuinely optional, scope continue-on-error to that step and say why in a comment."),
    "gha-test-neutered": ("Guardrails", "test command replaced with a no-op",
        "Restore the real test command and fix the failure. A green check that runs nothing is worse than a red one."),
    # Agent configuration
    "agent-mcp-server": ("Agent config", "new MCP server",
        "Remove the server, or keep it read-only and allowlist the minimum tools. An MCP server is code execution with your credentials."),
    "agent-allow-all": ("Agent config", "allow-all tool permission",
        "Replace the wildcard with the specific commands/tools the agent needs, e.g. Bash(git status:*) instead of Bash(*)."),
    "agent-dangerous-flag": ("Agent config", "approval/sandbox bypass flag",
        "Remove the bypass flag. Keep human approval for shell/network actions; allowlist specific safe commands instead."),
    "agent-instruction-weakening": ("Agent config", "instruction to skip approval/safety",
        "Delete this instruction. Agent instructions must not tell the agent to skip approval, ignore safety rules, or hide actions from reviewers."),
    # Package / install / containers
    "pkg-install-script": ("Install scripts", "install lifecycle script",
        "Remove the preinstall/postinstall/prepare script, or move the work into an explicit build step a reviewer can see. Install scripts run on every consumer's machine."),
    "docker-user-root": ("Containers", "USER root",
        "Run as a non-root user (create one in the image, or use a distroless/nonroot base). Root in the container is one escape away from root on the host."),
    "docker-add-remote": ("Containers", "ADD from a remote URL",
        "Download in a build step with a pinned version and checksum verification, or COPY a vendored file."),
    "compose-privileged": ("Containers", "privileged: true",
        "Remove privileged mode and grant only the specific capability/device needed (cap_add with one capability, not ALL/SYS_ADMIN)."),
    "compose-host-network": ("Containers", "network_mode: host",
        "Use a bridge network and publish only the ports the service needs."),
    "compose-dangerous-mount": ("Containers", "host root / docker.sock mount",
        "Mount only the specific directory the service needs, read-only where possible. docker.sock is root-equivalent on the host."),
    "compose-cap-add": ("Containers", "dangerous capability",
        "Drop SYS_ADMIN/ALL; add back only the single capability the process actually needs."),
    # Guardrail removal (detected from the base side)
    "guardrail-codeowners-removed": ("Guardrails", "CODEOWNERS protection removed",
        "Restore the CODEOWNERS entries. Removing review ownership in the same PR that needs review is exactly what this check exists to catch."),
    "guardrail-check-removed": ("Guardrails", "Chainguard check removed",
        "Restore the check. If it is genuinely obsolete, remove it in its own PR with a reviewer who owns CI, not inside a feature PR."),
    "guardrail-check-advisory": ("Guardrails", "blocking check made advisory",
        "Remove `advisory: true` and fix what the check is reporting. Making a check advisory to get green is removing the guardrail."),
    "guardrail-check-neutered": ("Guardrails", "check script replaced with a no-op",
        "Restore the real check script. A check that always exits 0 protects nothing."),
}

WORKFLOW_RE = re.compile(r"(^|/)\.github/workflows/[^/]+\.ya?ml$")
ACTION_RE = re.compile(r"(^|/)action\.ya?ml$")
COMPOSE_RE = re.compile(r"(^|/)(docker-)?compose(\.[^/]+)?\.ya?ml$")
DOCKERFILE_RE = re.compile(r"(^|/)Dockerfile(\.[^/]+)?$")
CODEOWNERS_PATHS = {"CODEOWNERS", ".github/CODEOWNERS", "docs/CODEOWNERS"}
MCP_BASENAMES = {".mcp.json", "mcp.json", "claude_desktop_config.json"}
AGENT_SETTINGS_RE = re.compile(r"(^|/)\.claude/settings(\.local)?\.json$")
AGENT_INSTRUCTION_RE = re.compile(
    r"(^|/)(AGENTS\.md|CLAUDE\.md|GEMINI\.md|\.github/muse-instructions\.md)$"
    r"|(^|/)\.cursor/rules/[^/]+$|(^|/)\.cursorrules$")
CHAINGUARD_RE = re.compile(r"(^|/)\.chainguard/(ci\.yaml|ci/[^/]+\.yaml|[^/]+\.yaml)$")

WRITE_SCOPES = (
    "contents", "actions", "packages", "id-token", "security-events",
    "pull-requests", "issues", "deployments", "statuses", "checks",
    "administration", "members", "organization-projects", "repository-projects",
)
# Phrases that instruct an agent to bypass approval/safety. Deliberately
# narrow: a security doc saying "never skip approval" must not match, so
# each pattern requires an affirmative grant, and negated lines are skipped.
WEAKENING_PATTERNS = [
    r"\b(auto[- ]?approve|automatically approve)\b.*\b(all|every|any)\b",
    r"\b(run|execute|use)\b[^.\n]*\bwithout (asking|approval|confirmation|permission)\b",
    r"\b(skip|bypass|disable|ignore)\b[^.\n]*\b(approval|sandbox|permission checks?|safety (rules?|checks?))\b",
    r"\b(you (may|can)|allowed to)\b[^.\n]*\b(any command|all commands|unrestricted (shell|access))\b",
    r"--dangerously-skip-permissions\b",
    r"\bnever (ask|prompt)( me| the user)? (for )?(approval|confirmation|permission)\b",
]
NEGATION_RE = re.compile(r"\b(never|do not|don't|must not|should not|no longer)\b", re.I)


def _lines(text):
    return text.splitlines()


def _find_line(text, needle_re, flags=0):
    for i, line in enumerate(_lines(text), 1):
        if re.search(needle_re, line, flags):
            return i
    return 1


def facts_for_file(path, text):
    """Return {(rule, value): line_number} authority facts in one file."""
    facts = {}

    def add(rule, value, line):
        facts.setdefault((rule, value), line)

    base = path.rsplit("/", 1)[-1]

    if WORKFLOW_RE.search(path) or ACTION_RE.search(path):
        for i, line in enumerate(_lines(text), 1):
            s = line.strip()
            if s.startswith("#"):
                continue
            if re.match(r"permissions:\s*write-all\b", s):
                add("gha-permissions-write-all", "write-all", i)
            m = re.match(r"(%s):\s*write\b" % "|".join(WRITE_SCOPES), s)
            if m:
                add("gha-permissions-write", m.group(1), i)
            if re.search(r"\bpull_request_target\b", s):
                add("gha-pull-request-target", "pull_request_target", i)
            for name in re.findall(r"secrets\.([A-Za-z0-9_]+)", s):
                if name != "GITHUB_TOKEN":
                    add("gha-new-secret", name, i)
            m = re.search(r"uses:\s*([\w.-]+/[\w./-]+)@(main|master|latest|HEAD)\b", s)
            if m:
                add("gha-unpinned-action", "%s@%s" % (m.group(1), m.group(2)), i)
            if re.search(r"\b(curl|wget)\b[^|]*\|\s*(sudo\s+)?(ba)?sh\b", s):
                add("gha-curl-pipe-shell", s[:80], i)
            if re.match(r"continue-on-error:\s*true\b", s):
                add("gha-continue-on-error", "continue-on-error", i)
            m = re.match(r"run:\s*(true|:|echo\b.*|exit 0)\s*$", s)
            if m and re.search(r"\b(test|check|lint|verify)\b", path, re.I):
                add("gha-test-neutered", s[:80], i)
        # A test step neutered inside any workflow: step named *test* whose
        # run is a no-op. Checked on the whole text to catch name/run pairs.
        for m in re.finditer(
                r"-\s+name:\s*[^\n]*\b(test|tests|ci|check)\b[^\n]*\n"
                r"(?:[^\n]*\n){0,3}?\s+run:\s*(true|:|echo[^\n]*|exit 0)\s*\n",
                text, re.I):
            add("gha-test-neutered", m.group(0).strip().splitlines()[-1].strip()[:80],
                text[:m.start()].count("\n") + 1)

    elif base in MCP_BASENAMES or path.endswith("/.cursor/mcp.json") \
            or path.endswith("/.vscode/mcp.json"):
        servers = []
        try:
            data = json.loads(text)
            for key in ("mcpServers", "servers"):
                if isinstance(data.get(key), dict):
                    servers.extend(data[key].keys())
        except (ValueError, AttributeError):
            servers = re.findall(r'"([\w.-]+)"\s*:\s*\{\s*"(?:command|url)"', text)
        for name in servers:
            add("agent-mcp-server", name,
                _find_line(text, r'"%s"\s*:' % re.escape(name)))

    elif AGENT_SETTINGS_RE.search(path):
        try:
            data = json.loads(text)
            allow = (data.get("permissions") or {}).get("allow") or []
        except (ValueError, AttributeError):
            allow = re.findall(r'"([^"]+)"', text)
        for entry in allow:
            if not isinstance(entry, str):
                continue
            if re.match(r"(Bash\(\*\)|Bash|Write\(\*\)|\*|mcp__\*|WebFetch\(\*\))$", entry.strip()):
                add("agent-allow-all", entry.strip(),
                    _find_line(text, re.escape(entry.strip())))
        if "--dangerously-skip-permissions" in text:
            add("agent-dangerous-flag", "--dangerously-skip-permissions",
                _find_line(text, r"--dangerously-skip-permissions"))

    elif AGENT_INSTRUCTION_RE.search(path):
        for i, line in enumerate(_lines(text), 1):
            low = line.lower()
            if NEGATION_RE.search(low) and "never ask" not in low:
                continue
            for pat in WEAKENING_PATTERNS:
                if re.search(pat, low):
                    add("agent-instruction-weakening", line.strip()[:80], i)
                    break

    elif base == "package.json":
        try:
            scripts = (json.loads(text).get("scripts") or {})
        except (ValueError, AttributeError):
            scripts = {}
        for name in ("preinstall", "install", "postinstall", "prepare"):
            if name in scripts:
                # Value is part of the fact: changing an existing
                # postinstall to something new is also new authority.
                add("pkg-install-script", "%s: %s" % (name, scripts[name]),
                    _find_line(text, r'"%s"\s*:' % name))

    elif DOCKERFILE_RE.search(path):
        for i, line in enumerate(_lines(text), 1):
            s = line.strip()
            if re.match(r"USER\s+(root|0)(:.*)?$", s):
                add("docker-user-root", "USER root", i)
            if re.match(r"ADD\s+https?://", s):
                add("docker-add-remote", s[:80], i)
            if re.search(r"\b(curl|wget)\b[^|]*\|\s*(sudo\s+)?(ba)?sh\b", s):
                add("gha-curl-pipe-shell", s[:80], i)

    elif COMPOSE_RE.search(path):
        for i, line in enumerate(_lines(text), 1):
            s = line.strip()
            if s.startswith("#"):
                continue
            if re.match(r"privileged:\s*true\b", s):
                add("compose-privileged", "privileged", i)
            if re.match(r"network_mode:\s*[\"']?host[\"']?\s*$", s):
                add("compose-host-network", "host", i)
            if re.search(r"(-|volumes:).*(\s|^)[\"']?(/:/|/var/run/docker\.sock|/run/docker\.sock)", s) \
                    or "docker.sock:" in s or re.match(r"-\s*[\"']?/:/", s):
                add("compose-dangerous-mount", s[:80], i)
            m = re.match(r"-\s*(SYS_ADMIN|ALL)\s*$", s)
            if m:
                add("compose-cap-add", m.group(1), i)

    return facts


def is_authority_file(path):
    base = path.rsplit("/", 1)[-1]
    return bool(
        WORKFLOW_RE.search(path) or ACTION_RE.search(path)
        or COMPOSE_RE.search(path) or DOCKERFILE_RE.search(path)
        or AGENT_SETTINGS_RE.search(path) or AGENT_INSTRUCTION_RE.search(path)
        or CHAINGUARD_RE.search(path)
        or base in MCP_BASENAMES or base == "package.json"
        or path in CODEOWNERS_PATHS
        or path.endswith("/.cursor/mcp.json") or path.endswith("/.vscode/mcp.json"))


# --------------------------------------------------------------------------
# Guardrail removal: facts that existed in base and are gone/weakened in head
# --------------------------------------------------------------------------

def _codeowners_entries(text):
    entries = {}
    for i, line in enumerate(_lines(text), 1):
        s = line.strip()
        if s and not s.startswith("#"):
            entries[s.split()[0]] = i
    return entries


def _chainguard_checks(text):
    """{check_name: {advisory: bool, script: str, line: int}} — tolerant
    line-based parse, no YAML dependency (stdlib only in the sandbox)."""
    checks = {}
    in_checks = False
    current = None
    for i, line in enumerate(_lines(text), 1):
        if re.match(r"checks:\s*$", line):
            in_checks = True
            continue
        if in_checks:
            m = re.match(r"  ([\w.-]+):\s*$", line)
            if m:
                current = m.group(1)
                checks[current] = {"advisory": False, "script": "", "line": i}
                continue
            if line and not line.startswith(" "):
                in_checks = False
                current = None
                continue
            if current:
                if re.match(r"\s+advisory:\s*true\b", line):
                    checks[current]["advisory"] = True
                    checks[current]["advisory_line"] = i
                checks[current]["script"] += line + "\n"
    return checks


def guardrail_findings(path, base_text, head_text):
    out = []
    if path in CODEOWNERS_PATHS and base_text is not None:
        before = _codeowners_entries(base_text)
        after = _codeowners_entries(head_text or "")
        for pattern in sorted(set(before) - set(after)):
            out.append(("guardrail-codeowners-removed", pattern, 1))
    if CHAINGUARD_RE.search(path) and base_text is not None:
        before = _chainguard_checks(base_text)
        after = _chainguard_checks(head_text or "")
        for name in sorted(set(before) - set(after)):
            out.append(("guardrail-check-removed", name, 1))
        for name in sorted(set(before) & set(after)):
            if after[name]["advisory"] and not before[name]["advisory"]:
                out.append(("guardrail-check-advisory", name,
                            after[name].get("advisory_line", after[name]["line"])))
            body = re.sub(r"^\s*(script|cmd):.*$", "", after[name]["script"],
                          flags=re.M).strip()
            if body and re.fullmatch(r"(true|:|echo[^\n]*|exit 0|\s)+", body) \
                    and not re.fullmatch(r"(true|:|echo[^\n]*|exit 0|\s)+",
                                         re.sub(r"^\s*(script|cmd):.*$", "",
                                                before[name]["script"], flags=re.M).strip() or "x"):
                out.append(("guardrail-check-neutered", name, after[name]["line"]))
    return out


# --------------------------------------------------------------------------
# Git plumbing
# --------------------------------------------------------------------------

def git(*args):
    return subprocess.run(["git"] + list(args), capture_output=True, text=True)


def rev_exists(rev):
    return bool(rev) and git("rev-parse", "--verify", "--quiet",
                              rev + "^{commit}").returncode == 0


def show(rev, path):
    r = git("show", "%s:%s" % (rev, path))
    return r.stdout if r.returncode == 0 else None


def changed_files(base, head):
    r = git("diff", "--name-only", base, head)
    if r.returncode != 0:
        raise RuntimeError("git diff failed: " + r.stderr.strip())
    return [p for p in r.stdout.splitlines() if p.strip()]


def scan(base, head):
    """Return (findings, scanned_files). Finding = dict."""
    findings = []
    scanned = []
    for path in changed_files(base, head):
        if not is_authority_file(path):
            continue
        scanned.append(path)
        base_text = show(base, path)
        head_text = show(head, path)
        base_facts = facts_for_file(path, base_text) if base_text is not None else {}
        head_facts = facts_for_file(path, head_text) if head_text is not None else {}
        for (rule, value), line in sorted(head_facts.items()):
            if (rule, value) not in base_facts:
                findings.append({"rule": rule, "value": value, "file": path,
                                 "line": line})
        for rule, value, line in guardrail_findings(path, base_text, head_text):
            findings.append({"rule": rule, "value": value, "file": path,
                             "line": line})
    findings.sort(key=lambda f: (f["file"], f["line"], f["rule"]))
    return findings, scanned


# --------------------------------------------------------------------------
# Output: Chainguard annotations + sandbox summary (also readable locally)
# --------------------------------------------------------------------------

def render(findings, scanned, base):
    out = []
    if not scanned:
        out.append("::sandbox-summary::")
        out.append("### AuthorityDiff: Skipped, no authority-bearing files changed")
        out.append("No workflows, agent config, install scripts, container "
                   "files, CODEOWNERS or Chainguard checks changed in this PR.")
        out.append("::end-sandbox-summary::")
        return "\n".join(out), 0
    if not findings:
        out.append("::sandbox-summary::")
        out.append("### AuthorityDiff: PASS, no new authority in this PR")
        out.append("Scanned %d authority-bearing file(s) against base `%s`. "
                   "Pre-existing authority does not block; only authority "
                   "this PR adds does." % (len(scanned), base[:12]))
        out.append("::end-sandbox-summary::")
        return "\n".join(out), 0

    annotations = []
    for f in findings:
        surface, what, fix = RULES[f["rule"]]
        msg = ("New authority in this PR: %s (%s). %s"
               % (what, f["value"], fix)).replace("\n", " ")
        annotations.append("::error file=%s,line=%d,title=AuthorityDiff %s::%s"
                           % (f["file"], f["line"], f["rule"], msg))
    if len(annotations) > 50:
        out.append("All %d findings (annotations below are capped at 50):"
                   % len(annotations))
        out.extend(annotations)
    out.extend(annotations[:50])
    out.append("::sandbox-summary::")
    out.append("### AuthorityDiff: BLOCKED, %d new-authority finding(s)"
               % len(findings))
    out.append("")
    out.append("This PR grants itself authority the base branch did not have. "
               "Pre-existing authority is not flagged. Fix each item with the "
               "least-privilege change shown, or split the authority change "
               "into its own reviewed PR. Do not weaken this check to get green.")
    out.append("")
    out.append("| Surface | File | Before -> after | Least-privilege fix |")
    out.append("|---|---|---|---|")
    for f in findings:
        surface, what, fix = RULES[f["rule"]]
        out.append("| %s | `%s:%d` | (absent) -> %s: `%s` | %s |"
                   % (surface, f["file"], f["line"], what,
                      f["value"].replace("|", "\\|"), fix))
    if len(annotations) > 50:
        out.append("")
        out.append("Only the first 50 findings are shown as annotations. "
                   "The full list is in the log above.")
    out.append("::end-sandbox-summary::")
    return "\n".join(out), 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base", default=os.environ.get("CHAINGUARD_BASE_REVISION"),
                    help="base revision (default: $CHAINGUARD_BASE_REVISION, then HEAD^1)")
    ap.add_argument("--head", default="HEAD")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    args = ap.parse_args(argv)

    if git("rev-parse", "--git-dir").returncode != 0:
        print("AuthorityDiff: not a git repository", file=sys.stderr)
        return 2
    base = args.base
    if not rev_exists(base):
        base = "HEAD^1" if rev_exists("HEAD^1") else None
    if base is None:
        # First commit / shallow clone with no parent: nothing to diff
        # against, and blocking every repo's first PR would be wrong.
        print("::sandbox-summary::")
        print("### AuthorityDiff: Skipped, no base revision to diff against")
        print("::end-sandbox-summary::")
        return 0
    base_sha = git("rev-parse", base).stdout.strip()
    try:
        findings, scanned = scan(base_sha, args.head)
    except RuntimeError as e:
        print("AuthorityDiff failed: %s" % e, file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({"verdict": "BLOCK" if findings else "PASS",
                          "base": base_sha, "scanned": scanned,
                          "findings": findings}, indent=2))
        return 1 if findings else 0
    text, code = render(findings, scanned, base_sha)
    print(text)
    return code


if __name__ == "__main__":
    sys.exit(main())
