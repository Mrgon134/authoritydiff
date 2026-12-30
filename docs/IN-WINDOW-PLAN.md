# In-window plan: significant new work, 28-31 Jan 2027

Head start is allowed and disclosed: the scanner, tests and docs were built
before the window (30 Dec 2026). The following is reserved for the hacking
window (28 Jan 00:00 IST = 01:30 WIB, to 31 Jan 23:59 IST = 1 Feb 01:29
WIB) so the submission has substantial in-window work, as the rules require
for existing projects. Mention the head start in the submission.

- 28 Jan (WIB): connect the real Chainguard Checks org to the public repo;
  first real run; fix whatever the sandbox disagrees with (package names,
  base-revision env, annotation rendering). Run `chainctl checks validate`
  on both layouts. This is the biggest unknown and goes first.
- 28-29 Jan: best-save PR on real Checks (docs/BEST-SAVE-PLAN.md);
  catalogue polish from real output: tune any rule that misfires on our own
  repo, add 2-3 rules only if real runs suggest them (candidates:
  `workflow_run` trigger, `permissions: read-all` removal is NOT a finding,
  GitLab CI `allow_failure` if scope widens). Re-run full test suite.
- 29 Jan: Firedrill decision point. Default NO-GO (see report): only build
  the tiny web demo if main track is fully green and a full day remains.
- 30 Jan: record demo video <= 3 min (docs/DEMO-SCRIPT.md), publish blog
  (docs/BLOG-DRAFT.md) with real PR links, final README pass with real
  screenshots/links.
- 31 Jan: submit on WeMakeDevs well before 18:30 UK / 1 Feb 01:29 WIB
  close; verify submission page shows repo, video, blog; keep the rest of
  the day as buffer. No last-hour code changes after submit.
