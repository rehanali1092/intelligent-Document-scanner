# IntelliScan

IntelliScan is a local Flask app for preparing document scans. It uses classical Python, OpenCV and NumPy to detect page boundaries, correct perspective and produce colour, grayscale, black-and-white and Black Ink output.

## Desktop window

With Chrome or Chromium installed and the Python environment ready, run:

```bash
.venv/bin/python desktop.py
```

On Windows, run `.venv\Scripts\python.exe desktop.py`. Use `--browser` to specify a browser executable. Closing the desktop window stops its local server. Each launch opens a fresh workspace. Export scans before closing to keep them in your chosen location.

Use **+** and **−** to zoom the corner editor, drag the photo to pan, or double-click near a corner to zoom there. **Fit** restores the whole image. The zoom controls affect the editor view only.

## Run

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe app.py
```

On Linux or macOS, run:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Open `http://127.0.0.1:5000/`. Select **Scan Image** to open the file picker, or drop a photo on **Original Image**. For a folder, select **Scan Folder** and choose a directory. Browse its thumbnails and processing statuses in **Pages**. Supported formats are JPEG, PNG, BMP, TIFF and WebP. Folder import can include nested files and accepts up to 100 files and 128 MB per request, with limits of 10 MB and 20 megapixels per image. Unreadable and unsupported files are reported individually.

Review the corners on each **Original Image** and select **Apply Corners** to confirm that page. If all remaining automatic outlines look correct, select **Confirm All Corners** to apply them together. **Confirm Detected Corners** applies the batch-eligible outlines and leaves pages marked **Review corners** pending. Use **Apply Corners** to confirm those individually. Editing a confirmed outline returns that page to pending. When every page is confirmed, **Enhance Documents** processes the scans and opens a gallery with one enhanced preview per row in sidebar order. Check one or more previews and click **Enhance Selected** to run another pass on those results in place. **Compare Page** displays the active page's latest enhanced scan beside its corrected crop.

The enhancement pipeline estimates paper illumination with morphological closing and edge-aware smoothing. It normalizes Lab lightness and matches the colour of shadowed paper to a well-lit part of the same page. The colour correction fades on pixels whose colour differs from the local paper, protecting inks and highlights. Blended bilateral denoising, conservative CLAHE contrast, and bounded unsharp masking refine the scan. Enhanced copies retain the corrected crop's dimensions, and the original corrected scan stays available for comparison.

Use **Rotate Left** or **Rotate Right** after confirming a page to turn it 90° in either direction. IntelliScan uses Canny and the Probabilistic Hough Transform on the crop to estimate small tilts. When enough lines agree, it rotates on a padded canvas and measures the result again. The corrected preview shows the measured before/after angles when the residual passes within ±0.5°. An unverified result uses the perspective-corrected crop at the chosen orientation.

Individual images and complete folders append to the current workspace. Folder files are imported in natural filename order. To reorder, drag a thumbnail in **Pages**, or use **Move Up** or **Move Down**. Page numbers follow the current order. **Remove** clears the selected page from the current workspace and keeps its source file.

Choose a scan mode per page. The app saves the choice in the current browser tab, including across refreshes. Use **Export PDF** or **Download PNG** beneath a confirmed page's preview to save that page. Once all pages are confirmed, **Save All Images** saves numbered, full-resolution PNGs to a selected folder, and **Export All PDF** combines the scans in sidebar order. Both use each page's selected mode and corrected or enhanced version. When the browser lacks a writable folder picker, IntelliScan provides numbered PNG download links.

**Black Ink** extracts the visible strokes from a corrected or enhanced page. It estimates the local paper brightness, then maps handwriting, printing and drawings to dark strokes on white. It also lightens repeated ruling when the line pattern supports it. Black Ink and Black & White use local pen colour when available to suppress faint background marks. Choose **Colour** for the colour scan. In **Compare Page**, Black Ink appears beside the corrected colour version. Black Ink is available for PNG and PDF exports. Apply corners again if a scan saved before this update has no Black Ink option.

## Project layout

| Path | Purpose |
| --- | --- |
| `app.py` | Starts Flask and handles uploads, folder scanning, corner edits and image downloads. |
| `core/` and `utils/` | Page detection, perspective correction, enhancement, educational DIP functions and image I/O. |
| `templates/` and `static/` | Browser interface, styling and interactions. |
| `report/` | DIP methods, experiment findings and AI disclosure. |

Every PDF uses A4 portrait pages. Scans are centered and scaled to fit, with their original proportions and pixel resolution preserved.

## Local scan storage

On Windows, IntelliScan creates `uploads` and `processed` under `%LOCALAPPDATA%\IntelliScan` when you start it. Import your own images to begin a new workspace. If `LOCALAPPDATA` is unavailable, it uses `~/.local/share/IntelliScan`.

## Project scope

The assignment permits relevant libraries and disclosed pretrained models. It prohibits integrating a complete existing scanner or delegating core scanning to a commercial API. The project uses its own classical image-processing pipeline. [Final report draft](report/final_report.md) · [Current progress](PROJECT_PROGRESS.md) · [Per-image evaluation](report/dataset_review.csv) · [AI assistance](report/ai_assistance.md)

## Current limitations

Photos with clipped or hidden edges can require manual cropping or a new photo. Automatic deskew needs consistent near-horizontal structure, such as rules or table borders.
