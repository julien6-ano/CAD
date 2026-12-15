# E5 — Ablation study

The following aggregates concern fully solved instances. CAD-World and CAD-Full are compared on instances solved by both without timeout.

| Variant | AUC gain over Playbook | Certification rate | Median time |
| --- | ---: | ---: | ---: |
| CAD-Full | +8.0% | 38% | 1.2 s |
| CAD-World | +8.0% | 38% | 15.0 s |
| CAD-Separate | +3.5% | 18% | 1.4 s |
| CAD-Nominal | +8.5% | — | 0.3 s |
| CAD-Unconditioned | +5.2% | 25% | 1.0 s |
| CAD-Independent | +6.1% | 49% | 0.8 s |

CAD-Independent uses an independence-restricted model; its certification rate does not establish coverage when responses are dependent. The solved-subset size and censoring by method are not specified. A dash means the rate was not supplied.

For these completed instances, CAD-Full and CAD-World have equal displayed gains and certification rates but different median times. The other comparisons describe how separate bounds, conditioning, an independence restriction and nominal planning affect the observed aggregates; they do not establish that the same relationships hold outside these instances or that model coverage is satisfied.

[Ablation data](../aggregated/provided/e5_ablation.csv)
