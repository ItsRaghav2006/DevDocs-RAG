# FastAPI pilot annotation changelog

## 0.2.1

Independent AI-assisted source review assigned 43 Accept and 7 Revise
decisions to version 0.2.0. All seven revisions were applied below.
The 50 questions retain their splits and category counts.

| Query | Correction |
| --- | --- |
| fp001 | Extended First Steps span through line 222 to include the actual path and closing fence. |
| fp002 | Body grade 1 became 3 for direct name-based path input binding. Added Query grade 1 for partial support at lines 115–119. |
| fp007 | Named the Query Parameters page to distinguish its limit=10 example from dependency pagination with limit=100. |
| fp010 | Extended the diagnostic excerpt through Query line 157 to include complete JSON and its closing fence. |
| fp025 | Replaced the weak two-source synthesis with mixed async/def dependency support and the slash-capturing file route converter. |
| fp026 | Added partial relevance grade 1 for Body, Dependencies and Response because they mention integrating into OpenAPI. |
| fp039 | Included the supported 404 status explicitly in the missing-record reference answer. |

Input and output hashes, per-question justifications and all 350 grade reviews
are recorded under `benchmarks/reviews/ai-assisted-v0.2.0/`.
The directory includes the input snapshot for provenance.
The review is explicitly AI-assisted. Human reviewer fields remain blank.

## 0.2.0

Phase 1C.2 addresses the [Phase 1C.1 audit](pilot-benchmark-audit.md).
The snapshot retains all 50 query IDs and the 30 development and 20 held-out
assignments. A retained ID identifies the revised question within this dataset
version. Results from earlier wording should use the earlier dataset version.
The snapshot has 11 API usage items and 5 multi-document items because fp029
was relabeled. All other category counts are unchanged.

| Query | Correction |
| --- | --- |
| fp001 | Made the example URL explicit and cited the definition and worked path example. |
| fp002 | Raised Request Body from 0 to 1 for partial support on how path parameters are extracted. |
| fp003 | Added the line that explicitly says the path parameter is an integer. |
| fp005 | Added the error response and the explanation of why the input fails parsing. |
| fp010 | Cited the missing-field diagnostic along with the required-parameter declaration. |
| fp011 | Added the handler parameter declaration to the evidence for Pydantic request bodies. |
| fp012 | Included the recommendation against GET bodies and its documented limitations. |
| fp013 | Cited the parameter declaration section to make the context explicit. |
| fp014 | Included the visible JSON example and the explanation of optional fields. |
| fp015 | Raised Handling Errors from 0 to 3 because it independently shows an invalid JSON body diagnostic. |
| fp018 | Included the mismatched return-type example that explains when to use the decorator parameter. |
| fp019 | Made the input and output model scenario explicit in the question and cited the explanation of filtering. |
| fp024 | Included the documented dependency call and assignment to the handler parameter. |
| fp025 | Added the interactive-docs context and retained separate evidence from both pages. |
| fp026 | Raised Path Parameters from 0 to 3 because it also identifies OpenAPI as the schema standard. |
| fp028 | Included the root URL and the complete visible JSON example. |
| fp029 | Relabeled as API usage. Path Parameters now has grade 3 and the required span. First Steps has grade 1 for the corroborating docs URL. |
| fp030 | Specified a single browser origin and asked for a concrete middleware class and argument. |
| fp034 | Added the inheritance relationship to the evidence for registering the Starlette exception handler. |
| fp035 | Specified a policy-violation close on a WebSocket connection. |
| fp036 | Replaced the response-model priority question with an explicit-defaults question to remove its overlap with the development split. |
| fp038 | Replaced the schema synthesis question with Boolean query conversion and direct return annotation. Each part has separate required evidence. |
| fp039 | Replaced the decorator-versus-function-parameter comparison with structured errors and omission of untouched defaults on success. |
| fp043 | Replaced the path/query binding question with enum reuse. Query Parameters confirms reuse and Path Parameters supplies the definition. |
| fp046 | Added the runtime filtering rule to the evidence for the unchanged schema. |
| fp047 | Specified what the helper should raise, and cited the shared dependency and immediate request termination behavior. |

### Re-audit

The flagged cross-split overlaps were addressed by replacing fp036, fp038,
fp039, and fp043. In particular, the original fp039 recombined the development
questions about request-body declarations and response-model placement.
Its replacement asks about structured errors and omitted defaults.
The development and test sets still share source pages and framework
terminology. Independent reviewers should check for semantic overlap that
the topic-group constraints do not capture.

The five remaining multi-document questions each ask for two facts that are
documented on different pages. The revised enum question needs the query
page to confirm reuse and the path page to explain the definition.
Alternative relevance grades are separate from required evidence. The
eight missing-evidence answers remain scoped to the frozen corpus.

The split-specific worksheets record the revised excerpts and grades.
Reviewers should adjudicate every annotation, verify whether one source
can answer a multi-document question, and check all seven grades for each
query. The current version remains provisional.
