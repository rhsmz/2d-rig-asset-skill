# Third-party licenses / 第三者ライセンス

No upstream code, artwork, prompt files, model weights, SDK or runtimes are bundled. References only: see `references/RESEARCH.md` for URLs and licensing observations. No upstream license is relicensed here. AGPL code is not noncommercial by definition, but was not adopted to avoid combining differing obligations. Noncommercial assets and code are excluded. Spine terms are separate; no official compatibility claim.

Direct dependencies installed separately:
- Pillow 12.3.0 (tested), MIT-CMU / HPND family: https://github.com/python-pillow/Pillow/blob/main/LICENSE
- NumPy 2.3.5 (tested), BSD-3-Clause with bundled components under additional terms: https://github.com/numpy/numpy/blob/main/LICENSE.txt ; https://github.com/numpy/numpy/blob/main/doc/source/license.rst
- Python interpreter: PSF and bundled components https://docs.python.org/3/license.html

Only source-level dependency terms reviewed; platform-specific wheels may include additional libraries and notices. No binary distribution, no fully audited dependency SBOM or vulnerability scan in MVP. Review the exact wheel contents and notices before redistributing. Versions below reproduce this environment, not a claim of latest/security status. No dependency code copied into this repository.

Sample robot and synthetic fixtures are independently generated geometric artwork in this delivery, no third-party sources. Proposed MIT terms apply to them too, subject to the user's approval of release and rights. No private game asset included.
