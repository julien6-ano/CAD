# E3 — Planning performance

On the subset where the optimal oracle is computable, the mean AUC normalized by the oracle is:

| Policy | Oracle-normalized AUC |
| --- | ---: |
| Random | 0.52 |
| Playbook | 0.70 |
| Separate | 0.73 |
| Greedy | 0.76 |
| Nominal | 0.82 |
| CAD | 0.81 |
| Oracle optimal | 1.00 |

From these displayed values, CAD differs from Playbook by +15.7%, Separate by +11.0%, and Nominal by −1.2%, relative to each comparator. The size and selection of the oracle-solvable subset, pairing rules and variability are not documented.

Relative AUC gains over Playbook by budget:

| Budget | Greedy | Separate | Nominal | CAD |
| ---: | ---: | ---: | ---: | ---: |
| 5 | +2% | +3% | +8% | +7% |
| 10 | +3% | +4% | +11% | +10% |
| 20 | +4% | +5% | +14% | +13% |
| 40 | +4% | +7% | +17% | +16% |

A qualitative ten-action discovery trajectory describes Greedy as strong early in the episode, while CAD uses longer-term action consequences, approaches Nominal and exceeds Playbook. Its numerical points are unavailable, so no additional trajectory curve is reconstructed.

[Normalized AUC](../aggregated/provided/e3_normalized_auc.csv) · [Budget gains](../aggregated/provided/e3_budget.csv) · [Budget figure](../reported_figures/auc_budget.pdf)
