# AI Assistance and Third-Party Usage

AI assistance was used to organize the Phase 1 implementation, propose modular interfaces, identify test cases, review failures, and help document algorithms. All generated code was inspected and executed locally.

Third-party libraries used by the implementation include:

- OpenCV for image decoding/encoding, reference conversion, optimized resizing, and optimized filter alternatives.
- NumPy for array operations and educational algorithm implementations.
- Matplotlib for noninteractive experiment figures.
- scikit-image for SSIM measurement in controlled experiments.
- pytest for automated tests.

No machine learning or deep learning model was introduced. Original dataset images were not overwritten.

The independent-review correction pass added regression coverage for bilinear border handling, pixel-center coordinate mapping, CLI behavior, pipeline backend selection, and experiment reproducibility.

Phase 2 assistance was used to structure classical contour-based detection, reproducible NumPy/OpenCV synthetic scenes, held-out evaluation, and manual annotation tooling. No annotations were fabricated for the existing AI-generated photographs, and no machine-learning detector was introduced.

For the web app, Codex also assisted with folder uploads, contour scoring, perspective-crop previews, scan enhancement and modes, automated verification, and project documentation. Flask and Werkzeug handle local web requests and file uploads. The scanner uses classical OpenCV and NumPy operations.

For the final checks, Codex assisted with the 56-image workflow test, the fixed-threshold baseline comparison, the synthetic input/output examples, and the report draft. The final application also uses ReportLab to generate PDFs. Team members should supply their own contribution statements and the provenance of the submitted photographs.
