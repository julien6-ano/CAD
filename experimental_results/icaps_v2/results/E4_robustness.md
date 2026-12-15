# E4 — Robustness and certification

Relative AUC gains over Playbook under covered models and certification rates on common histories and candidates:

| Uncertainty | Nominal gain | Separate gain | CAD gain | Separate certified | CAD certified |
| --- | ---: | ---: | ---: | ---: | ---: |
| Low | +12% | +7% | +11% | 45% | 72% |
| Moderate | +9% | +4% | +8% | 26% | 55% |
| High | +3% | +1% | +5% | 12% | 30% |
| Very high | −4% | 0% | +1% | 2% | 8% |

The guarantee depends on model coverage and can fail when coverage is violated. A correction for unlisted responses requires its contamination and loss-bound assumptions; it does not address arbitrary model misspecification. Distributions, denominators and per-run outcomes are unavailable. The earlier EASM summary reports that separate bounds were nonpositive for 34 of the 56 CAD certificates on the same comparisons.

[Robustness data](../aggregated/provided/e4_robustness.csv) · [Certification data](../aggregated/provided/e4_certification.csv) · [Robustness figure](../reported_figures/robustness.pdf) · [Certification figure](../reported_figures/certification_rate.pdf)
