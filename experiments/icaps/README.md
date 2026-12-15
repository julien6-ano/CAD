# ICAPS v2 experiment preparation

The campaign is disabled (`execution.enabled: false`, `E7.live_enabled: false`). The CLI refuses E1 and E3–E7 because they lack integrated backends; enabling live mode never enables E7 execution. There is a restricted E2 backend, untested end-to-end, for fixed-order frontier models only. It requires a reviewed configuration with `execution.enabled` explicitly set to true, E2 `methods` set to `["Frontier-Fixed-Orders"]`, `CAD_ICAPS_ALLOCATED=1` on an allocated node, and an explicit run identifier. The default configuration names CAD-Full, for which no integrated adapter is available, so it remains blocked even if enabled. No legacy baseline script with fixed differences participates.

For each future experiment the following command displays a plan and requested instance count only, with no solver, generation, policy execution or source request. These commands were not run during preparation:

```sh
python -m experiments.icaps.runner --experiment E1 --config experiments/icaps/config.yaml --dry-run
python -m experiments.icaps.runner --experiment E2 --config experiments/icaps/config.yaml --dry-run
python -m experiments.icaps.runner --experiment E3 --config experiments/icaps/config.yaml --dry-run
python -m experiments.icaps.runner --experiment E4 --config experiments/icaps/config.yaml --dry-run
python -m experiments.icaps.runner --experiment E5 --config experiments/icaps/config.yaml --dry-run
python -m experiments.icaps.runner --experiment E6 --config experiments/icaps/config.yaml --dry-run
python -m experiments.icaps.runner --experiment E7 --config experiments/icaps/config.yaml --dry-run
```

Only after protocol review and the above E2 configuration changes, a future allocated-node invocation is `CAD_ICAPS_ALLOCATED=1 PYTHONPATH=src python -m experiments.icaps.runner --experiment E2 --config experiments/icaps/config.yaml --run-id RUN_ID`. This estimates the size and checks a numerical LP bound for the restricted fixed-order model; it does not evaluate the CAD-Full policy. A direct backend call independently checks the same execution lock and source/configuration fingerprints. The supervisor caps subprocess wall time and address space and records timeout/unknown/error statuses; E2 stores per-case model, rational primal and any checked dual. It has not been run end-to-end. Validate solver dependencies, limits, storage, crash recovery and code on the allocated platform before approval.

A limited E1 API exists in `e1_backend.py`; there is no E1 supervisor or CLI execution backend. Before E1 and E3–E7 can run, the missing controller, certified variants and WORLD-LP/MOT adapters need integration; resource isolation, interrupt recovery, episode provenance and source-policy execution also need implementation and review. For E7 an approved manifest, replay source and independent explicit approval of live mode are required. No number of episodes is inferred for E7 without that manifest.

The `benchmark.py` constructor is an explicitly synthetic *fixed-order*, two-action-per-block model compatible with the extracted frontier compiler. It computes the resulting frontier width and overlap; the second action requires a fact delivered by the first. Its joint-world sampler provides three explicitly specified dependence laws, with analytical adjacent-index equality probabilities. It supplies uniform nominal marginals, marginal uncertainty intervals and a labelled outside-support response; it does not implement arbitrary adaptive policies, learned models, calibrated conditional uncertainty, or a full experiment. The minimum frontier width for its retained-root design is 1. Configured width 0 is explicitly reported as unsupported and excluded from E2's planned count; no comparison at width 0 can be claimed until a suitable model is implemented. Anchor facts controlling width have zero weight and are delivered deterministically together, so larger measured width need not produce greater state diversity or computational difficulty; E2 records realized state and arc counts as well. Synthetic benchmarks are not real EASM observations.

`baselines.py` implements small Random, Playbook, Greedy and Nominal interfaces only. Other names in config are declarations, not working algorithms; `build_policy` rejects them. E2 uses a one-factor-at-a-time plan with one reference setting and no full Cartesian product; a difficult-instance set is not yet specified.

Future analysis reads existing records only. Example commands, after data have been obtained and validated:

```sh
python -m experiments.icaps.analysis --input experimental_results/icaps_v2/raw/RESULTS.jsonl --experiment E3 --metric auc --output experimental_results/icaps_v2/aggregated/E3-auc.csv
python -m experiments.icaps.artifacts --artifact planning_results.md --input experimental_results/icaps_v2/aggregated/E3-auc.csv
python -m experiments.icaps.artifacts --artifact auc_budget.pdf --input experimental_results/icaps_v2/raw/RESULTS.jsonl
```

The same interface accepts `exactness.md`, `planning_results.md`, `ablation.md`, `easm_results.md`, `scaling_variables.pdf`, `scaling_runtime.pdf`, `frontier_width.pdf`, `auc_budget.pdf`, `robustness.pdf`, `certification_rate.pdf`, `calibration.pdf`, and `easm_confidence_intervals.pdf`. Tables use GitHub Markdown. Each output requires its corresponding experiment and metric/parameter columns; absent or invalid inputs are errors and no placeholder data are made. EASM t intervals average repetitions by organization and assume independent organizations. Plotting needs the optional matplotlib dependency; t intervals additionally need SciPy. Outputs cannot overwrite existing files. Runtime plots refuse to hide censored or failed records.

The analysis functions assume supplied records are authentic; they cannot themselves establish provenance or prevent a researcher from supplying fabricated records. Preserve manifests and audit records.
