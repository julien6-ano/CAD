# E6 — Calibration

For `K = 40`, `α = 0.05`, observed frequency `0.55`, and `ε = √(ln(2K/α)/(2N))`, the following values are rounded **calculations from the formula**, not independently measured coverage results:

| Independent observations N | Margin ε | Interval |
| ---: | ---: | ---: |
| 20 | 0.429 | [0.121, 0.979] |
| 50 | 0.272 | [0.278, 0.822] |
| 100 | 0.192 | [0.358, 0.742] |
| 200 | 0.136 | [0.414, 0.686] |
| 500 | 0.086 | [0.464, 0.636] |
| 1,000 | 0.061 | [0.489, 0.611] |

As N increases and the intervals narrow, certification rates are described as
rising for CAD Conditional, CAD Unconditioned and Separate. Repeated
simulations are described as giving empirical coverage consistent with the
95% bound under its assumptions. The rates, coverage counts, replication counts
and sample design are unavailable for quantitative checking. These formula
intervals do not establish coverage of future responses.

[Formula values](../aggregated/provided/e6_calibration_formula.csv) · [Interval figure](../reported_figures/calibration.pdf)
