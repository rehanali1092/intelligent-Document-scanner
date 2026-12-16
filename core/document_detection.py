"""Classical document boundary detection for Phase 2."""

import cv2
import numpy as np

from core.interpolation import resize_to_max_dimension
from core.page_boundary import foreground_boundary, recover_boundary, recover_outer_surface


def order_corners(points):
    points = np.asarray(points, dtype=np.float32).reshape(4, 2)
    offsets = points - points.mean(axis=0)
    ordered = points[np.argsort(np.arctan2(offsets[:, 1], offsets[:, 0]))]
    return np.roll(ordered, -int(np.argmin(ordered.sum(axis=1))), axis=0)


def _find_quad(image, edges, min_area_ratio=0.12):
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    image_area = image.shape[0] * image.shape[1]
    candidates = []
    for contour in contours:
        area = cv2.contourArea(contour)
        if area < image_area * min_area_ratio:
            continue
        perimeter = cv2.arcLength(contour, True)
        polygon = cv2.approxPolyDP(contour, 0.02 * perimeter, True)
        if len(polygon) == 4 and cv2.isContourConvex(polygon):
            quad_area = cv2.contourArea(polygon)
            rectangularity = quad_area / max(cv2.contourArea(cv2.convexHull(contour)), 1.0)
            candidates.append((quad_area * rectangularity, order_corners(polygon[:, 0, :]), rectangularity))
    if not candidates:
        return None
    score, corners, rectangularity = max(candidates, key=lambda item: item[0])
    return {"corners": corners, "score": float(score), "rectangularity": float(rectangularity)}


def detect_document_baseline(image):
    """Fixed-threshold Canny plus largest convex quadrilateral baseline."""
    if not isinstance(image, np.ndarray) or image.ndim not in (2, 3) or image.size == 0:
        raise ValueError("image must be a non-empty grayscale or BGR array")
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    edges = cv2.Canny(gray, 80, 180)
    result = _find_quad(image, edges)
    return {"corners": None, "method": "baseline", "edges": edges} if result is None else {**result, "method": "baseline", "edges": edges}


def _page_score(corners, distance, colour, minimum_contrast=10):
    sides = np.roll(corners, -1, axis=0) - corners
    lengths = np.linalg.norm(sides, axis=1)
    if min(lengths) < 12:
        return None
    directions = sides / lengths[:, None]
    angles = np.abs(np.sum(directions * np.roll(directions, -1, axis=0), axis=1))
    opposite = -(directions[:2] * directions[2:]).sum(axis=1)
    if max(angles) > 0.83 or opposite.min() < 0.69:
        return None

    height, width = distance.shape
    bounds = np.array([width - 1, height - 1])
    positions = corners[:, None] + sides[:, None] * np.linspace(0.10, 0.90, 32)[None, :, None]
    inward = np.column_stack((-directions[:, 1], directions[:, 0]))
    offset = inward[:, None] * max(3, min(height, width) / 85)
    edge = np.rint(positions).astype(int)
    inner = np.clip(np.rint(positions + offset).astype(int), 0, bounds)
    outer = np.rint(positions - offset).astype(int)
    visible = np.all((outer >= 0) & (outer <= bounds), axis=2)
    # A close crop can hide the outside of one side. Require evidence
    # along at least three sides and penalize any unobserved side.
    counts = visible.sum(axis=1)
    observed = counts >= 12
    if np.count_nonzero(observed) < 3:
        return None
    outer = np.clip(outer, 0, bounds)
    gap = distance[edge[:, :, 1], edge[:, :, 0]]
    edge_tolerance = max(5, min(height, width) / 65)
    weights = np.clip(1 - gap / edge_tolerance, 0, 1)
    support = (weights * visible).sum(axis=1)[observed] / counts[observed]
    if support.min() < 0.22 or support.mean() < 0.45:
        return None

    difference = colour[inner[:, :, 1], inner[:, :, 0]] - colour[outer[:, :, 1], outer[:, :, 0]]
    far_inner = np.clip(np.rint(positions + 2.5 * offset).astype(int), 0, bounds)
    far_outer = np.clip(np.rint(positions - 2.5 * offset).astype(int), 0, bounds)
    far_difference = colour[far_inner[:, :, 1], far_inner[:, :, 0]] - colour[far_outer[:, :, 1], far_outer[:, :, 0]]
    contrast = np.array([
        min(np.median(np.linalg.norm(near[valid], axis=1)),
            np.median(np.linalg.norm(far[valid], axis=1)))
        for near, far, valid in zip(difference[observed], far_difference[observed], visible[observed])
    ])
    if contrast.mean() < minimum_contrast or np.count_nonzero(contrast >= 4) < observed.sum() - 1:
        return None
    # Real borders show a sustained change across the side. Alternating
    # dark strokes and gaps can have high contrast but little net change.
    coherent = np.array([
        np.linalg.norm(np.median(far[valid], axis=0))
        for far, valid in zip(far_difference[observed], visible[observed])
    ])
    if np.count_nonzero(coherent >= 5) < 2:
        return None
    area = cv2.contourArea(corners) / (width * height)
    light_inside = np.clip(np.median(far_difference[:, :, 0][visible]) / 30, 0, 1)
    return float(0.32 * support.mean() + 0.10 * support.min()
                 + 0.16 * np.minimum(contrast / 40, 1).mean()
                 + 0.06 * np.minimum(coherent / 25, 1).mean()
                 + 0.13 * opposite.mean() + 0.15 * min(area / 0.68, 1)
                 + 0.08 * light_inside - 0.09 * np.count_nonzero(~observed))


def _best_page(masks, colour, minimum_score, minimum_contrast=10):
    height, width = colour.shape[:2]
    best = {}
    for mask, edge_distance in masks:
        contours, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:35]:
            area = cv2.contourArea(contour) / (width * height)
            if not 0.06 <= area <= 0.96:
                continue
            hull = cv2.convexHull(contour)
            perimeter = cv2.arcLength(hull, True)
            hull_area = cv2.contourArea(hull)
            for tolerance in (0.012, 0.022, 0.035, 0.05, 0.065):
                quad = cv2.approxPolyDP(hull, tolerance * perimeter, True)
                if len(quad) != 4:
                    continue
                rectangularity = cv2.contourArea(quad) / hull_area
                if rectangularity < 0.80:
                    continue
                corners = order_corners(quad)
                score = _page_score(corners, edge_distance, colour, minimum_contrast)
                if score is not None and score > minimum_score:
                    minimum_score = score
                    best = dict(corners=corners, score=score,
                                rectangularity=rectangularity)
    return best


def _segment_faint_page(image):
    """Try foreground segmentation and verify the result against paper edges."""
    small, scale = resize_to_max_dimension(image, 320)
    height, width = small.shape[:2]
    if min(height, width) < 32:
        return {}
    light = cv2.cvtColor(small, cv2.COLOR_BGR2LAB)[:, :, 0]
    boosted = cv2.createCLAHE(clipLimit=3, tileGridSize=(8, 8)).apply(light)
    edges = cv2.bitwise_or(cv2.Canny(light, 6, 18, L2gradient=True),
                          cv2.Canny(boosted, 12, 36, L2gradient=True))
    if cv2.countNonZero(edges) < height + width:
        return {}
    distance = cv2.distanceTransform(cv2.bitwise_not(edges), cv2.DIST_L2, 3)

    seeds = np.full((height, width), cv2.GC_PR_BGD, np.uint8)
    seeds[height // 5:height * 4 // 5, width // 5:width * 4 // 5] = cv2.GC_PR_FGD
    seeds[height * 47 // 100:height * 53 // 100, width * 45 // 100:width * 55 // 100] = cv2.GC_FGD
    seeds[:5] = seeds[-5:] = cv2.GC_BGD
    seeds[:, :5] = seeds[:, -5:] = cv2.GC_BGD
    background = np.zeros((1, 65), np.float64)
    foreground = np.zeros((1, 65), np.float64)
    cv2.grabCut(small, seeds, None, background, foreground, 1, cv2.GC_INIT_WITH_MASK)
    region = ((seeds & 1) * 255).astype(np.uint8)
    region = cv2.morphologyEx(region, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    colour = cv2.cvtColor(cv2.GaussianBlur(small, (5, 5), 0), cv2.COLOR_BGR2LAB).astype(np.float32)
    best = _best_page(((region, distance),), colour, minimum_score=0.60, minimum_contrast=5)
    if best:
        best["edges"] = cv2.resize(edges, image.shape[1::-1], interpolation=cv2.INTER_NEAREST)
        best["corners"] = (best["corners"] + 0.5) / np.asarray(scale, dtype=np.float32) - 0.5
    return best


def detect_document_proposed(image):
    """Locate a page using connected edges, contour geometry and border contrast."""
    if not isinstance(image, np.ndarray) or image.ndim not in (2, 3) or image.size == 0:
        raise ValueError("image must be a non-empty grayscale or BGR array")
    height, width = image.shape[:2]
    scale = min(1, 1000 / max(height, width))
    size = (max(1, round(width * scale)), max(1, round(height * scale)))
    thumbnail = cv2.resize(image, size, interpolation=cv2.INTER_AREA) if scale < 1 else image
    if thumbnail.ndim == 2:
        thumbnail = cv2.cvtColor(thumbnail, cv2.COLOR_GRAY2BGR)
    lab = cv2.cvtColor(cv2.GaussianBlur(thumbnail, (5, 5), 0), cv2.COLOR_BGR2LAB)
    light, a, b = cv2.split(lab)
    luminance_edges = cv2.Canny(light, 25, 75, L2gradient=True)
    chroma_edges = cv2.bitwise_or(cv2.Canny(a, 15, 45), cv2.Canny(b, 15, 45))
    edges = cv2.bitwise_or(luminance_edges, chroma_edges)
    kernel = np.ones((5, 5), np.uint8)
    closed = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, kernel)
    region_level, regions = cv2.threshold(light, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    result = {"corners": None, "method": "proposed"}
    colour = lab.astype(np.float32)

    # A light, low-chroma sheet can still form one region when a patterned background
    # interrupts its edge contours. Close gaps from writing and remove small speckles.
    chroma = np.hypot(colour[:, :, 1] - 128, colour[:, :, 2] - 128)
    paper = np.clip(light - 1.7 * chroma, 0, 255).astype(np.uint8)
    _, paper = cv2.threshold(paper, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    paper = cv2.morphologyEx(paper, cv2.MORPH_CLOSE, np.ones((11, 11), np.uint8))
    paper = cv2.morphologyEx(paper, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
    faint_edges = cv2.Canny(light, 16, 48, L2gradient=True)
    paper_edges = cv2.bitwise_or(edges, faint_edges)
    paper_distance = cv2.distanceTransform(cv2.bitwise_not(paper_edges), cv2.DIST_L2, 3)

    closing_size = max(5, (min(size) // 35) | 1)
    region_kernel = np.ones((closing_size, closing_size), np.uint8)
    connected = cv2.morphologyEx(paper_edges, cv2.MORPH_CLOSE, region_kernel)
    # One global Otsu cut can split a sheet across a cast shadow.
    _, shadow_regions = cv2.threshold(light, max(0, region_level - 22), 255, cv2.THRESH_BINARY)
    shadow_regions = cv2.morphologyEx(shadow_regions, cv2.MORPH_CLOSE, region_kernel)
    neutral = np.clip(light - 3.5 * chroma, 0, 255).astype(np.uint8)
    neutral_level, _ = cv2.threshold(neutral, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    neutral_masks = []
    for adjustment in (-30, -15, 0, 15):
        _, region = cv2.threshold(neutral, max(0, neutral_level + adjustment), 255, cv2.THRESH_BINARY)
        region = cv2.morphologyEx(region, cv2.MORPH_OPEN, region_kernel)
        region = cv2.morphologyEx(region, cv2.MORPH_CLOSE, region_kernel)
        neutral_masks.append((region, paper_distance))
    # Low-saturation paper can be darker than nearby white objects. Use
    # chroma alone as another view when finding a connected region.
    saturation = np.clip(chroma, 0, 255).astype(np.uint8)
    _, low_chroma = cv2.threshold(saturation, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    low_chroma = cv2.morphologyEx(low_chroma, cv2.MORPH_OPEN, region_kernel)
    low_chroma = cv2.morphologyEx(low_chroma, cv2.MORPH_CLOSE, region_kernel)
    masks = ((closed, paper_distance), (low_chroma, paper_distance), (connected, paper_distance),
             (regions, paper_distance), (shadow_regions, paper_distance), (paper, paper_distance), *neutral_masks)
    best = _best_page(masks, colour, minimum_score=0.59, minimum_contrast=7)
    edges = paper_edges
    if not best:
        # Local contrast can reveal a boundary that runs through a broad shadow.
        contrast = cv2.createCLAHE(clipLimit=2, tileGridSize=(8, 8)).apply(light)
        contrast_edges = cv2.bitwise_or(chroma_edges, cv2.Canny(contrast, 25, 70, L2gradient=True))
        contrast_distance = cv2.distanceTransform(cv2.bitwise_not(contrast_edges), cv2.DIST_L2, 3)
        contrast_mask = cv2.morphologyEx(contrast_edges, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
        best = _best_page(((contrast_mask, contrast_distance),), colour, minimum_score=0.61)
        if best:
            edges = contrast_edges
    if not best:
        best = _segment_faint_page(thumbnail)
        if best:
            edges = best.pop("edges")
    recovered = recover_boundary(thumbnail, best.get("corners"), best.get("score", 0))
    if recovered:
        edges = recovered.pop("edges")
        best = recovered
    if best and cv2.contourArea(best["corners"]) < .19 * size[0] * size[1] and best["score"] < .80:
        # A small, weak quadrilateral is often a diagram, text box or fold.
        best = {}
    foreground = foreground_boundary(thumbnail, best.get("corners"), best.get("score", 0))
    if foreground:
        edges = foreground.pop("edges")
        foreground["corners"] = order_corners(foreground["corners"])
        best = foreground
    if best and best["score"] < .83:
        outer = recover_outer_surface(thumbnail, best["corners"])
        if outer:
            edges = outer.pop("edges")
            outer["corners"] = order_corners(outer["corners"])
            outer["review_required"] = True
            best = outer
    if best:
        coverage = cv2.contourArea(best["corners"]) / (size[0] * size[1])
        # A geometrically plausible outline can still be a text box or one
        # sheet in a stack. Keep it editable, but flag it for individual review.
        best["review_required"] = bool(
            best.get("review_required") or coverage < .45 or best["score"] < (.86 if coverage < .55 else .74)
        )
        ratio = np.array([width / size[0], height / size[1]], dtype=np.float32)
        best["corners"] = (best["corners"] + 0.5) * ratio - 0.5
        result.update(best)
    result["edges"] = cv2.resize(edges, (width, height), interpolation=cv2.INTER_NEAREST) if scale < 1 else edges
    return result


def polygon_iou(first, second, shape):
    first_mask = np.zeros(shape[:2], dtype=np.uint8)
    second_mask = np.zeros(shape[:2], dtype=np.uint8)
    cv2.fillPoly(first_mask, [np.rint(first).astype(np.int32)], 1)
    cv2.fillPoly(second_mask, [np.rint(second).astype(np.int32)], 1)
    intersection = np.logical_and(first_mask, second_mask).sum()
    union = np.logical_or(first_mask, second_mask).sum()
    return float(intersection / union) if union else 0.0


def corner_metrics(predicted, ground_truth, image_shape):
    if predicted is None:
        return {"detected": False, "rmse_pixels": None, "normalized_rmse": None, "iou": 0.0}
    predicted = order_corners(predicted)
    ground_truth = order_corners(ground_truth)
    errors = [np.mean((np.roll(predicted, shift, axis=0) - ground_truth) ** 2) for shift in range(4)]
    reverse = predicted[::-1]
    errors.extend(np.mean((np.roll(reverse, shift, axis=0) - ground_truth) ** 2) for shift in range(4))
    rmse = float(np.sqrt(min(errors)))
    diagonal = float(np.hypot(image_shape[1], image_shape[0]))
    return {"detected": True, "rmse_pixels": rmse, "normalized_rmse": rmse / diagonal, "iou": polygon_iou(predicted, ground_truth, image_shape)}
