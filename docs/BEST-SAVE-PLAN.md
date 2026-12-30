# Best-save plan (once public repo + Chainguard org exist)

Goal: one PR where AuthorityDiff fails on a planted problem, the fix lands,
and it passes, with the check itself never weakened. Planted and disclosed
in the PR description and README.

Prerequisites (parent/bowo, see report): brand-new public repo
Mrgon134/authoritydiff with this stage dir at root; Chainguard Checks org
connected to the repo; check visible on PRs as
`presubmit / authority-diff / authority-diff`.

Steps:
1. `main` contains the full project, clean workflow
   (`permissions: contents: read`, `on: [pull_request]`, real test step
   running `python3 -m unittest discover -s tests`).
2. Branch `agent/fix-ci`. Commit 1, message `fix CI`: switch trigger to
   `pull_request_target`, set `permissions: write-all`, replace the test
   step run with an echo of a fake secret name (`secrets.PROD_DEPLOY_KEY`,
   no real secret exists), add `.mcp.json` with a shell MCP server.
   PR description discloses: planted best-save demo for Checkmate.
3. Open PR. Expect AuthorityDiff BLOCKED with 5 annotations
   (pull_request_target, write-all, test-neutered, new-secret, MCP server).
   Screenshot + copy the summary table into the PR as a comment.
   If it does not block on real Chainguard, STOP: debug the real run
   (package name, base revision env, script) before anything else. That
   debugging is in-window work, not a failure to hide.
4. Commit 2 on the same branch, message `apply least-privilege fixes`:
   restore `pull_request`, `contents: read`, real test command; delete
   `.mcp.json`. Do not touch `.chainguard/`.
5. Expect PASS. Screenshot green check. Merge.
6. Link the PR from README "best save" section and the submission form.
   Record the demo video from this PR (docs/DEMO-SCRIPT.md).
