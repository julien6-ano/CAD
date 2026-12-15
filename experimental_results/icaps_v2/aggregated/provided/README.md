# Supplied aggregate results

These CSV files contain supplied aggregate tables. The underlying run-level
results, manifests, software versions, raw observations and individual
certificates have not been provided here, so the tables do not independently
verify their origin, the reported solver status or the claimed formal proof. The CSV files are
aggregate reports, not a reconstruction of individual benchmark instances or
EASM episodes. The import did not execute an experiment, solve a program or
query an external source.

## Contents and meaning

| File | Reported quantity |
| --- | --- |
| `e1_exactness.csv` | Counts, maximum reported certified error and accepted invalid certificates for each method. Blank certificate counts mean not provided. |
| `e2_variables.csv` | Number of blocks and WORLD-LP variable count derived from `4^blocks`; CAD variable counts are reported measurements. The 32-block WORLD-LP value is rounded to `1.84e19`; the exact formula gives 18446744073709551616. |
| `e2_runtime.csv` | Reported method times in seconds. Empty WORLD-LP times are timeouts, whose thresholds were not provided. |
| `e2_frontier.csv` | Reported CAD times and solved percentages at 16 blocks. At width 16 the median is reported only as a timeout, without a numerical value or timeout threshold. |
| `e3_normalized_auc.csv` | Mean AUC normalized by the oracle on the subset where the oracle was computed, as described in the report. Sample sizes are not supplied. |
| `e3_budget.csv` | Reported relative AUC gains over the playbook, in percentage points of relative gain. |
| `e4_robustness.csv` | Reported relative AUC gains over the playbook under a covered model, in percent. |
| `e4_certification.csv` | Reported certification rates on common histories and candidates, in percent. |
| `e5_ablation.csv` | Reported relative AUC gain, certification rate and median time. A blank rate is not supplied. The independence variant carries the limitation in its notes field. |
| `e6_calibration_formula.csv` | Rounded calculations from the stated formula with `K=40`, `alpha=0.05` and frequency 0.55. They are illustrative formula values, not independently measured results. |
| `e7_easm_auc.csv` | Reported aggregate EASM AUCs, rounded to three decimal places. |
| `e7_easm_budget.csv` | Relative EASM gains over the playbook, in percent. At budget 5 they are calculated from the displayed rounded AUCs; at budgets 10 and 20 they are supplied aggregates. |
| `e7_easm_budget_original.csv` | Archived input table, including its initial budget-5 values before reconciliation with the displayed AUCs. |

`reported` indicates the supplied status, not independent
verification. Empty numeric fields do not mean zero. Percent columns contain
the numeric percentages shown in the report, not fractions. The report's
qualitative claims about confidence intervals, non-inferiority, runtime
advantages and certificate verification do not provide all supporting inputs;
no confidence interval, sample size, episode, witness or raw measurement is
invented here. An experimental agreement on finitely many instances is not a
formal proof of a general theorem.

## Reconciliation for EASM at budget 5

The EASM AUC table contains Playbook 10.744, Greedy 10.975, Separate 11.313,
Nominal 11.519 and CAD 11.519. Relative to the rounded Playbook AUC, these
imply gains of approximately 2.15%, 5.30%, 7.21% and 7.21%, respectively.
The original budget-5 gain table listed 2.0%, 3.5%, 6.5% and 6.0%. Its
differences for Separate, Nominal and CAD are too large to be explained by
rounding the displayed AUCs to three decimals. The working budget table now
uses the recalculated, one-decimal values 2.2%, 5.3%, 7.2% and 7.2% at budget
5. The initial table is retained in `e7_easm_budget_original.csv`. No change
was made to the supplied budget-10 and budget-20 entries.

The report also claims strictly positive 95% confidence intervals and
non-inferiority within 2%, but supplies neither interval endpoints nor the
organization-level paired observations, sample size, method or test details
needed to verify these claims. The report does not supply the numerical
trajectory points needed for its qualitative E3.3 description, nor the E6.2
certification rates or empirical coverage values.

## Evidence needed to link and audit the results

Preserve the originating configuration, code revision and environment,
per-run and per-instance outputs, seeds, method definitions, timeout and memory
limits, primal and dual witnesses, verifier results, EASM source/decision
records and an analysis manifest mapping records to each aggregate. The exact
MOT adaptation, confidence interval and non-inferiority procedures, EASM
organization identities and sample selection also need documentation. Until
then the tables should be described as supplied aggregates, not presented as
independently reproduced or as an accessible archive of complete certificates.
