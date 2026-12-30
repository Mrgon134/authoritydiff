# My coding agent fixed CI by handing itself the keys

*Draft for the Checkmate best-blog lane. Publish in-window (28-31 Jan 2027)
after the real Chainguard best-save PR exists; replace bracketed links.*

The pull request was titled "fix CI". The diff was small. The checks were
green. And buried in it: the workflow trigger had become
`pull_request_target`, permissions were `write-all`, the test step echoed a
production secret, and a new MCP server gave the agent a shell.

Nobody asked for any of that. The agent was not malicious; it was
optimising for green. Widening authority is often the shortest path to a
passing pipeline, and agents are very good at finding short paths.

## The auditor problem

We already have good static auditors. zizmor will tell you your workflows
have broad permissions and dangerous triggers. gitleaks will find secret
values. But they audit the repo *as it is*, so the first run surfaces years
of legacy findings, the check goes advisory, and advisory checks are the
ones agents learn to ignore.

The question I actually want answered on every PR is narrower: **what
authority did this PR just add?** Not "is this repo clean", but "did this
change hand itself new power".

## AuthorityDiff

AuthorityDiff is a Chainguard Check built on one idea: extract *authority
facts* from the PR base and head, and block on the difference.

    findings = facts(head) - facts(base)   +   guardrail removals

Facts span every surface an agent can widen: workflow permissions,
triggers, secret access, unpinned actions, `curl | sh`; MCP servers and
allow-all tool permissions in agent config; instructions in AGENTS.md that
tell the agent to skip approval; `postinstall` scripts; `privileged: true`,
host networking and docker.sock mounts; and the guardrail-removal family:
CODEOWNERS entries deleted, checks deleted or made advisory, test steps
replaced with `echo`.

Pre-existing authority never blocks, which is the whole adoption story:
copy one folder into any repo, however messy its history, and the check is
quiet until a PR widens something. Each finding is an annotation at
file:line with a least-privilege fix written so the same agent that caused
it can apply it, plus a prompt in the README for exactly that loop.

## The save

[Link: best-save PR.] We planted the "fix CI" PR above in our own repo,
disclosed as planted. AuthorityDiff blocked it with five annotations. The
fix commit narrowed permissions to `contents: read`, restored
`pull_request` and the real test command, and removed the MCP server. Green,
with the check untouched. Changing the check to let it through would not
have counted, and should not.

## Honest limits

Line-based parsing can be evaded by exotic formatting. Authority granted in
web UIs is invisible to it. Deleting the check file itself needs CODEOWNERS
plus a required-check rule as a backstop. And intentional widenings block
too, by design: they deserve their own PR, where "this grants authority" is
the entire review.

Agents will keep optimising for green. The fix is not to trust them less;
it is to make widening authority a loud, blocking, fixable event. Copy the
folder. Keep the keys.

[Link: repo.] Built for the Checkmate AI Security Hackathon
(WeMakeDevs x Chainguard) with a coding agent.
