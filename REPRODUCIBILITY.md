# Reproducibility details

The released source code covers components of the method described in the paper. It is not a complete reproduction package for the reported study. In particular, the link between these files and the reported campaign has not been established by a campaign manifest.

## Certificate and objective

The frontier compiler takes two fixed orders of unit-cost actions, explicit local worlds, marginal constraints, initial facts, a budget and weights. It defaults to `timing="before"` to match the paper's AUC: a fact delivered after the final budget unit does not contribute to the sum. The exact checker verifies the feasibility of a rational primal witness and a dual lower bound. The numerical search proposes a dual witness and then checks it exactly; it does not select actions. A bound verified for a supplied linear program does not establish that the real response model belongs to the uncertainty set.

The compiler is not an implementation of arbitrary adaptive continuations or heterogeneous action costs. It distinguishes a failed response from an empty successful response, but does not natively distinguish all unobserved, truncated and out-of-support outcomes. The caller must handle those cases conservatively. The checker requires an explicit feasible primal witness. The numeric deadline is checked between stages and passed to the backend; it cannot forcibly preempt every blocked calculation.

`acquisition_auc.before_action_auc` computes exact AUC from supplied utility values. An incomplete horizon is padded only if the caller explicitly declares a confirmed stop. The caller must establish that declaration and reconstruct the utility values from valid responses.

## Acquisition components

- The CT command builder prepares a Cert Spotter query; `after=None` selects the first page. It also permits other pages when explicitly given a cursor. It does not execute the command, enforce the paper's 900-second spacing or record a trajectory. Its exact correspondence with the reported campaign is not established.
- The DNS builder prepares `dig` A or NS with one attempt and `+time=60`. This resolver setting is not a 60-second timeout around the entire acquisition. No command is executed by the builder.
- The Censys modules provide a host query and a separate first-page certificate-search diagnostic. They require appropriate credentials and a budget ledger. Scope checks, remote allocation, policy integration and recording command–response pairs are not provided as an end-to-end runner. The precise search used by the paper's single-source comparison is not established by these modules.

The prepared commands are declarations, not authorization to run a campaign. Respect the target scope, source terms, rate limits and data-retention requirements when building an authorized runner. Credentials and configuration files are not included.

The CT status marker and page-command schema use the `CAD` prefix in this release. Historical traces that used different markers or schema identifiers require explicit conversion; they are not silently compatible.

## Missing study material

This release does not contain a complete implementation of the five experimental policies, the online controller, the Hoeffding calibration pipeline described in the paper, native command and response logs, or individual primal/dual witnesses from the reported decisions. The exact versions of the study's software and complete campaign configuration are not established here. Aggregated results alone cannot reconstruct unexecuted actions or verify model coverage. Consequently the available modules and checks cannot reproduce the full experiments or independently validate every reported result.
