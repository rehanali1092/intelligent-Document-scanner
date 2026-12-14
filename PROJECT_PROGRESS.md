# IntelliScan web app progress

Reviewed 14 December 2026. The semester project is due **16 December 2026**. This checklist covers the Flask web app in `Intelligent Scanner`. [Project brief](../Project.pdf)

The brief permits Python, OpenCV, NumPy, scikit-image, disclosed pretrained models and other relevant libraries. It requires the team to design and justify its own DIP pipeline, compare it to a baseline, analyse failures, and disclose third-party code and AI assistance. It prohibits integrating a complete scanner or delegating the core pipeline to a commercial API. The web app uses classical OpenCV and NumPy for boundary detection and scan processing.

## Mandatory software requirements

| Requirement | Status | Web app progress |
| --- | --- | --- |
| Input and automatic page detection | **Implemented** | Upload a JPEG, PNG, BMP, TIFF or WebP photo, or import a folder. The app attempts automatic detection on each image and reports unreadable files or pages needing corner review independently. |
| Geometric correction | **Implemented** | Automatic perspective crop, manual corner confirmation, 90° rotation controls, and residual deskew. The corrected preview shows whether the post-rotation residual meets the ±0.5° tolerance. Pages with weak or conflicting line evidence retain the perspective-corrected crop. |
| Image enhancement | **Implemented** | After every current page is confirmed, **Enhance Documents** normalizes illumination, reduces noise, and improves contrast and sharpness. An ordered gallery lets users compare each result with its corrected crop and re-enhance selected scans. Team-photo validation is pending. |
| Scanning modes | **Implemented** | Colour, grayscale and high-contrast black-and-white are available for automatic and manual scans. |
| Export and batch processing | **Implemented** | The app scans folders and saves each page's chosen scan mode in the current tab. The interface saves individual scans, numbered full-resolution PNGs for a batch, and ordered multipage PDFs with mixed modes. |
| Reliability and usability | **Implemented** | The app preserves input images, reports invalid files without interrupting a folder scan, and provides manual corner adjustment. |

**Software count:** 6 implemented across the 6 mandatory areas. Team-photo validation and the final assessment remain pending. [Web app](app.py) · [Image processing](core/preprocessing.py) · [Web interface](templates/index.html)

## Evaluation and submission

| Deliverable | Current status |
| --- | --- |
| Functioning software, README and sample input/output | Source and run instructions are included. Add sample inputs and outputs from your own evaluation for submission. [README](README.md) |
| Baseline comparison and failure analysis | In the historical 40-image synthetic evaluation, the detector achieved polygon IoU ≥ 0.90 on 33 scenes, compared with 31 for the fixed-threshold baseline. It met that threshold on all 31 fully visible pages and 2 of 9 clipped pages. Team-photo geometry and readability still need validation. [Phase 2 report](report/phase2_report.md) |
| At least 50 team-collected images | **Pending.** Collect varied document photos and record automated output before manual corrections. Measure localisation and geometry, review readability, and record representative failures. |
| Approximately 10-page final report | **Pending.** Build on the phase reports and include the web workflow, comparisons, limitations, references, AI disclosure and individual contributions. [Phase 1 report](report/phase1_report.md) · [Phase 2 report](report/phase2_report.md) · [AI assistance](report/ai_assistance.md) |
| Live demo and viva | **Completion unverified.** Rehearse with unseen pages, a manual crop after failed detection, and the completed batch export workflow. |

Curved-page dewarping, glare removal, two-page separation, blur detection and duplicate or blank-page removal are optional extensions in the brief.
