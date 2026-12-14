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

These components do not select candidate actions, calibrate the uncertainty set, orchestrate policy execution, or represent every outcome type and dependency in the paper's general model. The frontier compiler assumes fixed action orders and unit costs. Unknown, interrupted or invalid computations must not be used as positive certificates.

## Plot paired AUC differences

Given a CSV containing the required organization–repetition pairs:

```bash
python scripts/plot_paired_auc.py INPUT.csv OUTPUT.pdf
```

The CSV must contain `scenario`, `repetition`, `C`, `R` and `N`, with four groups `F1`–`F4` and eight repetitions per group. The script checks the reported counts and averages. The CSV is not included in this repository.

## Missing material

The complete controller and policy implementations, the paper's Hoeffding calibration pipeline, the exact runtime environment and campaign configuration, raw command–response traces, and individual certificate witnesses are not present in this release. These omissions prevent an exact rerun and independent reconstruction of the paper's full experimental analysis. The code and the paper should be interpreted with this scope in mind. See [REPRODUCIBILITY.md](REPRODUCIBILITY.md) for the available components and deviations in more detail.
