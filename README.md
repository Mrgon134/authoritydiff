# AuthorityDiff

**A Chainguard Check that blocks a PR — especially a coding agent's innocent
"fix CI" PR — from silently granting itself new authority.**

Your agent's tests are red. It "fixes" them: `permissions: write-all`, a
switch to `pull_request_target`, a new secret wired into the job, an MCP
server with shell access, a `postinstall` script, `privileged: true` — or it
quietly deletes the CODEOWNERS entry and makes the failing check advisory.
The PR is green. Reviewers see a small diff. Your repo just handed itself
the keys.

Static auditors flag all of that — including the authority your repo
already had for years — so teams turn them off. AuthorityDiff diffs
*authority facts* between the PR base and head and blocks **only on what
this PR adds**:

```
findings = facts(head) − facts(base)   +   guardrail removals
```

Pre-existing authority never blocks. Removing authority never blocks. That
is what makes it adoptable in any repo on day one, with no cleanup project
first.

## The best save (planted, disclosed)

We planted the classic agent save in our own repo: a "fix CI" PR that
switched the workflow to `pull_request_target`, set `permissions: write-all`,
echoed a production secret from the test step, and added a shell MCP server.
AuthorityDiff blocked it with five annotations, each carrying the
least-privilege fix. The follow-up commit applied those fixes — narrow
permissions, `pull_request`, real test command, no MCP server — and the
check passed. The check itself was never weakened. Reproduce it locally in
one command (see below); the same scenario runs on Chainguard Checks in the
linked PR. *(Link added once the public repo and Chainguard org exist.)*

## Install: copy one folder

The scanner is embedded in the check file. There is nothing else to install,
no other files to copy, and it needs **no network access**.

Directory layout (`.chainguard/ci/*.yaml`):

```bash
cp -r .chainguard /path/to/your/repo/
```

Single-file layout (you already have `.chainguard/ci.yaml`): copy the one
file next to it instead:

```bash
cp .chainguard/ci/authority-diff.yaml /path/to/your/repo/.chainguard/authority-diff.yaml
```

It appears on PRs as `presubmit / authority-diff / authority-diff`.
It is **blocking by design** — a guardrail that only advises is the thing
agents learn to ignore. To trial it first, add `advisory: true` to the
check, watch a few PRs, then remove it.

Run it locally, no Chainguard needed:

```bash
python3 authoritydiff.py                 # diff HEAD against HEAD^1
python3 authoritydiff.py --base main     # diff HEAD against main
python3 authoritydiff.py --json          # machine-readable
python3 -m unittest discover -s tests    # 13 deterministic tests
python3 tools/copy_proof.py              # copy-into-unseen-repo proof
```

## What it catches

Only authority-bearing files are parsed, so docs prose that merely
*mentions* `write-all` never blocks. Every finding is an `::error`
annotation at file:line with a least-privilege fix, plus a summary table
(surface, before → after, fix). At most 50 annotations; the full list is
printed to the log first when there are more.

| Surface | New authority blocked |
|---|---|
| GitHub Actions | `permissions: write-all`, new write scopes (incl. `id-token`), `pull_request_target`, new `secrets.*` access, actions pinned to a moving ref (`@main`/`@master`/`@latest`), `curl \| sh`, new `continue-on-error: true` |
| Agent config | New MCP servers (`.mcp.json`, Cursor/VS Code/Claude Desktop configs), allow-all tool permissions (`Bash(*)`, `*`, …) in `.claude/settings*.json`, `--dangerously-skip-permissions`, agent instructions that grant approval/sandbox bypass (`AGENTS.md`, `CLAUDE.md`, Cursor rules) |
| Install scripts | New or changed `preinstall` / `install` / `postinstall` / `prepare` in `package.json` |
| Containers | `USER root`, `ADD https://…`, `curl \| sh` in Dockerfiles; `privileged: true`, `network_mode: host`, host-root / `docker.sock` mounts, `cap_add: SYS_ADMIN/ALL` in Compose |
| Guardrails | CODEOWNERS entries removed, a Chainguard check deleted, a blocking check made `advisory: true`, a check script or CI test step replaced with a no-op (`true`/`echo`/`exit 0`) |

Exit codes: `0` pass/skip (including "no authority files changed" and
"no base revision"), `1` blocked, `2` tool error — a crash never looks
like a pass.

## How it differs from the checks you already know

- **zizmor / actionlint** audit workflow files *as they are*. Excellent at
  it — and they flag your repo's legacy sins on every PR until someone
  cleans them up, which is why they usually run advisory. AuthorityDiff
  answers a different question: *what authority did this PR just add?* Run
  both; they compose.
- **gitleaks / Key Catcher** find secret *values*. AuthorityDiff finds new
  secret *access* — the job that suddenly can read `PROD_DEPLOY_KEY`.
- **Test Guard** catches deleted tests. AuthorityDiff catches the wider
  move: muting (`continue-on-error`), neutering (test step → `echo`),
  deleting the check, or making it advisory — the guardrail-removal family,
  across every surface above, not just tests.

The unit of analysis is the *diff in authority*, across CI, agent config,
install scripts and containers at once — because that is the shape of an
agent's "fix".

## Fix it with your agent

Paste this into your coding agent when AuthorityDiff blocks a PR:

> AuthorityDiff blocked this PR for adding new authority. For each
> annotation, apply the least-privilege fix in the message: narrow
> permissions to the single job and scope needed, keep triggers on
> `pull_request`, remove secret access from jobs that run untrusted code,
> pin actions to SHAs, and restore any guardrail you removed or muted.
> Do not edit `.chainguard/` or CODEOWNERS to get green. If a widening is
> genuinely required, stop and explain why instead of applying it.

## Limitations, honestly

- Line-based parsing, not full YAML/JSON semantics for every surface
  (JSON configs are parsed properly; workflows/Compose are matched with
  anchored patterns). Exotic formatting can evade a rule; common agent
  output does not.
- It sees authority *declared in the repo*. Authority granted in a web UI
  (branch protection, org settings, cloud IAM) is out of scope.
- A PR that deletes `.chainguard/ci/authority-diff.yaml` itself removes the
  check before it can run. Pair it with CODEOWNERS on `.chainguard/` and a
  required-check rule so that deletion needs a human owner. (Deleting
  *other* checks, or making them advisory, is caught.)
- Intentional widenings block too — by design. Split them into their own
  PR where a reviewer can see "this PR grants authority" as the whole story.

## Built with

Chainguard Checks (Wolfi packages `bash`, `busybox`, `git`, `python-3.12`;
no network egress). Scanner is Python 3 standard library only, embedded in
the check YAML by `tools/build_check.py` from `authoritydiff.py` — a test
proves the embedded copy is byte-identical, so the two cannot drift.
Check layout and annotation conventions follow Chainguard's public
checks-examples (plug-and-play pattern). Built for the Checkmate AI
Security Hackathon (WeMakeDevs × Chainguard), Track 01: Build Your Own
Check, with a coding agent, by a human who can explain every rule.

MIT licensed. See [LICENSE](LICENSE).
