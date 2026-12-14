# IntelliScan Phase 2 Report — Automatic Document Boundary Detection

## Dataset policy

The historical Phase 2 benchmark used programmatically generated scenes with exact projected corners and separate development and held-out splits. The required team-photo evaluation is tracked in [project progress](../PROJECT_PROGRESS.md).

## Implemented methods

- Baseline: fixed-threshold Canny edge detection and largest convex quadrilateral.
- Original Phase 2 detector: Gaussian preprocessing, adaptive Canny thresholds, morphological closing, and scored convex quadrilateral selection. The web app also uses chroma edges and compares edge support and contrast on both sides of a candidate boundary. A light, low-chroma paper mask helps recover the full sheet on colourful backgrounds. Local contrast provides a fallback for edges that pass through a shadow. For weak or disconnected outlines, the final fallback uses OpenCV GrabCut to propose a foreground region and checks all four edges using weaker Canny gradients.
- Evaluation: detection rate, corner RMSE, normalized RMSE, polygon IoU, and processing time.

## Actual controlled evaluation

The experiment runner generated 8 development and 8 held-out programmatic scenes, including rotation, shadows, clutter, noise, blur, low contrast, and partial visibility. The held-out set produced 16 detector records:

| Method | Detection rate | Mean IoU | Mean normalized RMSE (detected) |
|---|---:|---:|---:|
| Baseline | 75% | 0.7299 | 0.003785 |
| Proposed | 75% | 0.7220 | 0.004998 |

These historical results use controlled programmatic images. The Phase 2 regression suite passed all 67 tests at the time.

The expanded benchmark added four generated page layouts with eight imaging conditions per split. The original detector returned a boundary on 31/40 development scenes and 32/40 held-out scenes, with mean IoU of 0.7465 and 0.7707. The fixed-threshold baseline returned a boundary on 31/40 in each split. Misses contributed zero IoU. For the revised web detector's historical results, see [project progress](../PROJECT_PROGRESS.md).

## Limitations and next steps

The required evaluation on team-collected photos is pending. Record automatic boundary and crop results before making manual adjustments. Perspective rectification uses a homography with bilinear sampling at the source image's resolution. The corner distances estimate output dimensions in pixels.
