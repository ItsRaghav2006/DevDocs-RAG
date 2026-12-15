# Proposed evidence coverage protocol

Historical Phase 1E metrics and raw artifacts retain their existing hashes.
The pilot and its labels remain unchanged by this proposal.

## Findings

The production parser removes heading lines from block text. The research
adapter preserves offsets for retained block tokens, so a source span that
includes a heading cannot be fully contained in any current chunk. Development
fp011 and fp013 both use Body lines 58–64. Their heading token requirement
caps all-required-evidence at 27/29 for these development queries.

The historical implementation also requires each entire span to fit in a single
chunk. If retained source tokens for a span cross several chunks, their union
can cover the source while the historical metric remains zero. The Phase 1E
development audit found no additional unmatchable spans caused solely by this
condition. Synthetic examples establish the general limitation.

## Proposed correction for a future version

1. Define a versioned evidence projection that classifies source tokens as
   heading, content, or formatting. Preserve the original annotation and raw hash.
2. For content-only coverage, derive a mask of tokens emitted by the parser and
   label the metric explicitly as projected-content evidence coverage. Report
   original-token coverage separately so dropped headings cannot disappear
   silently from the result.
3. At each chunk cutoff K, union exact source offsets across the retrieved
   chunks of the same revision-specific document. A span is covered only when
   all required projected offsets occur in that union. Identical wording at
   another location cannot satisfy the span.
4. Report per-span coverage fractions, full coverage, and the proportion that
   was representable in the indexed corpus. Aggregate only according to a
   predeclared denominator policy.
5. Separately investigate a research chunker that includes headings in the
   model input and maps their source offsets. That changes retrieval inputs,
   so use new indexes, protocol versions and runs.

Use a new protocol name such as source-token-union-v2 after approval and
verification. The name is a proposal rather than an implemented metric.
Compare it with historical strict single-chunk scores in distinct report
columns. Do not overwrite or relabel earlier results.

## Required tests and review

Validate heading-only spans, mixed heading/content spans, adjacent/overlapping
chunks, split code blocks, repeated identical passages at different offsets,
Unicode and CRLF source, and version-mismatched source IDs. Token projection
must be inspectable and deterministic. Human reviewers must decide whether
heading content is required to answer each question before promoting projected
coverage to a primary benchmark metric.

External datasets with relevance qrels alone cannot support either evidence
metric. Their evidence coverage stays unavailable until independently annotated
source spans exist.
