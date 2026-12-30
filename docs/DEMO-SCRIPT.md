# Demo script (<= 3:00)

One take, screen recording, English narration. Rehearse the commands; every
step below is proven locally by `tools/copy_proof.py`.

| Time | Shot | Narration |
|---|---|---|
| 0:00-0:20 | Terminal: a coding agent's PR titled "fix CI", diff on screen | "My agent fixed CI. Look closer: pull_request_target, write-all permissions, a production secret echoed from the test step, and a shell MCP server. The PR is green. Nobody widened anything on purpose." |
| 0:20-0:45 | Open the PR checks: `presubmit / authority-diff` red; click through 5 annotations | "AuthorityDiff is a Chainguard Check that diffs authority, not code. It blocks only what this PR adds: five findings, each at file and line, each with the least-privilege fix. The write-all that was already on main? Not flagged. Legacy noise is why teams disable auditors; this has none." |
| 0:45-1:20 | Summary table zoom; paste the agent-fix prompt from the README into the agent | "Every finding carries a fix an agent can apply. I paste the fix prompt, and the agent narrows permissions, drops back to pull_request, restores the real test command, removes the MCP server. It does not touch the check." |
| 1:20-1:45 | Push; check goes green | "Same PR, green now, and the authority is gone. That is the save: blocked, fixed, passed, check never weakened." |
| 1:45-2:30 | Fresh unrelated repo on screen; `cp -r .chainguard` into it; open a PR adding `privileged: true` + postinstall; check blocks | "Install is copying one folder. The scanner is embedded in the check file, no network, nothing else to add. Here it is in a repo it has never seen, catching a privileged container and an install script." |
| 2:30-3:00 | Rules table from README, then repo URL | "Workflows, agent config, install scripts, containers, guardrail removal: one diff of authority across every surface an agent can widen. AuthorityDiff. Copy the folder, keep the keys." |

Fallback if Chainguard UI is slow on recording day: run the identical flow
locally (`python3 tools/copy_proof.py`) and show the real Chainguard run
from the best-save PR as a still. Never fake a green check.
