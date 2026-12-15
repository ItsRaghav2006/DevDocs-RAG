# Application gallery

Genuine headless Microsoft Edge captures, generated from the release React app
against an isolated loopback API. Desktop captures are 1440×900; the mobile Lab
capture is 390×800. No production KB, private document or personal path is shown.
PNG files are lossless originals, approximately 30–80 KiB each; no image synthesis
or simulated screenshot generation was used.

| Screen | Data and verification boundary |
| --- | --- |
| [Dashboard](05-dashboard.png) | Actual isolated KB inventory and capabilities |
| [Knowledge Bases](02-knowledge-bases.png) | Actual isolated KB creation and selection |
| [Source snapshots](02-source-snapshots.png) | Real snapshot registration and changed-edition metadata |
| [Documents](07-documents-provenance.png) | Real isolated intact-upload fixture and hash-checked snapshot migration; this fixture does not run embeddings |
| [Search diagnostics](03-search-diagnostics-fixture.png) | Real UI; controlled vector/hybrid diagnostic response. Version-scoped BM25 was separately exercised against the real API |
| [Verified Chat and citations](06-verified-chat-fixture.png) | Controlled model/verification/correction response and offline report import, not live inference |
| [Version comparison](09-version-comparison-fixture.png) | Real editions and UI selection; controlled answer response |
| [Evaluation Lab](01-evaluation-lab.png) | Actual saved aggregates and the warning when historical cohorts differ |
| [Settings](04-settings.png) | Effective API URL, actual API config/capabilities and browser defaults |
| [Mobile Lab](08-evaluation-lab-mobile.png) | Same saved reports at 390×800; horizontal overflow checked |

## Core workspace

![Dashboard](05-dashboard.png)
![Knowledge Bases](02-knowledge-bases.png)
![Documents and provenance](07-documents-provenance.png)
![Search with controlled diagnostic response](03-search-diagnostics-fixture.png)

## Evidence and research

![Controlled verified answer UI](06-verified-chat-fixture.png)
![Source snapshots](02-source-snapshots.png)
![Controlled version comparison answer UI](09-version-comparison-fixture.png)
![Actual saved experiment report](01-evaluation-lab.png)
![Settings](04-settings.png)

## Reproduction

See [frontend browser tests](../../ui/README.md#browser-regressions). Set
`DEVDOCS_SCREENSHOTS` to a fresh ignored directory to capture again. The Lab test
uses a temporary KB root and port 18008, never production data. Read the fixture
labels before using screenshots in a demonstration. A separate real Ollama smoke
test is recorded in the [release audit](../phase10-release-audit.md).
