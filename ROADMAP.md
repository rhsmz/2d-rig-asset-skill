# Roadmap / 開発ロードマップ

| Gate | Status | Exit criteria |
|---|---|---|
| 1 Research | Initial | Complete pinned commit dates, static source/security review, licenses for code/weights/assets before integrating any candidate. |
| 2 Split | MVP | Existing layer/mask ingestion tested; offline repair file exchange implemented; implement actual local See-through/ComfyUI adapters and semantic part inventory; compare SAM2 and Qwen Layered. |
| 3 Completion | MVP limited | Explicit mask flat-color extension and generated-layer ingest tested; offline candidate visible-pixel preservation tested; validate actual inpainting, overlap across pose extrema, repair only failed parts. |
| 4 Export | MVP | PNG and JSON tested; add PSD reading/writing with verified round-trip; schema validation and profile support. |
| 5 QA | MVP | Synthetic exact reconstruction and rigid pose output tested; contour/fringe/joint metrics and real-data human scoring needed. |
| 6 Rig | Neutral only | Implement isolated Spine version-specific output and Live2D PSD prep; official editor/license/runtime verification required. |
| 7 Noise | Experimental | Synthetic stripe and periodic blocks, clean/dark, alpha/protection tests; real JPEG and real burn datasets, mottle/fringe detector, calibrated thresholds, correction review and post-pose regression required. |
| 8 Release | Development source published | OS matrix, dependency hashes/SBOM, security review, actual client skill loading, real-art fixtures with permission, release approval. |

No time or automation guarantees. Prioritize working local adapter over cloud invocation; no paid or remote actions without explicit approval. Release only after review.

## v0.2.0-dev checkpoint
- Model-neutral file exchange, explicit fill mask, source/job integrity, candidate-only QA, hash-bound adoption and accepted-part lock tested with synthetic data.
- Actual local inference, segmentation, GPU benchmarks, cross-platform and official editor tests remain pending. Do not treat file exchange as model integration or a production release.

## v0.2.1-dev checkpoint

- CPU GrabCut with box/point prompts implemented and executed; preserves selected source RGBA.
- Optional SAM2 image predictor adapter implemented, mocked at the adapter boundary only; real checkpoint/GPU inference pending.
- Local ComfyUI API runner implemented with loopback-only requests, no redirects/proxy, explicit reviewed-workflow hash and user-attested isolation. Mock server verified; actual ComfyUI/See-through workflow and model tests pending.
- Next: validate trusted local model on real artwork, multi-part prompt plans, alpha matting and See-through layer/PSD import. No production-quality segmentation claim.

## v0.2.2-dev checkpoint

- Multi-part prompt processing, selected retries, optional reference IoU/difference counts and overlap map.
- Narrow-band solid-background alpha candidate; CPU tested, not general-purpose matting.
- Aligned PNG layer intake with conservative inferred coverage and reconstruction QA.
- Optional restricted PSD export adapter added but actual PSD parsing untested (psd-tools unavailable).
- Next: real See-through/SAM2 integration and validation, transparent boundary benchmark, robust PSD import, occlusion-aware joints and mesh preparation. No production quality or native editor compatibility claim.

## v0.3.0-dev checkpoint

- Independent parent-child overlap QA across rest and configured poses, local diagnostic maps and transparent-only rest fill-mask proposals for unlocked parts.
- Existing repair pipeline can consume reviewed masks and re-evaluate a candidate; no auto-adoption.
- Axis-aligned strip mesh vertices/UV/triangles and isolated shear preview; not full skinning.
- Existing 24 regression tests plus four new rig tests run successfully locally (Python 3.13.5). Real AI generation, full anatomy/occlusion checking, multi-view reference indexing, weighted mesh rendering and GitHub Actions remain future work.

## v0.3.1-dev checkpoint
- Source-hash-linked multi-view crop index and manually supplied visibility/landmarks; no automatic multi-view registration or generation.
- Single-part virtual bone chains, normalized adjacent-bone weights, CPU triangle rasterization and neutral mesh output; no full-character integration, IK or native editor verification.
- Four new tests and 17 earlier tests executed in the available v0.2.0-dev local work copy with new advanced module; not a complete v0.3.1-dev repository test. Full regression/CLI integration still needs verification against the current GitHub tree.
- Next: whole-character weighted pose integration, Spine version-specific handoff and Live2D PSD preparation; real inference, PSD round-trip and native editor verification remain open.
