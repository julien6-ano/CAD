# ICAPS v2: reported aggregates and future execution records

[Additional E1–E7 results](results/README.md) are organized by experiment in Markdown, with links to the corresponding data and figures.

`aggregated/provided/` contains the aggregate tables. The corresponding raw records, manifests and certificates needed for independent verification are unavailable in this workspace; see the [data and reconciliation note](aggregated/provided/README.md). `reported_figures/` and Markdown tables in `reported_tables/` are derived from these aggregates. The other directories (`raw/`, `traces/`, `certificates/`, `tables/`, `figures/`, and `manifests/`) are reserved for execution records and outputs. Historical data elsewhere are not automatically inputs to this pipeline.

From the repository root, regenerate the aggregate-based visualizations and tables with:

```sh
python experiments/icaps/plot_aggregated_results.py
python experiments/icaps/render_aggregate_tables.py
```

These commands read the CSVs and write their derived figures and tables; they do not execute experiments or solvers. Timeouts have no substituted numerical duration. The calibration figure displays computed formula intervals, not observed coverage.

The JSONL analysis format requires `experiment`, `run_id`, `instance_id`, `seed`, `method`, `status`, and `metrics`; figures also require `parameters`. The EASM confidence-interval plot additionally requires `organization_id` and `metrics.auc`, and averages repetitions within organization before a t interval across organizations. It assumes organizations are independent, and requires at least three. Timeouts and incomplete records must retain their status and cannot be treated as successes or zeros. Keep manifests, configurations, source responses or replay references, code versions, hashes, solver details, and certificates. Explicitly identify synthetic benchmark inputs and experimental observations.

See `experiments/icaps/README.md` for the disabled planning runner, the future commands, and prerequisites. No legacy baseline script with fixed differences participates in this pipeline.
