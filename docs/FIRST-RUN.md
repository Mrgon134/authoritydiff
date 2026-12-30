# First Chainguard Checks run

This clean documentation change exists to prove the installed Chainguard
Checks app triggers on this repository and that AuthorityDiff passes a
pull request that grants no new authority.

Validated locally with chainctl 0.2.438:

    chainctl checks validate .
    workflow authority-diff (.chainguard/ci/authority-diff.yaml)
    ok: the document lowers

Checks entitlement was enabled for the organization with
`chainctl develop init` (free Starter allowance, 500 vCPU-hours/month).
This follow-up commit re-triggers the clean pull request run.
