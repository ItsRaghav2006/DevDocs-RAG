# Third-party materials and publication scope

DevDocs-RAG currently has no project-wide license file. This development
branch publication does not assign a license to the project. Third-party
notices apply to their respective materials.

| Material | Scope and recorded terms |
| --- | --- |
| FastAPI documentation | The pilot review worksheets quote excerpts from FastAPI 0.128.0 at commit `8322a4445a3b25acd9b26b61192571b2d92f9bcd`. The upstream MIT notice is included [verbatim](../licenses/FastAPI-MIT.txt). See the [frozen corpus provenance](research-corpus.md). |
| Bundled Lab preview | Project-generated aggregates from two provisional FastAPI development runs, two external training-subset evaluations and one synthetic smoke. Includes controlled provenance identifiers. The preview omits questions, passages, code, individual scores, candidate IDs and raw traces. |
| SciFact | The [pinned dataset card](https://huggingface.co/datasets/BeIR/scifact/blob/b3b5335604bf5ee3c4447671af975ea25143d4f5/README.md) declares CC BY-SA 4.0. Retain dataset notices and attribution for separately acquired copies. |
| StackOverflowQA | The [CoIR paper](https://aclanthology.org/2025.acl-long.1072.pdf#page=9) declares CC BY-SA 3.0. The acquired cards lack a license field, and the converted rows lack original post URLs. Verify post-level attribution before redistributing records or excerpts. |
| Python and Node dependencies | Dependency declarations and lockfiles are included. Installed libraries retain their own license and notice files. The runtime includes MIT, BSD-family, Apache-2.0 and mixed PyTorch/NumPy notices. The npm lockfile also records MPL-2.0 and CC-BY-4.0 packages. Review notice and source obligations separately if distributing an image or frontend bundle. |

The source branch includes independently authored provisional annotations, AI-assisted
review records, selected documentation excerpts and aggregate research reports.
The tracked pilot test annotations are visible in this repository. They were held
out from the recorded development measurements but cannot serve as a private
test set after publication.

External corpus rows and qrels, original uploads, keys, model weights, generated
indexes, offline execution inputs and raw experiment reports stay local. Model
files obtained separately are governed by their model cards and upstream licenses.
See [external acquisition and attribution records](external-dataset-verification.md).
