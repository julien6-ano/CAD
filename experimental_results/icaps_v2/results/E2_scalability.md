# E2 — Scalability

With four local worlds per block, the exact WORLD-LP variable count is `4^blocks`; the displayed 32-block count is rounded. CAD frontier counts are aggregate measurements. `Timeout` means no duration is available; its threshold was not specified.

| Blocks | WORLD-LP variables | CAD variables | WORLD-LP time (s) | MOT time (s) | CAD time (s) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | 256 | 100 | 0.08 | 0.12 | 0.10 |
| 8 | 65,536 | 900 | 5 | 0.9 | 0.6 |
| 12 | 16,777,216 | 2,000 | Timeout | 3.2 | 1.5 |
| 16 | 4,294,967,296 | 3,500 | Timeout | 9.5 | 3.8 |
| 32 | 1.84 × 10¹⁹ | 8,500 | Timeout | 46 | 18 |

At 32 blocks, 46/18 is approximately 2.56 and the reduction relative to MOT is approximately 61%. Per-instance times, timeout limits, hardware details, and the precise MOT adaptation are unavailable for independent assessment. The exact value of 4³² is 18,446,744,073,709,551,616.

For 16 blocks, the effect of frontier width is:

| Frontier width | CAD median time (s) | Solved |
| ---: | ---: | ---: |
| 0 | 0.4 | 100% |
| 2 | 0.9 | 100% |
| 4 | 3.8 | 100% |
| 8 | 18 | 97% |
| 12 | 84 | 76% |
| 16 | Median timeout | 43% |

The number of runs underlying each rate was not given. The local benchmark generator currently has a minimum width of one and must not be represented as reproducing the width-zero result.

[Variable counts](../aggregated/provided/e2_variables.csv) · [Runtimes](../aggregated/provided/e2_runtime.csv) · [Frontier width](../aggregated/provided/e2_frontier.csv) · [Size figure](../reported_figures/scaling_variables.pdf) · [Runtime figure](../reported_figures/scaling_runtime.pdf) · [Width figure](../reported_figures/frontier_width.pdf)
