# Reproducing the paper

The paper's results rest on three packages: this repository (certificate
code), the supplementary archive of the paper (aggregate data, arithmetic check
and Lean proofs), and the supplement PDF (full protocol, Section S2). The table
below maps each element of the paper to its check.

| Paper element | Where | Command |
| --- | --- | --- |
| Frontier program, exact checker, AUC convention | this repository | `PYTHONPATH=src python -m unittest discover -s tests -v` |
| Table 5: mean AUCs, mean paired difference +0.775, 27 wins and 5 losses | archive | `python3 check_aggregates.py` |
| Figure of paired AUC differences | this repository + archive | `python scripts/plot_paired_auc.py <archive>/data/paires.csv out.pdf` |
| Source-status and decision counts (C1–C3) | archive | `data/sources.csv`, `data/decisions.csv` |
| Theorems and propositions | archive | `cd lean && ./check.sh` (see `lean/README.md` and `lean/CLAIM_MAP.md`) |
| Integrity of the archive | archive | `sha256sum -c SHA256SUMS` |

None of these commands needs credentials. The tests, the arithmetic check and
the plot need no network access; the Lean checks need it once, to fetch the
pinned toolchain and Mathlib.

## Certificate and objective

The frontier compiler takes two fixed orders of unit-cost actions, explicit
local worlds, marginal constraints, initial facts, a budget and weights. It
uses `timing="before"` by default, as in the paper: a fact delivered by the
last budget unit adds nothing to the AUC. The numerical search proposes a dual
witness under a time limit; the exact checker then verifies it in rational
arithmetic. A verified bound holds for the declared program. It does not prove
that the true response model belongs to the uncertainty set (coverage).

The compiler distinguishes a failed response from an empty successful one.
`before_action_auc` pads an incomplete horizon only when the caller declares a
valid early stop, as in the paper.

## Experimental data

The EASM experiments ran five policies, eight repetitions each, on four
organizations, with a budget of five actions per episode: 160 episodes and
760 actions. The archive releases the per-pair AUCs of the five policies, the
step-level fact counts of Playbook and CAD, and the source-status and decision
counts. The raw responses describe assets of real organizations, so they are
released as aggregates only.

## Running a new campaign

The command builders prepare the queries of the paper:

- CT: SSLMate Cert Spotter, first page of DNS names on unexpired certificates,
  subdomains included;
- DNS: `dig` A or NS with one attempt and a 2 s resolver timeout, inside a
  60 s action timeout;
- service index: Censys host search.

A new campaign needs your own credentials and authorization for the targets.
Keep CT queries at least 900 s apart and give all policies the same initial
state, budget, catalogue, scope rules and error treatment. Record each action
with its episode, decision, input, source, timestamps, status, cost and
response; keep empty successes, failures, truncated responses and actions that
did not run distinct. For each decision, keep the uncertainty set, local
worlds, marginal constraints, solver status and rational witness, so that the
exact checker can verify it afterwards. Live sources change over time, so a
new campaign measures new responses rather than replaying the original ones.
