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
