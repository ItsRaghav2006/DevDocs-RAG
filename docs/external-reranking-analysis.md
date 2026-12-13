# Saved reranking failure analysis

Offline analysis of saved training results only. No inference or benchmark reruns.

## scifact

Candidate-membership violations: 0. Saved reranked IDs all belong to the saved 30-candidate hybrid pool.
Candidate occurrences above 512 whitespace words: 64. This is a length diagnostic, not a measured tokenizer truncation count.

- helped: 35 queries; median of per-query median candidate word counts 201.5.
- harmed: 39 queries; median of per-query median candidate word counts 206.5.
- unchanged: 126 queries; median of per-query median candidate word counts 213.5.

## stackoverflow

Candidate-membership violations: 0. Saved reranked IDs all belong to the saved 30-candidate hybrid pool.
Candidate occurrences above 512 whitespace words: 1502. This is a length diagnostic, not a measured tokenizer truncation count.

- helped: 28 queries; median of per-query median candidate word counts 208.0.
- harmed: 131 queries; median of per-query median candidate word counts 232.5.
- unchanged: 141 queries; median of per-query median candidate word counts 222.5.

## Verified findings and hypotheses

Verified: reranking reorders the same saved hybrid candidate pool. The saved output associates scores with native IDs; no candidate-set substitution was found. This is an artifact consistency check, not a fresh verification of model pair scoring. The observed nDCG changes are ranking changes against the unchanged qrels.

Potential truncation: native documents are passed without research chunking. Long word counts indicate risk but do not establish token lengths or the exact model token budget consumed. The historical artifacts do not record tokenizer outputs, per-pair truncation masks, or pre-truncation token counts. Exact truncation effects cannot be reconstructed from word counts.

Hypotheses requiring later controlled study: cross-encoder domain transfer, long query/document truncation, and incomplete relevance judgments could contribute to losses. No causal attribution is established by this offline analysis. Candidate-order tie effects also remain a possible confounder; the production reranker preserves input order for equal scores.

Historical results and their checksum manifests were read and verified, not modified.
