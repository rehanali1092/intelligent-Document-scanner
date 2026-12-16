# IntelliScan
## Intelligent document scanning with classical digital image processing

Semester project report · 16 December 2026

**Submission details to complete:** Add the team members, roll numbers, individual contributions, and dataset provenance before submitting.

## 1. Abstract

IntelliScan is a local application that converts document photos into perspective-corrected scans. It uses OpenCV and NumPy to locate page boundaries, correct geometry, reduce uneven illumination, and render the result in colour, grayscale, binary black-and-white, or Black Ink. The browser workflow keeps the original photo available and lets the user confirm or adjust the four corners before exporting.

The scanner processed all 56 images in the supplied folder. Of the 51 images with an annotated target quadrilateral, the current detector produced 32 usable crops. A fixed-threshold Canny baseline produced 3 usable crops on the same references. Mean polygon intersection over union was 0.7324 for the current detector and 0.0713 for the baseline, with zero assigned to misses. The difficult cases were overlapping sheets, curved notebooks, and photos with page edges outside the frame.

## 2. Problem and scope

A photo of a document often includes background clutter, uneven lighting, shadows, skew, and perspective distortion. An incorrect crop can remove useful content even when the resulting rectangle looks plausible. IntelliScan therefore estimates the page boundary, presents the proposed outline, and lets the user compare the crop against the original.

The input is a single image or a folder of photos. The output is a full-resolution PNG or a PDF with each selected scan fitted inside a page. The same workflow supports batches and allows the user to choose a different rendering mode for each page. The application uses no trained model or remote scanning service. Black Ink operates on photographed strokes and produces an image.

## 3. Image representation and preprocessing

The Flask app decodes each accepted file as an 8-bit BGR image. It checks that the decoded image is readable and within the configured size limits. The detector works on a smaller copy to reduce computation. It transfers the recovered corner positions back to the original image using the resize scale and pixel-centre coordinates. Rectification and export then use the full-resolution image.

The repository also includes educational implementations of nearest-neighbour and bilinear interpolation, intensity histograms, and mean, Gaussian, and median filtering. In the detector, Gaussian smoothing reduces noise before edge extraction. Lab colour separates lightness from chroma so that the pipeline can use a boundary that differs in colour even when its brightness is similar to the background.

## 4. Boundary detection

The comparison baseline converts the input to grayscale, applies Canny with fixed thresholds of 80 and 180, finds external contours, and proposes a sufficiently large convex quadrilateral. It represents a straightforward method whose success depends on a connected, visible page outline.

The proposed method combines Canny responses from Lab lightness and chroma. Morphological closing connects small gaps. Otsu thresholds and low-chroma masks supply region-based alternatives. For each contour, the detector approximates its convex hull and evaluates four-corner proposals. An edge-distance map measures support along the sides. The score also considers contrast across the border and the quadrilateral's geometry.

If the outline is interrupted, line-based recovery can supply missing straight sides. Foreground segmentation can supply an alternative outline for a sheet whose outline is curved or disconnected. The detector also checks whether repeated notebook ruling appears in a close-up that already fills the frame. This avoids selecting a box drawn inside the notebook as the edge of the paper.

When an initial crop may be an inner panel, an extra pass samples Lab colour inside the proposal and searches for a larger connected paper surface. An expansion must contain most of the initial proposal and agree with both the surface mask and visible edges. Expanded crops require individual review. A low score or small crop can also mark an outline for individual review. The visible proposal stays available as a starting point. Batch confirmation skips those pages, as well as edited outlines and pages with no usable automatic proposal. Each can still be confirmed using **Apply Corners**.

## 5. Perspective correction and deskew

The app orders the four corners clockwise from the top left. It estimates the output dimensions from the opposing side lengths and computes a projective transformation into a rectangle. OpenCV samples the original image with bilinear interpolation. Four well-placed points are enough to straighten perspective on a planar sheet. A curved sheet can still contain distorted lines after this step.

The app also supports 90-degree rotations. For smaller residual tilt, it uses a probabilistic Hough transform on a rectified crop. It ignores the outer margin and looks for agreement across several near-horizontal lines. After applying an estimated rotation, it measures the result again. It retains the correction only when the residual is within the configured ±0.5° tolerance.

## 6. Enhancement and scan modes

The enhancement pipeline estimates the paper surface by morphological closing and smooths that estimate with bilateral filtering. It adjusts local lightness in Lab to reduce shadows, corrects shadow colour when there is enough reference paper, and uses conservative local contrast enhancement and sharpening to improve readability. The original and corrected colour views remain available for visual comparison.

| Mode | Processing and purpose |
| --- | --- |
| Colour | Keeps the colour information in the corrected or enhanced crop. |
| Grayscale | Converts the selected crop to a single intensity channel. |
| Black-and-white | Uses a local threshold and a dark-stroke mask to produce binary output. |
| Black Ink | Estimates the local paper brightness and increases the contrast of visible strokes against white paper. Long repeated ruling can be lightened while retaining stronger writing at intersections. |

Black Ink is useful on ruled notebooks, but faint pencil marks and printed rules can have similar contrast. Colour and binary output remain available when the visual result is more readable for a particular page.

## 7. Evaluation method and results

The 56 supplied inputs were processed through the Flask app. The [per-image review](dataset_review.csv) records approximate manually marked visible-page corners for 51 images. Five images were excluded from polygon scoring because no single defensible quadrilateral was assigned. They remained in the workflow tests.

Intersection over union divides the area shared by the proposed crop and the marked crop by the area of their union. Reference retention divides the intersection by the area of the marked crop. Measuring both penalizes unnecessary background and exposes crops that lose visible page area. A proposal was classified as usable when IoU was at least 0.85 and reference retention was at least 0.93. This is a geometry check, not a count of readable characters.

| Method | Usable | Proposal needs review | No proposal | Mean IoU |
| --- | ---: | ---: | ---: | ---: |
| Fixed-threshold Canny baseline | 3 | 1 | 47 | 0.0713 |
| Current IntelliScan detector | 32 | 10 | 9 | 0.7324 |

Both methods used the same 51 reference polygons. An image with no proposal contributed zero to mean IoU. The supplied folder was used during tuning, so these figures describe this dataset and should not be treated as unseen-image accuracy.

The batch-review rule flagged 7 of the 10 non-usable proposals. It also flagged 10 of the 32 usable ones, requiring an extra confirmation on those pages. Three non-usable proposals remained batch-eligible, so a user should still inspect the preview. Tests also covered corner confirmation, enhancement, all four modes, and export of a 56-page PDF and a ZIP of 56 PNG images.

## 8. Failure analysis

- **Frame-filling ruled pages:** An internal diagram or ruling can resemble a contour. The ruled-frame check helps when the paper already fills the photo.
- **Curved sheets and open notebooks:** Strong creases and gutter shadows can pull the detected outline away from the edge. Foreground recovery improves some of these images. A single homography cannot fully flatten a curved surface.
- **Overlapping pale sheets:** Several papers may have nearly identical colour and no continuously visible border. The user may need to identify the intended sheet and place the corners manually.
- **Faint marks and hard shadows:** Local illumination correction can help, but faint strokes can still lose contrast. Comparing Colour with Black Ink is useful for deciding what to export.
- **Clipped pages:** The scanner can preserve what is visible inside the photograph. Cropping cannot recover content outside the camera frame.

## 9. How to run and demonstrate

From the project root, run `.venv/bin/python app.py` on Linux with the existing environment, then open `http://127.0.0.1:5000/`. Installation and Windows instructions are in the [README](../README.md).

1. Start with the [sample input](samples/input.png). Review its automatic outline and apply the corners.
2. Show the [corrected colour scan](samples/corrected-colour.png) and [enhanced Black Ink scan](samples/enhanced-black-ink.png). Explain the difference between geometry correction and enhancement.
3. Use a difficult photograph to demonstrate manual corner confirmation, or import a folder to show how **Confirm Detected Corners** leaves flagged pages pending.
4. Export the current page or a mixed-mode batch. The [sample PDF](samples/black-ink.pdf) was generated by the application.

## 10. Conclusion, references, and disclosure

The current detector improves on the fixed-threshold baseline on the supplied dataset, particularly when an uninterrupted grayscale edge is unavailable. The combination of a visible outline, manual corner correction, and conservative batch confirmation makes the remaining crop failures detectable before export.

The implementation uses OpenCV for edge detection, morphology, Hough transforms, region segmentation and geometric warping, NumPy for array and metric computations, Flask and Werkzeug for the local web application, and ReportLab for PDF generation. The project source contains the applicable methods in [document detection](../core/document_detection.py), [boundary recovery](../core/page_boundary.py), and [scan processing](../core/preprocessing.py). See the [AI assistance disclosure](ai_assistance.md) for development assistance and third-party usage.
