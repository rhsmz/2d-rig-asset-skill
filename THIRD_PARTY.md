# Third-party licenses / 第三者ライセンス

No upstream code, artwork, prompt files, model weights, SDK or runtimes are bundled. References only: see `references/RESEARCH.md` for URLs and licensing observations. No upstream license is relicensed here. AGPL code is not noncommercial by definition, but was not adopted to avoid combining differing obligations. Noncommercial assets and code are excluded. Spine terms are separate; no official compatibility claim.

Direct dependencies installed separately:
- Pillow 12.3.0 (tested), MIT-CMU / HPND family: https://github.com/python-pillow/Pillow/blob/main/LICENSE
- NumPy 2.3.5 (tested), BSD-3-Clause with bundled components under additional terms: https://github.com/numpy/numpy/blob/main/LICENSE.txt ; https://github.com/numpy/numpy/blob/main/doc/source/license.rst
- Python interpreter: PSF and bundled components https://docs.python.org/3/license.html

Only source-level dependency terms reviewed; platform-specific wheels may include additional libraries and notices. No binary distribution, no fully audited dependency SBOM or vulnerability scan in MVP. Review the exact wheel contents and notices before redistributing. Versions below reproduce this environment, not a claim of latest/security status. No dependency code copied into this repository.

Sample robot and synthetic fixtures are independently generated geometric artwork in this delivery, no third-party sources. Proposed MIT terms apply to them too, subject to the user's approval of release and rights. No private game asset included.

## Optional local adapters (v0.2.1-dev)

- OpenCV source Apache-2.0; Python packaging MIT; wheel contents have additional notices (https://github.com/opencv/opencv-python). Tested cv2 4.13.0, distribution 4.13.0.92. Do not install multiple cv2 distributions in the same environment.
- SAM-2 package declares Apache-2.0 (https://github.com/facebookresearch/sam2/blob/main/setup.py); verify exact code revision, checkpoint terms, Torch and transitive packages before use. No bundled weights and no tested real model environment.
- ComfyUI server GPL-3.0 (https://github.com/Comfy-Org/ComfyUI/blob/master/LICENSE); this project uses independent HTTP client code, no server code bundled. Review selected custom nodes and weights separately. See-through dedicated integration not verified.

## Optional PSD adapter
- psd-tools: MIT per upstream repository (https://github.com/psd-tools/psd-tools); API reference https://psd-tools.readthedocs.io/en/stable/usage/layers.html . Verify the installed release and dependencies. Not installed or run in this test environment; no code or PSD assets copied.
- See-through PSD output is referenced from https://github.com/shitagaki-lab/see-through . Imported PNG layers require explicit alignment and provenance. No upstream model or workflow included.
