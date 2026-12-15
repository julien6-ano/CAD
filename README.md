# Certified Adaptive Discovery (CAD)

Code for the paper *Certified Adaptive Planning for Budgeted Information Discovery*.

CAD departs from a playbook only when a checked lower bound proves that the
departure keeps at least the playbook's expected discovery AUC under an
uncertain response model. This repository contains the components that build
and check this bound:

- the **frontier-flow compiler**, which builds the program that compares two
  continuations sharing an ordered block structure, without listing joint worlds;
- the **exact checker**, which verifies rational primal and dual witnesses in
  exact arithmetic, independently of the solver;
- the **AUC computation** with the paper's before-action convention;
- the **command builders** for the three EASM sources of the experiments:
  SSLMate Cert Spotter (CT), DNS with `dig`, and the Censys service index.

The aggregate experimental data, the script that recomputes the paper's AUC
table, and the Lean proofs are in the supplementary archive of the paper.
[REPRODUCIBILITY.md](REPRODUCIBILITY.md) maps each element of the paper to the
command that checks it.

## Installation

Python 3.10 or later is required. The checker and the tests use only the
standard library. The numerical solver and the plots need optional
dependencies:

```bash
python -m pip install -e '.[solver,plots]'
```

The experiments used Python 3.12.3, NumPy 1.26.4 and SciPy 1.11.4 (HiGHS).

## Run the tests

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

The 31 tests run in under a second, without network access or solver. They
check the AUC timing convention, the validation of rational primal and dual
witnesses, the world and frontier programs on small instances, and the
rejection of interrupted or invalid certificate searches.

## Repository layout

| Path | Content |
| --- | --- |
| `src/cad/evaluation/frontier_overlap_certificate.py` | `compile_frontier_flow`: frontier-flow program from local worlds, marginal constraints and two action orders (paper, Section 4.2). |
| `src/cad/evaluation/world_lp.py` | `compile_world_program`: explicit-world program with the same transition semantics, used to compare against the frontier program. |
| `src/cad/evaluation/frontier_lp_adapter.py` | Converts a flow into a linear program; `check_primal` and `check_finite_improvement` verify rational witnesses. |
| `src/cad/evaluation/junction_certificate.py` | `check_dual` and `certified_positive`: exact dual check of the lower bound. |
| `src/cad/evaluation/frontier_numeric.py`, `junction_numeric.py` | SciPy/HiGHS search for a dual witness under a time limit; every proposed witness is then checked exactly. |
| `src/cad/evaluation/acquisition_auc.py` | `before_action_auc`: discovery AUC (paper, Equation 1). |
| `src/cad/evaluation/candidate_selection.py`, `decision_workflow.py`, `decision_trace.py` | Candidate selection among checked bounds, with the unlisted-response correction, and JSON Lines decision records. |
| `src/cad/evaluation/conditional_constraints.py` | Conditional interval constraints on a frontier layer (extension under study, not used in the paper). |
| `src/cad/campaigns/` | Command builders and transport for CT, DNS and Censys queries, with a budget ledger. |
| `scripts/plot_paired_auc.py` | Draws the paired AUC differences of the paper from the per-pair score file. |
| `tests/` | Unit tests. |

## Example

Build `Action`, `Outcome` and `Block` objects from explicit local outcomes, then
call `compile_frontier_flow` with fact weights, initial facts, a budget and
marginal constraints. `search_frontier_bound` searches a dual witness for this
flow, and the exact checker accepts it only if every constraint holds in
rational arithmetic. `tests/test_certificate.py` gives complete small examples.

The frontier compiler takes fixed action orders and unit costs. A `verified`
status proves the bound for the declared program. A departure also needs a
strictly positive bound and the coverage assumption of the paper: a checked
witness does not prove that the true response model belongs to the uncertainty
set. Unknown, interrupted or invalid computations never count as certificates.

## Querying sources

The source modules need your own credentials, which are not included. Query
only targets you are authorized to assess, and respect the scope, terms and
rate limits of each source; the experiments spaced CT queries by at least
900 s.

## License

MIT, see [LICENSE](LICENSE).
