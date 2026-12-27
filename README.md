# 2D Rig Asset Skill (v0.2.0-dev)

Spineを主対象にしたローカルの素材準備・検査用 Agent Skill。Live2Dへは中立的なPNGと位置情報を受け渡す。**完全自動のAI素材分割ツールではない**。既存レイヤーまたは利用者/ローカルツールによるマスクが必要。外部サービスを呼び出すコードは含まない。

## 日本語

### 導入と実行
Python 3.11–3.13を対象とする設計。Linux / Python 3.13.5 / Pillow 12.3.0 / NumPy 2.3.5で確認済み。Windows/macOSおよび他Python版は未確認。CPUのみ、GPU不要。画像は8-bit RGBA、最大32 MP（メモリ負荷・高解像度の性能未計測）。依存を事前に監査した上で、ローカルwheelを使うなら `pip install --no-index --find-links WHEEL_DIR -r requirements.txt`。通常のオンラインpipは依存取得の通信が発生する。素材は送信しない。パッケージやモデルを勝手に取得しないこと。

```sh
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python samples/make_sample.py
python -m unittest discover -s tests -v
python scripts/cli.py build samples/robot/plan.json work/bundle
python scripts/cli.py inspect work/bundle work/qa --pose-path samples/robot/poses.json
python scripts/cli.py noise-detect work/bundle/parts/torso.png work/noise-torso
python scripts/cli.py handoff work/bundle spine work/spine
```

すべての出力先は新規ディレクトリ。再実行時は別名を使う。サンプルは自作幾何図形、画像生成AIや第三者画像なし。Agent Skills対応クライアントにディレクトリを読み込ませる（クライアント固有配置はその公式手順に従う）。`SKILL.md`の自律実行手順を利用。Codex/Claude実クライアント読み込み試験は未実施。

### 工程・制約
| 工程 | 実装状態 |
|---|---|
| 立ち絵、透過PNG、既存PNGレイヤー | RGBA正規化済み、ユーザー指定マスク/レイヤーの取り込み |
| 三面図・PSD | ビュー別の手動計画可。自動照合、PSD読書き未実装 |
| 遮蔽・関節補完 | 指定透明マスク内の近傍色伝播のみ。複雑な髪・顔・装甲は未対応 |
| 生成AI | 要求JSONとローカルファイル交換を実装。Nano Banana / See-through / ComfyUI / SAM2 / Qwen の推論アダプタ未実装 |
| PNG/manifest | クロップ、位置、順序、ピボット、親候補、左右、ハッシュ、推定マスク |
| 検査 | 再構成・差分・孤立パーツ・剛体キーポーズ。意味的な輪郭・関節破綻の自動判定は未実装 |
| リグ連携 | 中立ハンドオフのみ。PSD/Spineネイティブ/Cubism出力・公式検証未実装 |
| ノイズ | 横縞・8pxブロック候補の実験的検出。横縞のみ局所候補補正、承認SHAで派生。色ムラ、独立した生成焼け原因判定、フリンジ、ブロック修正は未対応 |

#### 反復・補完と最終検査
`python scripts/cli.py --help` と各サブコマンドの `--help` を参照。`complete` は手動指定した透明領域に不透明な隣接色を伝播し、未充填マップも出力。形状・線・陰影の再現は保証しない。`generation-request` はローカル優先の外部制作要求をJSON化するだけでネットワーク・課金をしない。選択可能な provider/model/version は単なる記録値。クラウド型Nano Bananaはサービスの利用条件・素材送信・費用を確認して明示承認後に別実装で利用する。ローカルモデルも重量・GPU・ライセンス確認が必要（参考比較を参照）。

`review` と `replace` は新規bundleを作る。承認済みパーツはロック、明示的にpendingへ戻すまで差し替え不可。`noise-propose` は保護Lマスクが必須（パーツPNGと同寸、白が保護）。候補に対する明示承認を得た場合だけ以下を実行し、再構成・キーポーズとノイズの再検査を行う。CLIのadopt自体は再検査を自動実行しない。

```sh
python scripts/cli.py noise-propose work/bundle/parts/torso.png protect.png work/candidate
# report.json の候補SHAと before/after、差分を確認し、利用者の承認後にのみ実行
python scripts/cli.py noise-adopt work/bundle torso work/candidate APPROVED_SHA work/revised
python scripts/cli.py inspect work/revised work/qa-revised --pose-path samples/robot/poses.json
python scripts/cli.py noise-detect work/revised/parts/torso.png work/noise-revised
```

クリーンな素材に補正は不要。小パーツ・透明域は評価不能になり得る。検出値は品質保証ではなく、意図的な模様でも誤検出し得る。原画・候補・採用済みの過去版を保持。作業ディレクトリは公開対象外にする。

## English

Local, offline-first asset preparation and QA for 2D skeletal animation. Requires pre-existing layers or full-canvas masks; no semantic segmentation or AI inference is shipped. Python 3.11–3.13 target; verified only on Linux, Python 3.13.5, Pillow 12.3.0 and NumPy 2.3.5. CPU-only; Windows/macOS, GPU models and large-image performance are untested. Install the reviewed dependencies and run the commands above. Every output directory must be new. Source artwork is never overwritten. Use one transparent, untagged sRGB 8-bit RGBA master per view; maximum 32 MP.

Build ingests masks or existing/generated layers, records crop coordinates, drawing order, pivots, candidate hierarchy, source/model provenance and estimated masks. `complete` is a bounded, explicit-mask neighbor-color propagation candidate, not semantic inpainting. `generation-request` only writes a provider-neutral request, never invokes a model or sends data. Offline repair file exchange is available; model inference adapters and PSD I/O are future work. Keep approved assets locked; replace only failed parts via a new bundle.

`inspect` generates reconstruction, pixel difference, isolated layers and hierarchical rigid key-pose previews; no semantic defect detector, mesh rig, or verified official editor export. `handoff` provides neutral PNG/metadata for Spine or Live2D; official compatibility is unverified. `noise-detect` estimates chromatic row stripes and 8px block artifacts with independent heuristics; small or insufficiently opaque parts are not evaluable. Mottle, fringe, distinct burn attribution and block repair are unsupported. `noise-propose` creates a localized candidate only, requires a protection mask, preserves alpha and dimensions; `noise-adopt` requires exact user-approved SHA and creates a derived bundle. Re-run all QA after adoption. Detector thresholds are experimental; no real-world accuracy or production quality guarantee.

Never upload assets, invoke paid APIs, publish, or install/run unreviewed code without the relevant user approval. No credentials, third-party artwork, model weights or official runtimes included. See the skill and references for workflow, format, research and roadmap. The project is distributed under the MIT license; upstream models and tools retain their own terms.

- [Agent Skill](SKILL.md)
- [Format / 入出力](references/FORMAT.md)
- [Research / 先行調査](references/RESEARCH.md)
- [Roadmap](ROADMAP.md)
- [Third-party notices](THIRD_PARTY.md)

## Local repair exchange / ローカル補完連携 (v0.2.0-dev)

`repair-export` は未承認パーツの全キャンバスPNG、マスター、利用者指定の二値L補完マスク、ハッシュ付き作業票を出力する。監査・承認済みのローカルツールで結果を作成し、同寸RGBA PNGを返す。自動モデル実行・通信・課金は行わない。元の可視画素（半透明も含む）と許可範囲外は変更しない。生成結果から補完領域のみを合成し、差分領域、未充填領域、再構成・ポーズQAを出力する。候補は未採用。モデル情報は要求時の申告値であり、実際のモデル実行を証明しない。

```sh
python scripts/cli.py repair-export work/bundle head fill-mask.png local user-model pinned-version work/job
# 別途承認済みのローカルツールから result.png を得る（自動実行なし）
python scripts/cli.py repair-import work/bundle work/job result.png work/candidate --pose-path samples/robot/poses.json
# report.json と QA を目視確認し、利用者が candidate_manifest_sha256 を承認した場合のみ実行
python scripts/cli.py repair-adopt work/bundle work/candidate APPROVED_MANIFEST_SHA work/repaired
python scripts/cli.py inspect work/repaired work/qa-repaired --pose-path samples/robot/poses.json
```

English: export an explicit binary full-canvas fill mask over transparent pixels only. Run a separately reviewed local model yourself. Import a same-size RGBA PNG, preserving all original visible pixels, including partial alpha, and rejecting additions outside the fill region. Inspect the candidate and its QA. Adoption requires the exact approved candidate manifest SHA and preserves every other part. Re-run pose and noise QA after adoption. This is a model-neutral filesystem bridge, not verified ComfyUI, See-through or Nano Banana inference. The public sample images are generated on demand; do not commit private workspaces.

## v0.2.1-dev — Local inference adapters / ローカル推論接続

GrabCut (CPU) is tested; SAM2 is an optional inference adapter, not a verified model run. Install separately after reviewing dependencies. To run all tests install the optional CPU requirements:
```bash
python -m pip install -r requirements-local.txt
python -m unittest discover -s tests -v
```
Create a full-image-coordinate prompt JSON, with an exclusive right/bottom box and positive (1) / negative (0) points:
```json
{"box":[10,10,200,300],"points":[[80,80,1],[5,5,0]]}
```
```bash
python scripts/cli.py segment input.png prompt.json work/foreground
python scripts/cli.py segment input.png prompt.json work/sam --backend sam2 --checkpoint /local/trusted.pt --config configs/sam2.1/sam2.1_hiera_t.yaml --device cuda
```
SAM2 requires separately installed, reviewed SAM-2 and compatible Torch, local trusted checkpoints/config, no automatic downloads. Use a network-isolated environment; do not load arbitrary checkpoints/configs. CPU compatibility for SAM2 remains unverified. The output mask is full canvas L, foreground RGBA preserves selected pixels including alpha; opaque background inputs get a binary boundary, not alpha matting. Normalize ICC/orientation to untagged sRGB before running. Reuse mask.png in a build plan (or foreground.png as a new master after review). Scores are not calibrated quality guarantees. No automatic semantic labeling or hidden-pixel reconstruction.

ComfyUI: prepare a reviewed API-format JSON graph locally (not editor-format), with pre-staged local inputs, reviewed model/custom nodes and a saved output node producing exactly one untagged RGBA PNG. Use a network-isolated server on 127.0.0.1, disable paid/API nodes (e.g. --offline on versions supporting it), and review the exact workflow SHA-256. The CLI cannot enforce server isolation or verify custom-node/model provenance. No cloud API or upload endpoint is used.
```bash
python scripts/cli.py comfy-run workflow-api.json 9 APPROVED_WORKFLOW_SHA256 work/comfy --isolated
```
The returned result.png is only a candidate; for repairs pass it to repair-import with the corresponding existing job and check QA before adoption. Timeout does not cancel the server queue. ComfyUI transport was tested against a local mock server; actual See-through custom nodes, workflow compatibility and real inference are not yet tested. No preset workflow or weights bundled.

日本語：GrabCutで矩形・点指定の分割をCPU実行できます。SAM2は任意のローカル重みを使用する接続実装で、実推論未検証です。ComfyUIは隔離済みローカルサーバーと承認済みワークフローのみを対象にし、結果を自動採用しません。See-through専用ワークフロー、透過マッティング、意味的な自動分割・遮蔽補完は未完了です。

## v0.2.2-dev — Batch segmentation / 透過境界・レイヤー取り込み

Batch candidates are independent of existing bundles. A failed part is recorded without replacing any accepted part. A reference mask is optional and is not ground truth. SAM2 is loaded for each part; real inference and efficient predictor reuse are pending.
```json
{"parts":[{"id":"head","prompt":"head.json","reference_mask":"previous-head.png"},{"id":"tail","prompt":"tail.json"}]}
```
```bash
python scripts/cli.py batch-segment input.png batch.json work/batch
python scripts/cli.py batch-segment input.png batch.json work/retry --part tail
python scripts/cli.py matte-candidate opaque.png mask.png 246,248,254 work/matte --radius 3
```
Matte candidate: requires opaque source, binary mask and known uniform RGB background; approximate narrow-band alpha and RGB estimation, max 8MP. Existing alpha is rejected rather than overwritten. Examine before/candidate/estimated mask/alpha difference, ambiguity count and visual comparison on multiple backgrounds. Lower recomposition error on the assumed background does not prove correct boundaries. Do not auto-adopt.

Layer intake: prepare a transparent RGBA master and full-canvas RGBA PNG layers, already aligned (no resizing). For See-through output, supply actual provider/model/version and method other than existing-layer. The entire generated visible area is marked inferred. No model execution is asserted.
```json
{"master_sha256":"MASTER_SHA256","view":"front","parts":[{"id":"head","file":"layer_000.png","draw_order":0,"pivot":[100,80],"parent":null,"side":"center","provenance":{"provider":"see-through","model":"ACTUAL_MODEL","version":"ACTUAL_VERSION","method":"generated"}}]}
```
```bash
python scripts/cli.py import-layers master.png mapping.json work/imported
```
The importer writes a new pending bundle and QA. Review and use replace for individual unaccepted parts of a matching existing master. Never replace an accepted part.

Optional PSD extraction (experimental, real PSD execution not verified in this environment): install a reviewed psd-tools release separately (API reference 1.29.0). Use only trusted local files.
```bash
python scripts/cli.py psd-export layers.psd work/psd
```
Flat 8-bit RGB, untagged sRGB, normal pixel layers only; groups, masks, clipping, effects, partial opacity, out-of-canvas layers and ICC profiles are rejected. Index records layer order, bounds, visibility and SHA. Manually map exported PNGs to semantic IDs and the original master. See-through may resize/pad its source; explicitly align externally before intake. Native PSD writing, actual See-through inference and Photoshop/editor compatibility are unverified.

日本語：一括処理・指定パーツ再処理、参照マスク比較、単色背景に限定した境界アルファ推定、生成済みPNGレイヤーの取り込みを追加。PSDは限定的な読み出し実装のみで未検証です。候補は自動採用せず、元素材は変更しません。

## v0.3.0-dev — Joint QA and strip-mesh preview / 関節検査と帯状メッシュ

A joint plan explicitly lists child part IDs, disk radii in master pixels (2..128) and overlap thresholds in (0,1]. Parent and pivot are taken from the validated manifest. The threshold is an experiment, not a universal quality standard.
```json
{"joints":[{"child":"arm_l","radius":12,"min_overlap_ratio":0.08}]}
```
```bash
python scripts/cli.py joint-check work/bundle joints.json work/joints --pose-path samples/robot/poses.json
```
Rest is always included; additional poses use the existing angles/hidden/show schema (rest is reserved). Green shows alpha >=128 in both parts, red shows neither reaches that threshold, gray shows the remainder. Maps are ROI-sized; report records origin and overlap ratio (intersection divided by the entire disk). Hidden or out-of-canvas joints are not_evaluable. Uncovered pixels may be intentional. No anatomical diagnosis, visible-occlusion test or product-runtime compatibility claim.

For suspect rest joints, an unlocked child may receive a full-canvas binary fill-mask proposal limited to fully opaque parent pixels and fully transparent child pixels. Review its placement and drawing order before running repair-export, complete or a reviewed local model, repair-import and joint-check again on the candidate revision. A better overlap score alone is not approval; inspect rest reconstruction, isolated parts and poses. No source modification or automatic adoption.

Strip mesh preview:
```json
{"axis":"y","offsets":[0,6,12,4]}
```
```bash
python scripts/cli.py mesh-preview work/bundle arm_l mesh-spec.json work/mesh
```
Axis y shifts each horizontal strip edge along x; axis x shifts vertical strip edges along y. Supply 2..17 offsets in pixels, starting at zero; deformation that exceeds the canvas or has too many strips for the part is rejected. Output is isolated before/candidate RGBA and mesh.json with vertices, deformed vertices, UVs, triangles and hashes. This is a restricted shear preview anchored at the first bbox edge, not skeletal skinning, pivot anchoring or a native mesh format. No modification of the bundle.

日本語：関節周囲の親子アルファ重なりを静止・指定ポーズで検査し、未承認の子パーツにのみ補完マスク候補を出力します。閾値は個別に指定し、合格判定を実用品質の保証にしないでください。帯状メッシュは独立プレビューのみ。実モデル推論、三面図形状照合、スキニング、公式エディタ連携、CIは未検証または未実装です。

## v0.3.1-dev — Multi-view references and weighted mesh / 三面図・ウェイト付きメッシュ

Register manually annotated reference crops linked to an existing bundle. The source sheet must already be normalized to untagged sRGB; record the normalized sheet's SHA-256 and keep the original separately. No scaling/mirroring or automatic registration is performed. Coordinates are source-sheet pixels with exclusive right/bottom crop bounds. Missing annotations are not evidence of absence.
```json
{"master_sha256":"MASTER_SHA256","views":[{"view":"front","image":"sheet.png","sha256":"SHEET_SHA256","crop":[0,0,300,900],"facing":"front","parts":{"head":{"visibility":"visible","point":[150,80]}}}]}
```
```bash
python scripts/cli.py reference-index work/bundle views.json work/references
```
Use view names front, side, back, three_quarter; specify visibility visible, partial, occluded or unknown. The output indexes crop-relative and normalized landmarks, coverage, missing views and source hashes. It is a reference aid, not 3D reconstruction or cross-view alignment.

Weighted mesh preview: define 2–8 virtual bones with strictly increasing pivots along x or y, all inside the chosen part bbox, using master coordinates. Each angle is a local clockwise rotation in degrees (-90..90). Each vertex receives at most two adjacent bone weights summing to 1. OpenCV is required for nonzero-angle rendering (install the existing optional local requirements). Example values must be adapted to the part bbox:
```json
{"axis":"y","bones":[{"id":"base","pivot":[100,100]},{"id":"mid","pivot":[110,160],"angle":5},{"id":"tip","pivot":[120,220],"angle":4}]}
```
```bash
python scripts/cli.py skin-preview work/bundle tail skin.json work/skin
```
Produces before.png, candidate.png and mesh.json (rest/deformed vertices, UV, triangles, weights, chain, hashes). Out-of-canvas deformation, folded/compressed triangles and overlapping triangle interiors sampled at pixel centers are rejected. Limit 8MP; rectangular strip topology, not silhouette triangulation, no IK or full-character skinning, no native editor compatibility. This isolated preview does not adopt or change any part.

日本語：三面図の切り出し・手動注釈・欠落ビュー管理を追加。仮想骨2〜8本の線形ブレンドスキニングをCPU実行し、頂点・UV・ウェイト・親子骨を中立JSONへ出力します。画像の自動位置合わせ、意味的な遮蔽補完、製品エディタでの動作は未確認です。
