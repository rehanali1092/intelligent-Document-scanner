
import cv2
import numpy as np

from core.interpolation import resize_to_max_dimension


DESKEW_TOLERANCE = 0.5


def rectify_document(image, corners, max_pixels=20_000_000):
    """Warp original-resolution TL, TR, BR, BL pixel centers to a rectangle."""
    points = np.asarray(corners, dtype=np.float32)
    if points.shape != (4, 2) or not np.isfinite(points).all():
        raise ValueError("Four finite document corners are required.")
    if not cv2.isContourConvex(points) or cv2.contourArea(points, oriented=True) < 1:
        raise ValueError("Document corners do not form a usable clockwise quadrilateral.")
    top, right, bottom, left = np.linalg.norm(np.roll(points, -1, axis=0) - points, axis=1)
    width = int(round(max(top, bottom))) + 1
    height = int(round(max(left, right))) + 1
    if min(width, height) < 2 or width * height > max_pixels:
        raise ValueError("Rectified page dimensions are outside the supported range.")
    target = np.float32([[0, 0], [width-1, 0], [width-1, height-1], [0, height-1]])
    transform = cv2.getPerspectiveTransform(points, target)
    return cv2.warpPerspective(image, transform, (width, height), flags=cv2.INTER_LINEAR)


def _as_grayscale_input(image):
    if not isinstance(image, np.ndarray) or image.ndim not in (2, 3):
        raise ValueError("Image must be a 2-D grayscale or 3-D colour array")
    if image.size == 0:
        raise ValueError("Image must not be empty")
    if image.ndim == 2:
        return image
    if image.shape[2] != 3:
        raise ValueError("Colour image must have exactly three BGR channels")
    return None


def grayscale_average(image):
    """
    Convert BGR image to grayscale using
    the average method.
    """

    if _as_grayscale_input(image) is not None:
        return image.copy()

    # Extract individual colour channels
    blue = image[:, :, 0].astype(np.float32)
    green = image[:, :, 1].astype(np.float32)
    red = image[:, :, 2].astype(np.float32)

    # Calculate average intensity
    gray = (red + green + blue) / 3

    return np.rint(gray).astype(np.uint8)


def grayscale_weighted(image):
    """
    Convert BGR image to grayscale using
    the weighted luminosity method.
    """

    if _as_grayscale_input(image) is not None:
        return image.copy()

    blue = image[:, :, 0].astype(np.float32)
    green = image[:, :, 1].astype(np.float32)
    red = image[:, :, 2].astype(np.float32)

    gray = (
        0.299 * red
        + 0.587 * green
        + 0.114 * blue
    )

    return np.rint(gray).astype(np.uint8)


def grayscale_opencv(image):
    """
    OpenCV grayscale conversion for comparison.
    """

    if _as_grayscale_input(image) is not None:
        return image.copy()
    return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)


def estimate_document_skew(image):
    """Return the signed tilt of agreeing text or rule lines on a rectified page."""
    gray, _ = resize_to_max_dimension(grayscale_opencv(image), 1200)
    height, width = gray.shape
    if min(height, width) < 32:
        return None
    # Ignore the page perimeter so a crop edge cannot dominate the estimate.
    margin_x, margin_y = round(width * 0.05), round(height * 0.05)
    interior = gray[margin_y:height - margin_y, margin_x:width - margin_x]
    edges = cv2.Canny(cv2.GaussianBlur(interior, (3, 3), 0), 40, 120)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 360, threshold=30,
                            minLineLength=max(24, round(width * 0.14)),
                            maxLineGap=max(4, round(width * 0.025)))
    if lines is None:
        return None

    x1, y1, x2, y2 = lines.reshape(-1, 4).astype(float).T
    dx, dy = x2 - x1, y2 - y1
    angles = (np.degrees(np.arctan2(dy, dx)) + 90) % 180 - 90
    near_horizontal = np.abs(angles) <= 10
    angles = angles[near_horizontal]
    if angles.size < 3:
        return None

    # Project each segment to the same x coordinate and merge duplicate edges on one row.
    center_x = (interior.shape[1] - 1) / 2
    rows = y1[near_horizontal] + (center_x - x1[near_horizontal]) * dy[near_horizontal] / dx[near_horizontal]
    order = np.argsort(rows)
    breaks = np.flatnonzero(np.diff(rows[order]) > 5) + 1
    row_angles = np.array([np.median(group) for group in np.split(angles[order], breaks)])
    median = np.median(row_angles)
    agreeing = row_angles[np.abs(row_angles - median) <= 1]
    if agreeing.size < max(3, int(np.ceil(0.65 * row_angles.size))):
        return None
    return float(np.median(agreeing))


def deskew_document(image, max_pixels=20_000_000):
    """Keep a deskewed page only when a second measurement passes the tolerance."""
    before = estimate_document_skew(image)
    report = dict(status="unverified", before_degrees=before, after_degrees=None,
                  tolerance_degrees=DESKEW_TOLERANCE)
    if before is None:
        return image, {**report, "reason": "insufficient_lines"}
    if abs(before) <= DESKEW_TOLERANCE:
        return image, {**report, "status": "level"}

    height, width = image.shape[:2]
    center = ((width - 1) / 2, (height - 1) / 2)
    # In image coordinates y increases downward. A positive measured tilt needs
    # OpenCV's positive (counterclockwise) rotation to level the line.
    transform = cv2.getRotationMatrix2D(center, before, 1)
    cosine, sine = np.abs(transform[0, :2])
    rotated_width = int(np.ceil(width * cosine + height * sine))
    rotated_height = int(np.ceil(height * cosine + width * sine))
    if rotated_width * rotated_height > max_pixels:
        return image, {**report, "reason": "size_limit"}
    transform[:, 2] += ((rotated_width - width) / 2, (rotated_height - height) / 2)
    corrected = cv2.warpAffine(image, transform, (rotated_width, rotated_height),
                               flags=cv2.INTER_LINEAR, borderValue=(255, 255, 255))
    after = estimate_document_skew(corrected)
    if after is None or abs(after) > DESKEW_TOLERANCE:
        return image, {**report, "after_degrees": after, "reason": "verification_failed"}
    return corrected, {**report, "status": "corrected", "after_degrees": after}


def _paper_lightness(small):
    """Estimate the paper surface on a small lightness image."""
    radius = max(1, round(min(small.shape) / 42))
    size = 2 * radius + 1
    paper = cv2.morphologyEx(small, cv2.MORPH_CLOSE, np.ones((size, size), np.uint8))
    # Smooth the background estimate without spreading a sharp shadow boundary.
    return cv2.bilateralFilter(paper, size, 20, max(2, radius / 2))


def _apply_lightness_gain(gray, paper, target):
    height, width = gray.shape
    gain = np.clip(target / np.maximum(paper.astype(np.float32), 1), 1, 2.5)
    gain = cv2.resize(gain, (width, height), interpolation=cv2.INTER_LINEAR)
    return np.rint(np.minimum(gray * gain, 255)).astype(np.uint8)


def correct_page_lighting(gray):
    """Correct broad shadows on rectified light paper without filtering the ink."""
    if not isinstance(gray, np.ndarray) or gray.dtype != np.uint8 or gray.ndim != 2 or not gray.size:
        raise ValueError("Expected a nonempty uint8 grayscale page.")
    small, _ = resize_to_max_dimension(gray, 800)
    paper = _paper_lightness(small)
    return _apply_lightness_gain(gray, paper, float(np.percentile(paper, 95)))


def _correct_shadow_colour(lab, small, paper, target):
    """Match the chroma of shadowed paper to the lit paper on the same page."""
    light, a, b = cv2.split(small)
    shadow = np.clip((target - paper.astype(np.float32) - 5) / 18, 0, 1)
    if shadow.max() == 0:
        return

    near_surface = np.abs(light.astype(np.int16) - paper) <= 10
    neutral_enough = np.hypot(a.astype(np.float32) - 128, b.astype(np.float32) - 128) <= 28
    lit = near_surface & neutral_enough & (paper >= target - 9)
    if np.count_nonzero(lit) < max(16, light.size * 0.04):
        return
    reference_a, reference_b = float(np.median(a[lit])), float(np.median(b[lit]))
    near_reference = np.hypot(a.astype(np.float32) - reference_a, b.astype(np.float32) - reference_b) <= 32
    sample = near_surface & near_reference & (paper >= max(28, target * 0.4))
    if np.count_nonzero(sample & (shadow >= 0.5)) < 16:
        return

    # Fill gaps from text and saturated markings before estimating the paper colour.
    gaps = (~sample).astype(np.uint8) * 255
    size = lab.shape[1], lab.shape[0]
    local_a, local_b = [
        cv2.resize(cv2.medianBlur(cv2.inpaint(channel, gaps, 3, cv2.INPAINT_NS), 9).astype(np.float32),
                   size, interpolation=cv2.INTER_LINEAR)
        for channel in (a, b)
    ]
    difference = cv2.magnitude(lab[:, :, 1].astype(np.float32) - local_a,
                               lab[:, :, 2].astype(np.float32) - local_b)
    weight = cv2.resize(shadow, size, interpolation=cv2.INTER_LINEAR)
    # Fade the correction for pixels whose chroma differs from the nearby paper.
    weight *= np.clip((30 - difference) / 16, 0, 1)
    for channel, local, reference in ((1, local_a, reference_a), (2, local_b, reference_b)):
        offset = np.clip(local - reference, -25, 25) * weight
        lab[:, :, channel] = np.clip(np.rint(lab[:, :, channel] - offset), 0, 255).astype(np.uint8)


def correct_colour_lighting(image):
    """Correct lightness of a rectified BGR page, retaining Lab chroma channels."""
    if not isinstance(image, np.ndarray) or image.dtype != np.uint8 or image.ndim != 3 or image.shape[2] != 3 or not image.size:
        raise ValueError("Expected a nonempty uint8 BGR page.")
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
    corrected = correct_page_lighting(lab[:, :, 0])
    if np.array_equal(corrected, lab[:, :, 0]):
        return image.copy()
    lab[:, :, 0] = corrected
    return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)


def enhance_scan(image):
    """Normalize paper lighting and colour, then improve detail on Lab lightness."""
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
    if not np.ptp(lab[:, :, 0]):
        return image.copy()
    small, _ = resize_to_max_dimension(lab, 800)
    paper = _paper_lightness(small[:, :, 0])
    target = float(np.percentile(paper, 95))
    # Lift underexposed paper, with a separate target for colour sampling
    # so the reference still comes from actual lit pixels in this scan.
    bright_target = max(target, min(220, target * 1.28))
    lightness = _apply_lightness_gain(lab[:, :, 0], paper, bright_target)
    _correct_shadow_colour(lab, small, paper, target)
    denoised = cv2.bilateralFilter(lightness, 5, 16, 2)
    balanced = cv2.addWeighted(lightness, 0.4, denoised, 0.6, 0)
    grid = tuple(min(8, max(1, dimension // 16)) for dimension in lightness.shape[::-1])
    contrast = cv2.createCLAHE(clipLimit=1.5, tileGridSize=grid).apply(balanced)
    balanced = cv2.addWeighted(balanced, 0.8, contrast, 0.2, 0)
    soft = cv2.GaussianBlur(balanced, (0, 0), 1)
    detail = balanced.astype(np.int16) - soft
    # Boost edges gently and leave small high-frequency noise alone.
    detail = np.clip(detail, -16, 16)
    detail[np.abs(detail) <= 3] = 0
    lab[:, :, 0] = np.clip(balanced + np.rint(detail.astype(np.float32) * 0.35), 0, 255).astype(np.uint8)
    return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)


def _remove_weak_specks(output, contrast):
    """Erase compact, low-contrast islands while keeping strong punctuation."""
    foreground = cv2.compare(output, 245, cv2.CMP_LT)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(foreground, connectivity=8)
    diameter = max(2, min(12, round(min(output.shape) * .009)))
    weak = ((stats[:, cv2.CC_STAT_WIDTH] <= diameter)
            & (stats[:, cv2.CC_STAT_HEIGHT] <= diameter)
            & (stats[:, cv2.CC_STAT_AREA] <= max(3, diameter * diameter // 2)))
    weak[0] = False
    strong_pixels = (foreground != 0) & (contrast >= 42)
    strong_counts = np.bincount(labels[strong_pixels], minlength=count)
    weak &= strong_counts < 2
    output[weak[labels]] = 255
    return output


def black_white_scan(gray, colour_ink=None):
    """Produce a binary scan with a local contrast floor and speck cleanup."""
    softened = cv2.GaussianBlur(gray, (3, 3), .65)
    contrast = _ink_contrast(softened)
    sample, _ = resize_to_max_dimension(contrast, 600)
    cutoff = int(np.clip(np.percentile(sample, 65) + 10, 12, 27))
    window = min(101, max(3, (min(gray.shape) // 20) | 1))
    local = cv2.adaptiveThreshold(softened, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                  cv2.THRESH_BINARY, window, 7)
    binary = cv2.bitwise_or(local, cv2.compare(contrast, cutoff, cv2.CMP_LT))
    # Strong strokes can be wider than the adaptive threshold window.
    binary = cv2.bitwise_and(binary, cv2.compare(contrast, 45, cv2.CMP_LT))
    if colour_ink is not None:
        binary = _clean_coloured_paper(binary, contrast, colour_ink)
    return _remove_weak_specks(binary, contrast)


def _ruling_pattern(mask):
    """Estimate a repeated direction and count strong crossings for a table."""
    height, width = mask.shape
    segments = cv2.HoughLinesP(mask, 1, np.pi / 360, max(12, round(width * .10)),
                               minLineLength=max(20, round(width * .23)),
                               maxLineGap=max(3, round(width * .04)))
    if segments is None:
        return 0, 0.0, 0
    x1, y1, x2, y2 = segments.reshape(-1, 4).T.astype(float)
    dx, dy = x2 - x1, y2 - y1
    aligned = (np.abs(dx) > width * .20) & (np.abs(dy) <= np.abs(dx) * .21)
    if not aligned.any():
        return 0, 0.0, 0
    slopes = dy[aligned] / dx[aligned]
    rows = y1[aligned] + (width / 2 - x1[aligned]) * slopes
    order = np.argsort(rows)
    groups = np.split(order, np.flatnonzero(np.diff(rows[order]) > max(3, height * .012)) + 1)
    levels = np.array([np.median(rows[group]) for group in groups])
    spacing = np.diff(levels) / height
    span = np.ptp(levels) / height
    regular = len(spacing) > 0 and np.mean((spacing >= .015) & (spacing <= .09)) >= .58
    slope = float(np.median([np.median(slopes[group]) for group in groups]))
    long_crossings = sum(np.max(np.abs(dx[aligned][group])) >= width * .58 for group in groups)
    return len(groups) if span >= .48 and regular else 0, slope, long_crossings if span >= .38 else 0


def _lighten_ruling(strength, noise_floor):
    small, _ = resize_to_max_dimension(strength, 800)
    if min(small.shape) < 40:
        return strength
    mask = cv2.compare(small, max(8, noise_floor), cv2.CMP_GE)
    horizontal = _ruling_pattern(mask)
    vertical = _ruling_pattern(np.ascontiguousarray(mask.T))
    transposed = vertical[0] > horizontal[0]
    along, across = (vertical, horizontal) if transposed else (horizontal, vertical)
    count, slope, _ = along
    if count < 8 or across[2] >= max(4, round(along[2] * .38)):
        return strength

    working = np.ascontiguousarray(strength.T) if transposed else strength
    length = max(9, min(151, round(working.shape[1] * .075)) | 1)
    offsets = np.unique(np.rint((slope + np.linspace(-.10, .10, 5)) * (length // 2)).astype(int))
    ruling = np.zeros_like(working)
    for offset in offsets:
        margin = abs(offset)
        kernel = np.zeros((2 * margin + 1, length), np.uint8)
        cv2.line(kernel, (0, margin - offset), (length - 1, margin + offset), 1, 1)
        estimate = cv2.morphologyEx(working, cv2.MORPH_OPEN, kernel)
        cv2.max(ruling, estimate, dst=ruling)

    # A long, repeated stroke contributes a baseline. Subtract a bounded
    # share so stronger writing at intersections remains visible.
    reduction = cv2.min(cv2.convertScaleAbs(ruling, alpha=.70), 36)
    cleaned = cv2.subtract(working, reduction)
    return np.ascontiguousarray(cleaned.T) if transposed else cleaned


def _ink_contrast(gray):
    """Estimate stroke darkness relative to the surrounding paper."""
    # A closing at native resolution protects thin pen strokes and also
    # tracks hard shadow boundaries that a reduced image can blur.
    short_side = min(gray.shape)
    radius = min(35, max(2, round(short_side / 65)))
    size = 2 * radius + 1
    paper = cv2.morphologyEx(gray, cv2.MORPH_CLOSE, np.ones((size, size), np.uint8))
    smooth_paper = cv2.medianBlur(paper, 5)
    paper = cv2.max(smooth_paper, gray)
    residual = cv2.subtract(paper, gray)

    # Use relative darkness so the same pen remains visible in a shadow.
    contrast = cv2.divide(residual, cv2.max(paper, 48), scale=255)
    smoothed = cv2.GaussianBlur(contrast, (3, 3), 0.65)
    # A stronger stroke may be just one pixel wide. Keep its core while
    # attenuating small variations in JPEG blocks and textured paper.
    return cv2.addWeighted(contrast, .72, smoothed, .28, 0)


def black_ink_scan(gray, colour_ink=None):
    """Render photographed ink on white paper using local background contrast."""
    strength = _ink_contrast(gray)
    sample, _ = resize_to_max_dimension(strength, 600)
    noise_floor = int(np.clip(np.percentile(sample, 65) + 8, 9, 26))
    lookup = np.clip((np.arange(256, dtype=np.float32) - noise_floor) / 48, 0, 1)
    lookup = np.rint(255 * (1 - lookup)).astype(np.uint8)
    output = cv2.LUT(_lighten_ruling(strength, noise_floor), lookup)
    if colour_ink is not None:
        output = _clean_coloured_paper(output, strength, colour_ink)
    return _remove_weak_specks(output, strength)


def coloured_ink_support(image):
    """Find locally saturated strokes that can guide background cleanup."""
    _, red_green, blue_yellow = cv2.split(cv2.cvtColor(image, cv2.COLOR_BGR2LAB))
    window = max(5, min(31, round(min(blue_yellow.shape) / 45) | 1))
    blue = cv2.subtract(cv2.medianBlur(blue_yellow, window), blue_yellow)
    red = cv2.subtract(red_green, cv2.medianBlur(red_green, window))
    colour = cv2.max(blue, red)
    if np.count_nonzero(colour >= 12) < max(16, colour.size * .002):
        return None

    mask = cv2.compare(colour, 5, cv2.CMP_GE)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    strong = np.bincount(labels[colour >= 12], minlength=count)
    keep = (strong >= 2) & (stats[:, cv2.CC_STAT_AREA] >= 5)
    keep[0] = False
    return keep[labels]


def _clean_coloured_paper(output, contrast, colour_ink):
    nearby = cv2.dilate(colour_ink.astype(np.uint8), np.ones((3, 3), np.uint8)) != 0
    # Keep strong neutral strokes and pixels adjacent to confirmed colour ink.
    output[(~nearby) & (contrast < 84)] = 255
    output[colour_ink & (contrast >= 8)] = 0
    return output


def compare_grayscale_methods(image):
    """Return grayscale outputs and weighted-versus-OpenCV error metrics."""
    outputs = {
        "average": grayscale_average(image),
        "weighted": grayscale_weighted(image),
        "opencv": grayscale_opencv(image),
    }
    difference = np.abs(
        outputs["weighted"].astype(np.int16)
        - outputs["opencv"].astype(np.int16)
    )
    return {
        "images": outputs,
        "mean_absolute_difference": float(np.mean(difference)),
        "maximum_absolute_difference": int(np.max(difference)),
        "original_memory_bytes": int(image.nbytes),
        "grayscale_memory_bytes": int(outputs["weighted"].nbytes),
    }


def save_grayscale_comparison(image, output_path):
    """Save original, average, weighted, and OpenCV grayscale comparison."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    result = compare_grayscale_methods(image)
    rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB) if image.ndim == 3 else image
    figure, axes = plt.subplots(2, 2, figsize=(12, 10))
    axes[0, 0].imshow(rgb, cmap="gray" if image.ndim == 2 else None)
    axes[0, 0].set_title("Original Image")
    for axis, name in zip(axes.flat[1:], ("average", "weighted", "opencv")):
        axis.imshow(result["images"][name], cmap="gray", vmin=0, vmax=255)
        axis.set_title(f"{name.title()} Grayscale")
    for axis in axes.flat:
        axis.axis("off")
    figure.tight_layout()
    figure.savefig(output_path, dpi=150)
    plt.close(figure)
    return output_path
