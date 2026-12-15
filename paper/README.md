# ICAPS revision: development sources

This directory contains a **development manuscript** (`article.tex`) and a
companion development supplement (`appendix.tex`). The CAD repository did not
contain the historical manuscript or its Lean listings. These small standalone
documents preserve that separation: they do not replace the historical article,
its supplement, or its results. The originals are maintained separately in the
ASGARD workspace.

The texts describe proposed theory, proof obligations and future protocols;
the supplement also presents additional aggregate benchmark and EASM results.
The underlying execution records and certificates are not available for
independent verification. The documents do not claim new formal proofs. The
conditional flow identities are stated with explicit event-representability
requirements and zero-probability semantics. Integration into a submission
requires proving the stated obligations and reconciling the development text
with the established manuscript.

From this directory, compile the standalone drafts with:

```sh
pdflatex -interaction=nonstopmode -halt-on-error article.tex
pdflatex -interaction=nonstopmode -halt-on-error appendix.tex
```

The article includes the tables and figures derived from the available
aggregates in `../experimental_results/icaps_v2/{reported_tables,reported_figures}`.
It also reserves optional paths for results computed from future execution
records; missing outputs produce textual development notices, never values.
Inspect all included results, citations, and the final conference layout
before submission. Compilation does not execute experiments or query sources.
