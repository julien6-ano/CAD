# Certified Adaptive Discovery (CAD)

This repository contains selected code related to the paper *Certified Adaptive Discovery for Budgeted External Attack Surface Management*. It provides an exact certificate checker, a restricted frontier-flow compiler, an AUC utility, and source-specific acquisition components.

**Reproducibility status:** the repository does not contain a complete implementation of the experimental controller or the native traces and individual witnesses used to check the reported results. It therefore cannot reproduce the paper's experiments end to end or independently verify every reported result. No claim is made that these selected files are the exact versions used in the reported campaign.

## Repository contents

- `src/cad/evaluation/frontier_overlap_certificate.py` builds a frontier-flow linear program from local worlds, marginal constraints, and two fixed action orders. It supports unit-cost actions and uses the paper's before-action AUC convention by default. It does not implement the full class of adaptive policies described in the paper.
- `src/cad/evaluation/frontier_lp_adapter.py` converts a flow to a linear program and checks a rational primal witness. `junction_certificate.py` checks a rational dual witness. The numeric modules can use SciPy/HiGHS to propose a dual witness, which is then checked exactly. A `verified` status establishes a lower bound for the declared program; a departure additionally requires a strictly positive bound and the paper's applicable assumptions, including coverage.
- `src/cad/evaluation/acquisition_auc.py` computes before-action AUC from supplied utility states. It does not derive these states from raw responses.
- `src/cad/campaigns/` contains components for preparing SSLMate CT and DNS commands and for Censys queries. They do not form an integrated campaign runner. In particular, they do not enforce the paper's CT spacing, a whole-action timeout, or end-to-end trajectory capture.
- `scripts/plot_paired_auc.py` creates the paired AUC plot from a supplied CSV and checks the expected aggregate values. It cannot verify the acquisitions or reconstruct missing trajectories.
- `tests/` exercises the available software with small inputs held in memory. The tests do not represent the reported experimental data.

## Requirements and installation

Python 3.10 or later is required. The exact rational checker and software tests use the Python standard library. The optional numerical solver and plotting dependencies can be installed with:

```bash
python -m pip install -e '.[solver,plots]'
```

The dependency ranges specify declared minimum versions, not the exact software versions used for the reported campaign. The acquisition components additionally require appropriate source access; the command builders expect `curl` or `dig` when their commands are eventually executed. Use authorized infrastructure and respect the scope, terms and rate limits of each source. Credentials are not included.

## Run the software checks

From the repository root:

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

The tests make no network requests and use no real solver. They check the AUC timing convention, rational primal and dual witness validation, and rejection of interrupted or invalid certificate searches using mocked backends. Passing them does not establish model coverage or validate the experimental results.

## Use the certificate components

Construct `Action`, `Outcome` and `Block` objects from explicit local outcomes, then call `compile_frontier_flow` with fact weights, initial facts, a budget and marginal constraints. `search_frontier_bound` takes that flow and an exact rational primal witness. The caller must ensure that the supplied program represents the intended comparison and justify its assumptions. See `tests/test_certificate.py` for in-memory checks of the available interfaces.

The frontier compiler does not generate candidate actions, calibrate the uncertainty set, orchestrate policy execution, or represent every outcome type and dependency in the paper's general model. It assumes fixed action orders and unit costs. Unknown, interrupted or invalid computations must not be used as positive certificates.

## ICAPS revision preparation

The working tree contains a disabled, development-stage plan for E1--E7 in
`experiments/icaps/`; see its README for configuration, future commands and
the exact list of missing integrations. The new result directory is
`experimental_results/icaps_v2/` and is separate from historical material.
No experiment is run by installing the package or importing these modules.

- `conditional_constraints.py` adds rational interval rows for events that
  are explicitly representable on a retained frontier layer. Zero-mass
  contexts leave the rows vacuous. The general correspondence theorem and
  complexity of such extensions still require proof.
- `candidate_selection.py` selects among supplied finite flows and exact
  primal/dual witnesses using first-certified, nominal-ranked or best-bound
  ordering. The optional `search_and_select` function calls the existing bounded
  solver for each supplied flow when explicitly invoked. Neither function
  enumerates actions or executes them.
  Its optional local or global omitted-outcome correction requires an explicit
  bound valid on *all* omitted responses; the caller must justify the bound and
  the model coverage. A positive omitted mass without a bound cannot certify a
  departure. The optional gap concerns the complete supplied candidate set and
  the uncorrected finite LP objectives; it is unavailable after correction or
  when any candidate lacks a valid primal upper bound.
- `decision_trace.py` serializes supplied decision records and stores large
  attachments by SHA-256. It does not validate the semantic correctness of a
  decision or certificate. Callers must do so and must remove credentials
  before writing records. Concurrent workers should write separate JSONL files.
  `decision_workflow.py` connects checked supplied candidates to these records;
  its records describe a proposed selection, not an executed action.
- `world_lp.py` builds a bounded explicit-world LP for the existing fixed-order
  model. It shares transition semantics with the frontier compiler and cannot
  independently validate those semantics; it is not a general adaptive policy
  or a multimarginal-transport implementation.
- [Additional E1--E7 results](experimental_results/icaps_v2/results/README.md)
  are organized by experiment in Markdown, with aggregate CSVs and figures.
  The accompanying documentation records the limits of independent verification.

The available code is not yet a complete adaptive CAD campaign controller.
In particular, the experiment runner must remain locked until its documented
missing execution backends, resource isolation, trace integration, and
protocol-specific checks have been implemented and reviewed. A configured
method name or planned figure is not a completed implementation or a result.
