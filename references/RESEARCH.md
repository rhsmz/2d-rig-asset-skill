# 先行調査と採用判断 / Research and decisions

調査日 2026-12-27。スターは依頼者提示値（独立した正確な同時点カウントではない）。公開README・ライセンス表示・一部の構成を確認した一次調査。各コミット日時・固定SHA、全ソースの精査、脆弱性・CI再実行、モデル重みとデータの完全なライセンス監査は未完了。どの外部コードも取得・実行・転用していない。機能・性能・時間・テスト数は上流の説明であり実測ではない。

| 候補（リンク） | 星（提示） | 機能・条件・確認範囲 | 判断 |
|---|---:|---|---|
| [See-through](https://github.com/shitagaki-lab/see-through) | 6451 | SIGGRAPH 2026、LayerDiff 3D + 深度推定、最大23層、PSD、8GB向け量子化案。コード Apache-2.0。重み・サンプル別確認。リグは対象外。 | 最優先の外部ローカル評価候補。MVPに同梱しない |
| [Spine runtimes](https://github.com/EsotericSoftware/spine-runtimes) | 5423 | 公式ランタイム、安定版とbeta、エディタとデータ版を合わせる。独自ライセンス、利用・配布条件あり。 | 仕様参照のみ、分離 |
| [LangCore](https://github.com/Misakago/langcore-live2d-studio) | 4115 | WebGL2/TS、生成パス、表情・物理、コードAGPL-3.0、素材は原則CC BY-NC-ND 4.0等。 | 方針の参考のみ、素材・コード不使用 |
| [ComfyUI-See-through](https://github.com/jtydhr88/ComfyUI-See-through) | 1015 | ComfyUIノード、PSD、wrapper MIT、内部See-through Apache-2.0。GPU・モデル依存。 | ローカルアダプタ候補、個別依存確認 |
| [spine-animation-ai](https://github.com/GenielabsOpenSource/spine-animation-ai) | 944 | リグ・モーション・Skillビルド、商用別ライセンス。 | 調査限定 |
| [Rigby2D](https://github.com/jaisurya-dev-art/rigby2d) | 753 | PSD AutoRig、メッシュ、IK、JSON/skel、JS/Rust等、MIT OR Apache-2.0。デモにCC BY-NC-SA 4.0素材。 | リグ独立工程候補、素材不使用 |
| [Anime2.5DRig](https://github.com/852wa/Anime2.5DRig) | 452 | ブラウザ内PSDリグ、髪物理、テストフォルダ、MIT。PSD素材は別確認。 | Live2D風プレビュー参考 |
| [spine2d-animation-mcp](https://github.com/ampersante/spine2d-animation-mcp) | 138 | PSD→Spine 4.2 JSON/atlas、Python、テスト、MIT。 | 連携候補、実際の公式 import 未検証 |
| [Rev2D](https://github.com/RevStudio/Rev2D) | 67 | TSヘッドレスレンダリング、CLI/MCP、測定・回帰テスト、MIT。初期版のため形式変更リスク。 | 独立プレビュー設計参考、後段評価 |
| [SAM2](https://github.com/facebookresearch/sam2) | 20432 | 画像・動画マスク、Apache-2.0、補助コードBSD-3-Clause、PyTorch/GPU系。遮蔽補完ではない。 | マスク作成候補 |
| [Qwen-Image](https://github.com/QwenLM/Qwen-Image) / [Layered](https://github.com/QwenLM/Qwen-Image-Layered) | 8564（前者） | Apache-2.0、後者RGBA分解、1.5の研究告知2026-10-21、diffusers系。骨に必要な意味分割は別検査。 | 補完/分割候補、実VRAM未検証 |
| [burn-inspector](https://github.com/yzrkbys/burn-inspector) | 150 | MIT（依頼者提示）、Electron/WebGPU/CPU、RGBレベル、色差平滑化、局所保護、比較・再検査。圧縮ノイズの証明ではない。 | 独自CPU検査設計参考、コード不使用 |
| [img2spine](https://github.com/swqsldz/img2spine) | 6 | 公開ページあり。実装・ライセンス詳細未確認。 | 保留 |
| [OCS](https://github.com/sleeeppy/OCS) | 5 | 一枚絵→Spine skeletonを掲げる。実装・ライセンス未精査。 | 保留 |
| [spine_anim_mcp](https://github.com/K-ulucay/spine_anim_mcp) | 5 | PSD→4.2、IK足固定を掲げる。実装・ライセンス未精査。 | 保留 |
| [character-spine-layering](https://github.com/guiguiyan930-source/character-spine-layering) | 4 | 動作から骨・スロット・分割を設計、関節補完を掲げる。効果・ライセンス未確認。 | 動作先行設計の調査参考 |
| [awesome-gpt-6.3-astra](https://github.com/flowith-ai/awesome-gpt-6.3-astra) | 1069 | 制作例の索引。個別レシピ再現・利用許諾未確認。 | 索引限定、実績保証に用いない |

[LangCore Skill](https://github.com/Misakago/langcore-live2d-studio/blob/main/.agents/skills/nb3-live2d-studio/SKILL.md) の複数パスと不足パーツの再処理という一般的な設計方針を参考にし、独立した手順を作成。コード・プロンプト・素材の複製なし。[Agent Skills仕様](https://github.com/agentskills/agentskills/blob/main/docs/specification.mdx) を参考にYAML frontmatterを付与。[Spine PSDガイド](https://ja.esotericsoftware.com/spine-import-psd)、[Live2D PSD作成注意](https://docs.live2d.com/cubism-editor-manual/precautions-for-psd-data/)、[PSD import](https://docs.live2d.com/cubism-editor-manual/psd-import/) は後段の参照。互換性実測なし。

## 工程・選定基準
1. MVP: CPUで入出力、ハッシュ、非破壊、合成、差分、親子回転、局所補完、ノイズ仮検出を独自実装し基礎テスト。Pythonは画像処理ライブラリの利用容易性と移植性で選択。
2. モデル評価: 固定コミットと重みのSHA/ライセンス/依存SBOMを確認、コード静的監査、ネットワーク隔離したローカル環境で実行。See-throughとComfyUIを優先、SAM2マスク・Qwen Layeredを別評価。高解像度セル画と低解像度ドット絵を分け、合成誤差、推定領域、隠れ形状、VRAM、処理時間、手直し量を測定。サンプル自体の権利を確認。
3. 連携: 中立 manifest を固定した後、PSD writer/reader のラウンドトリップと公式エディタ import、Spine版別JSON、Cubismパラメータを別モジュールで検証。ランタイムを配布しない。
4. ノイズ: 実ノイズ・意図的模様を含む権利確認済みデータで偽陽性/偽陰性を測定、フリンジ・色ムラ・ブロック補正を独立実装。保護マスクと候補レビュー必須。
5. リリース: Windows/macOS/Linux CI、セキュリティとライセンスレビュー、依存固定/ハッシュ、サンプル権利確認、利用者の公開承認。MVPには公開可能な構成を採用するが公開可否は別判断。
