# IntelliScan web app progress

Reviewed **16 December 2026**. This checklist covers the IntelliScan Flask app and the available submission material.

The brief permits Python, OpenCV, NumPy, scikit-image, disclosed pretrained models and other relevant libraries. It requires the team to design and justify its own DIP pipeline, compare it to a baseline, analyse failures, and disclose third-party code and AI assistance. It prohibits integrating a complete scanner or delegating the core pipeline to a commercial API. The web app uses classical OpenCV and NumPy for boundary detection and scan processing.

## Mandatory software requirements

| Requirement | Status | Web app progress |
| --- | --- | --- |
| Input and automatic page detection | **Implemented** | Upload a JPEG, PNG, BMP, TIFF or WebP photo, or import a folder. The app attempts automatic detection on each image and reports unreadable files or pages needing corner review independently. |
| Geometric correction | **Implemented** | Automatic perspective crop, manual corner confirmation, 90° rotation controls, and residual deskew. The corrected preview shows whether the post-rotation residual meets the ±0.5° tolerance. Pages with weak or conflicting line evidence retain the perspective-corrected crop. |
| Image enhancement | **Implemented** | After every current page is confirmed, **Enhance Documents** normalizes illumination, reduces noise, and improves contrast and sharpness. An ordered gallery lets users compare each result with its corrected crop and re-enhance selected scans. The supplied-folder workflow passed on all 56 images. |
| Scanning modes | **Implemented** | Colour, grayscale, high-contrast black-and-white and Black Ink are available for automatic and manual scans. |
| Export and batch processing | **Implemented** | The app scans folders and saves each page's chosen scan mode in the current tab. The interface saves individual scans, numbered full-resolution PNGs for a batch, and ordered multipage PDFs with mixed modes. |
| Reliability and usability | **Implemented** | The app preserves input images, reports invalid files without interrupting a folder scan, and provides manual corner adjustment. |

**Software count:** 6 implemented across the 6 mandatory areas. Batch validation passed. Team provenance and the live assessment need confirmation. [Web app](app.py) · [Image processing](core/preprocessing.py) · [Web interface](templates/index.html)

## Evaluation and submission

| Deliverable | Current status |
| --- | --- |
| Functioning software, README and sample input/output | Source and instructions are included. The app generated a [sample colour scan](report/samples/corrected-colour.png), [Black Ink scan](report/samples/enhanced-black-ink.png), and [PDF](report/samples/black-ink.pdf) from a [synthetic input](report/samples/input.png). |
| Baseline comparison and failure analysis | The current detector produced 32 usable crops and fixed-threshold Canny produced 3 on the same 51 annotated targets. The [per-image results](report/dataset_review.csv) include the annotations, scores, and review flags. |
| At least 50 team-collected images | **Provenance to confirm.** The supplied folder contains 56 decodable images, with 51 scored for geometry. File names and image contents alone do not establish which photographs the team collected. |
| Final report | [Draft report](report/final_report.md) covers methods, results, limitations, the demo, and disclosure. Add team names, roll numbers, individual contributions, and verified dataset provenance. |
| Live demo and viva | Use the [demo sequence](report/final_report.md#9-how-to-run-and-demonstrate). The live assessment remains for the team. |

Curved-page dewarping, glare removal, two-page separation, blur detection and duplicate or blank-page removal are optional extensions in the brief.

## Boundary check on the 56-image dataset

The current review marked approximate visible-page corners on 51 images. Five images had no single defensible rectangle, such as a collage or a textured close-up. The scanner ran on all 56. The polygon comparison used intersection over union (IoU) to penalize extra background, and reference-area retention to measure how much of the visible page survived. A usable crop required IoU of at least 0.85 and retention of at least 0.93.

On the 51 scored images, the previous version produced 23 usable crops, 19 proposals requiring review, and 9 with no proposal. After tuning, the counts were 29 usable, 13 requiring review, and 9 with no proposal. The foreground recovery pass reached 31 usable crops, 11 requiring review, and 9 with no proposal. The final outer-surface pass reached 32 usable crops, 10 requiring review, and 9 with no proposal. These are measurements on the tuning dataset. The normalized reference corners and scores are in [the per-image review](report/dataset_review.csv).

The final batch confirmed colour, grayscale, black-and-white and Black Ink output, a 56-page PDF and a ZIP of 56 PNGs. The seven Python regression tests passed. A JavaScript check verified that batch confirmation skips flagged, edited and legacy pages. Browser click-through remains unverified in this environment.
