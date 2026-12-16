"""Recover page sides when a contour is broken by shadows, folds or a tight crop."""

from itertools import product

import cv2
import numpy as np

from core.interpolation import resize_to_max_dimension


def _sample(image, points):
    bounds = np.array(image.shape[1::-1]) - 1
    pixels = np.clip(np.rint(points).astype(int), 0, bounds)
    x, y = np.moveaxis(pixels, -1, 0)
    return image[y, x]


def _line_groups(lab, edges):
    height, width = edges.shape
    short_side = min(height, width)
    segments = cv2.HoughLinesP(
        edges, 1, np.pi / 360, max(12, round(short_side * .055)),
        minLineLength=max(12, round(short_side * .17)),
        maxLineGap=max(5, round(short_side * .10)),
    )
    if segments is None:
        return None
    groups = [[] for _ in range(4)]
    for start, end in segments.reshape(-1, 2, 2):
        delta = end - start
        length = np.linalg.norm(delta)
        horizontal = abs(delta[0]) >= abs(delta[1])
        axis = int(horizontal)
        if abs(delta[axis]) > .65 * abs(delta[1 - axis]):
            continue
        middle = (start + end) / 2
        if horizontal:
            side = 0 if middle[1] < height / 2 else 2
        else:
            side = 3 if middle[0] < width / 2 else 1
        inward = np.array([-delta[1], delta[0]]) / length
        expected_sign = 1 if side in (0, 3) else -1
        inward *= expected_sign * np.sign(inward[axis])
        samples = np.linspace(start, end, 24)
        offset = max(3, short_side * .025) * inward
        change = np.median(_sample(lab, samples + offset) - _sample(lab, samples - offset), axis=0)
        contrast = np.linalg.norm(change)
        if contrast < 2:
            continue
        span = width if horizontal else height
        position = abs(middle[axis] / (height if horizontal else width) - .5) * 2
        rank = (.48 * min(length / span, 1) + .38 * min(contrast / 30, 1)
                + .09 * np.clip(change[0] / 16, -1, 1) + .12 * position)
        groups[side].append((rank, inward, inward @ middle))

    frame_normals = ((0, 1), (-1, 0), (0, -1), (1, 0))
    frame_positions = (0, 1 - width, 1 - height, 0)
    selected = []
    for group, normal, position in zip(groups, frame_normals, frame_positions):
        distinct = []
        for rank, inward, level in sorted(group, key=lambda line: line[0], reverse=True):
            if any(np.linalg.norm(inward - other) < .08 and abs(level - intercept) < short_side * .025
                   for _, other, intercept in distinct):
                continue
            distinct.append((rank, inward, level))
            if len(distinct) == 7:
                break
        distinct.append((.18, np.array(normal), position))
        selected.append(distinct)
    return selected


def _intersections(normals, levels):
    previous = np.roll(normals, 1, axis=-2)
    previous_level = np.roll(levels, 1, axis=-1)
    determinant = previous[..., 0] * normals[..., 1] - previous[..., 1] * normals[..., 0]
    determinant = np.where(np.abs(determinant) >= .05, determinant, np.nan)
    x = (previous_level * normals[..., 1] - levels * previous[..., 1]) / determinant
    y = (levels * previous[..., 0] - previous_level * normals[..., 0]) / determinant
    return np.stack((x, y), axis=-1)


def _line_quads(groups, bounds):
    combinations = list(product(*groups))
    normals = np.array([[line[1] for line in group] for group in combinations])
    levels = np.array([[line[2] for line in group] for group in combinations])
    quads = _intersections(normals, levels)
    margin = bounds * .08
    indexes = np.flatnonzero(np.all((quads >= -margin) & (quads <= bounds + margin), axis=(1, 2)))
    quads = np.clip(quads[indexes], 0, bounds).astype(np.float32)

    following = np.roll(quads, -1, axis=1)
    areas = (quads[..., 0] * following[..., 1] - quads[..., 1] * following[..., 0]).sum(axis=1)
    areas /= 2 * np.prod(bounds + 1)
    ranks = np.array([sum(line[0] for line in combinations[index]) / 4 for index in indexes])
    ranks += .28 * np.minimum(areas, .88)
    ranks[(areas < .20) | (areas > .995)] = -1
    for index in np.argsort(ranks)[-100:][::-1]:
        if ranks[index] < 0:
            break
        yield quads[index]


def _border_fit(quad, lab, distance, min_visible=3):
    if not cv2.isContourConvex(quad):
        return 0
    height, width = distance.shape
    sides = np.roll(quad, -1, axis=0) - quad
    lengths = np.linalg.norm(sides, axis=1)
    if lengths.min() < .20 * min(height, width):
        return 0
    directions = sides / lengths[:, None]
    normals = np.column_stack((-directions[:, 1], directions[:, 0]))
    points = quad[:, None] + sides[:, None] * np.linspace(.06, .94, 40)[None, :, None]
    offset = max(4, min(height, width) * .025) * normals[:, None]
    outside = points - offset
    visible = np.all((outside >= 0) & (outside <= [width - 1, height - 1]), axis=2)
    exposed = visible.mean(axis=1) >= .55
    if exposed.sum() < min_visible:
        return 0

    changes = _sample(lab, points + offset) - _sample(lab, outside)
    net = np.array([np.median(change[seen], axis=0) for change, seen in zip(changes[exposed], visible[exposed])])
    strength = np.linalg.norm(net, axis=1)
    close = _sample(distance, points) <= max(3, min(height, width) * .016)
    support = (close * visible).sum(axis=1)[exposed] / visible.sum(axis=1)[exposed]
    if strength.min() < 2.5 or support.min() < .28 or strength.mean() < 6 or support.mean() < .52:
        return 0
    area = cv2.contourArea(quad) / (width * height)
    return (.36 * support.mean() + .10 * support.min() + .20 * np.minimum(strength / 28, 1).mean()
            + .11 * np.clip(net[:, 0] / 20, -1, 1).mean() + .30 * min(area, .90)
            - .022 * (4 - exposed.sum()))


def _align_border(quad, lab, distance):
    """Fit each side within a narrow band around a contour proposal."""
    short_side = min(distance.shape)
    radius = short_side * .09
    offsets = np.linspace(-radius, radius, 13)
    start_shift, end_shift = (axis.ravel() for axis in np.meshgrid(offsets, offsets))
    fractions = np.linspace(.10, .90, 40)[None, :, None]
    bounds = np.array(distance.shape[::-1]) - 1
    normals, levels = [], []
    for start, end in zip(quad, np.roll(quad, -1, axis=0)):
        side = end - start
        inward = side[::-1] * [-1, 1] / np.linalg.norm(side)
        starts = start + start_shift[:, None] * inward
        ends = end + end_shift[:, None] * inward
        points = starts[:, None] + (ends - starts)[:, None] * fractions
        offset = max(3, short_side * .018) * inward
        inner = _sample(lab, points + offset)
        outer = _sample(lab, points - offset)
        shift = np.median(inner - outer, axis=1)
        strength = np.linalg.norm(shift, axis=1)
        drift = np.median(np.linalg.norm(_sample(lab, points + 2 * offset) - inner, axis=2), axis=1)
        gap = _sample(distance, points)
        coverage = np.mean(np.clip(1 - gap / max(3, short_side * .012), 0, 1), axis=1)
        score = (.48 * coverage + .32 * np.minimum(strength / 32, 1)
                 + .14 * np.clip(shift[:, 0] / 28, -1, 1) - .12 * np.minimum(drift / 16, 1)
                 - .07 * (np.abs(start_shift) + np.abs(end_shift)) / (2 * radius))
        outside = points - offset
        visible = np.all((outside >= 0) & (outside <= bounds), axis=2).mean(axis=1)
        # Limit inward moves so alignment cannot jump from the paper edge
        # to an internal ruling line and cut off a filled margin.
        too_far_inward = np.maximum(start_shift, end_shift) > short_side * .042
        score[(visible < .7) | too_far_inward] = -1
        original = len(score) // 2
        best = np.argmax(score)
        if score[original] < 0 or score[best] < max(.46, score[original] + .025):
            best = original
        fitted_side = ends[best] - starts[best]
        normal = fitted_side[::-1] * [-1, 1] / np.linalg.norm(fitted_side)
        normals.append(normal)
        levels.append(normal @ starts[best])

    fitted = _intersections(np.array(normals), np.array(levels))
    if not np.isfinite(fitted).all():
        return quad
    return np.clip(fitted, 0, bounds).astype(np.float32)


def _frame_extensions(quad, lab, bounds):
    """Extend one side only when the strip beyond it still looks like paper."""
    for side, (axis, border) in enumerate(((1, 0), (0, bounds[0]), (1, bounds[1]), (0, 0))):
        following = (side + 1) % 4
        points = np.linspace(quad[side], quad[following], 40)[4:-4]
        if np.max(np.abs(points[:, axis] - border)) > bounds[axis] * .23:
            continue
        strip = points.copy()
        strip[:, axis] += .77 * (border - points[:, axis])
        delta = quad[following] - quad[side]
        inward = delta[::-1] * [-1, 1] / np.linalg.norm(delta)
        inside = points + inward * min(bounds) * .035
        difference = np.linalg.norm(_sample(lab, inside) - _sample(lab, strip), axis=1)
        if np.percentile(difference, 75) > 25:
            continue
        extended = quad.copy()
        for vertex, neighbour in ((side, (side - 1) % 4), (following, (following + 1) % 4)):
            direction = quad[vertex] - quad[neighbour]
            if abs(direction[axis]) > 1:
                extended[vertex] += (border - quad[vertex, axis]) / direction[axis] * direction
        yield np.clip(extended, 0, bounds).astype(np.float32)


def _overlap(first, second):
    if not cv2.isContourConvex(second):
        return 0
    intersection, _ = cv2.intersectConvexConvex(first, second)
    return intersection / max(1, cv2.contourArea(first) + cv2.contourArea(second) - intersection)


def _ruled_frame(lab):
    """Recognize a close photo whose ruled paper already fills the frame."""
    height, width = lab.shape[:2]
    if min(height, width) < 80:
        return False
    surface = cv2.medianBlur(lab, 9)
    x, y = round(width * .10), round(height * .10)
    centre = np.median(surface[2*y:-2*y, 2*x:-2*x], axis=(0, 1))
    distance = np.linalg.norm(surface - centre, axis=2)
    inset_x, inset_y = round(width * .045), round(height * .045)
    strips = (distance[inset_y:2*inset_y, x:-x], distance[-2*inset_y:-inset_y, x:-x],
              distance[y:-y, inset_x:2*inset_x], distance[y:-y, -2*inset_x:-inset_x])
    rim = max(np.percentile(strip, 80) for strip in strips)
    if rim > 65:
        return False

    light = cv2.GaussianBlur(lab[:, :, 0], (3, 3), .75)
    edges = cv2.Canny(light, 12, 36, L2gradient=True)
    required = 12 if rim <= 24 else 18
    for edge in (edges, np.ascontiguousarray(edges.T)):
        rows, columns = edge.shape
        segments = cv2.HoughLinesP(edge, 1, np.pi / 360, max(15, round(columns * .22)),
                                   minLineLength=round(columns * .63),
                                   maxLineGap=max(6, round(columns * .08)))
        if segments is None:
            continue
        x1, y1, x2, y2 = segments.reshape(-1, 4).T
        dx, dy = x2 - x1, y2 - y1
        aligned = (dx != 0) & (np.abs(dy) <= np.abs(dx) * .15)
        levels = np.sort(y1[aligned] + (columns / 2 - x1[aligned]) * dy[aligned] / dx[aligned])
        if len(levels) < required:
            continue
        levels = levels[np.r_[True, np.diff(levels) > rows * .012]]
        spacing = np.diff(levels) / rows
        if len(levels) >= required and np.ptp(levels) >= rows * .72:
            if np.mean((spacing > .015) & (spacing < .12)) >= .78:
                return True
    return False


def _clipped_side(quad, bounds):
    close_to_start = quad <= bounds * .025
    close_to_end = quad >= bounds * .975
    sides = np.any((close_to_start & np.roll(close_to_start, -1, axis=0))
                   | (close_to_end & np.roll(close_to_end, -1, axis=0)), axis=1)
    return np.count_nonzero(sides) == 1


def _contains_prior(prior, quad):
    if not cv2.isContourConvex(quad):
        return False
    area = cv2.contourArea(prior)
    intersection, _ = cv2.intersectConvexConvex(prior, quad)
    return intersection >= .90 * area and cv2.contourArea(quad) >= 1.10 * area


def recover_boundary(image, corners=None, contour_score=0):
    """Return a supported replacement in input coordinates, or keep the caller’s proposal."""
    small, scales = resize_to_max_dimension(image, 600)
    height, width = small.shape[:2]
    if min(height, width) < 50:
        return None
    bounds = np.array([width - 1, height - 1])
    blurred = cv2.GaussianBlur(small, (0, 0), max(1, min(height, width) * .006))
    lab = cv2.cvtColor(blurred, cv2.COLOR_BGR2LAB)
    light, a, b = cv2.split(lab)
    edges = cv2.Canny(light, 8, 25, L2gradient=True)
    for channel in (a, b):
        edges |= cv2.Canny(channel, 7, 21, L2gradient=True)
    prior_fraction = cv2.contourArea(corners) / (image.shape[0] * image.shape[1]) if corners is not None else 0
    if prior_fraction < .78 and _ruled_frame(cv2.cvtColor(small, cv2.COLOR_BGR2LAB)):
        frame = np.array([[0, 0], [bounds[0], 0], bounds, [0, bounds[1]]], dtype=np.float32)
        return _boundary_result(frame, .85, edges, image.shape, scales)
    lab = lab.astype(np.float32)
    distance = cv2.distanceTransform(cv2.bitwise_not(edges), cv2.DIST_L2, 3)

    prior = None
    min_score = .83
    if corners is not None:
        prior = ((corners + .5) * np.array(scales) - .5).astype(np.float32)
        prior = np.clip(prior, 0, bounds).astype(np.float32)
        min_visible = 2 if contour_score < .73 else 3
        prior_fit = _border_fit(prior, lab, distance, min_visible)
        fitted = _align_border(prior, lab, distance)
        options = list(_frame_extensions(prior, lab, bounds))
        if contour_score < .73 or _overlap(prior, fitted) >= .92:
            options.append(fitted)
        best = max(options, key=lambda quad: _border_fit(quad, lab, distance, min_visible), default=prior)
        score = _border_fit(best, lab, distance, min_visible)
        if best is not prior and score >= max(.84, prior_fit + .05):
            return _boundary_result(best, score, edges, image.shape, scales)
        min_score = max(min_score, prior_fit + .07)

    if contour_score >= .87:
        return None

    groups = _line_groups(lab, edges)
    if groups is None:
        return None
    best = None
    best_rank = -1
    for quad in _line_quads(groups, bounds):
        area_fraction = cv2.contourArea(quad) / (width * height)
        expansion = (prior is not None and prior_fraction >= .60
                     and _clipped_side(quad, bounds) and _contains_prior(prior, quad))
        if prior is not None:
            overlap = _overlap(prior, quad)
            if contour_score >= .73 and not expansion:
                # A high-scoring contour can still land on an interior rule.
                # Replace it only with a supported expansion around the same page.
                area_ratio = cv2.contourArea(quad) / cv2.contourArea(prior)
                near_frame = np.any((quad <= bounds * .025) | (quad >= bounds * .975))
                if near_frame or overlap < .72 or not 1.10 <= area_ratio <= 1.38:
                    continue
            elif overlap < .45:
                continue
        score = _border_fit(quad, lab, distance)
        if not score and contour_score < .72 and area_fraction > .67:
            score = _border_fit(quad, lab, distance, min_visible=2) - .04
        if expansion and score >= .79:
            # A page side can coincide with the image frame. Favor retaining
            # the original writing area when the other sides support expansion.
            rank = score + .10
        else:
            rank = score
        if rank >= min_score and rank > best_rank:
            best_rank = rank
            best = quad
    if best is None:
        return None
    return _boundary_result(best, best_rank, edges, image.shape, scales)


def _boundary_result(corners, score, edges, shape, scales):
    width, height = shape[1::-1]
    points = np.clip((corners + .5) / np.array(scales) - .5, 0, [width - 1, height - 1])
    return dict(corners=points.astype(np.float32), score=float(min(score, 1)),
                edges=cv2.resize(edges, (width, height), interpolation=cv2.INTER_NEAREST))


def foreground_boundary(image, prior=None, confidence=0):
    """Fit a quadrilateral to a continuous sheet when straight edges break."""
    small, scale = resize_to_max_dimension(image, 288)
    height, width = small.shape[:2]
    short = min(height, width)
    if short < 48:
        return None
    if prior is not None and confidence >= .83:
        bounds = np.array(image.shape[1::-1]) - 1
        if not _clipped_side(prior, bounds):
            return None

    # Seed the foreground in the middle of the photo. Keep a narrow, known
    # background rim so the model has examples on both sides of the paper.
    seeds = np.full((height, width), cv2.GC_PR_BGD, np.uint8)
    seeds[height // 7:height - height // 7, width // 7:width - width // 7] = cv2.GC_PR_FGD
    seeds[height * 42 // 100:height * 58 // 100, width * 44 // 100:width * 56 // 100] = cv2.GC_FGD
    rim = max(2, short // 70)
    seeds[:rim] = seeds[-rim:] = seeds[:, :rim] = seeds[:, -rim:] = cv2.GC_BGD
    cv2.grabCut(small, seeds, None, np.zeros((1, 65), np.float64),
                np.zeros((1, 65), np.float64), 1, cv2.GC_INIT_WITH_MASK)
    mask = cv2.morphologyEx((seeds & 1) * 255, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    contour = max(contours, key=cv2.contourArea)
    area = cv2.contourArea(contour)
    if not .15 * height * width < area < .88 * height * width:
        return None
    hull = cv2.convexHull(contour)
    if area / cv2.contourArea(hull) < .84:
        return None
    perimeter = cv2.arcLength(hull, True)
    for tolerance in (.014, .021, .029, .04, .055):
        quad = cv2.approxPolyDP(hull, tolerance * perimeter, True).reshape(-1, 2)
        if len(quad) == 4:
            break
    else:
        return None
    if np.linalg.norm(np.roll(quad, -1, axis=0) - quad, axis=1).min() < .25 * short:
        return None

    paper = np.zeros_like(mask)
    cv2.drawContours(paper, [contour], -1, 255, cv2.FILLED)
    fitted = np.zeros_like(mask)
    cv2.fillConvexPoly(fitted, quad, 255)
    fit = np.count_nonzero(paper & fitted) / np.count_nonzero(paper | fitted)
    if fit < (.90 if prior is None else .86):
        return None
    if prior is None:
        band = np.ones((max(5, (short // 35) | 1),) * 2, np.uint8)
        outside = (cv2.dilate(paper, band) != 0) & (paper == 0)
        inside = cv2.erode(paper, band) != 0
        if not outside.any() or not inside.any():
            return None
        lab = cv2.cvtColor(small, cv2.COLOR_BGR2LAB)
        reference = np.median(lab[inside], axis=0)
        contrast = np.linalg.norm(lab[outside] - reference, axis=1)
        if np.median(contrast) < 14:
            return None
    if prior is not None:
        previous = ((prior + .5) * np.array(scale) - .5).astype(np.float32)
        previous_area = cv2.contourArea(previous)
        ratio = cv2.contourArea(quad) / previous_area
        if not .67 <= ratio <= 1.75 or np.linalg.norm(quad.mean(0) - previous.mean(0)) > .18 * short:
            return None
        old_mask = np.zeros_like(mask)
        cv2.fillConvexPoly(old_mask, np.rint(previous).astype(np.int32), 255)
        old_fit = np.count_nonzero(old_mask & paper) / np.count_nonzero(old_mask | paper)

        # A tight photograph may genuinely clip a page. Move an apparent
        # frame corner inward only if the discarded strip looks different
        # from the segmented paper.
        different_background = False
        bounds = np.array([width - 1, height - 1])
        if _clipped_side(previous, bounds) and ratio < .94:
            outside = (old_mask != 0) & (fitted == 0)
            if outside.any():
                lab = cv2.cvtColor(small, cv2.COLOR_BGR2LAB)
                paper_colour = np.median(lab[paper != 0], axis=0)
                difference = np.linalg.norm(lab[outside] - paper_colour, axis=1)
                different_background = np.mean(difference > 28) >= .64
        improvement = .07 if different_background else .12
        if fit < old_fit + improvement or (confidence >= .80 and not different_background):
            return None
    return _boundary_result(quad, fit, cv2.Canny(mask, 30, 90), image.shape, scale)


def recover_outer_surface(image, prior):
    """Expand a plausible inner crop when a larger paper surface surrounds it."""
    small, scale = resize_to_max_dimension(image, 420)
    height, width = small.shape[:2]
    short = min(height, width)
    if short < 50:
        return None

    scale = np.asarray(scale, dtype=np.float32)
    previous = ((prior + .5) * scale - .5).astype(np.float32)
    previous_area = cv2.contourArea(previous)
    image_area = height * width
    if not .19 * image_area <= previous_area < .66 * image_area:
        return None

    lab_image = cv2.cvtColor(cv2.GaussianBlur(small, (5, 5), 0), cv2.COLOR_BGR2LAB)
    light, a, b = cv2.split(lab_image)
    edges = cv2.Canny(light, 8, 25, L2gradient=True)
    for channel in (a, b):
        edges |= cv2.Canny(channel, 7, 21, L2gradient=True)
    edge_distance = cv2.distanceTransform(cv2.bitwise_not(edges), cv2.DIST_L2, 3)
    lab = lab_image.astype(np.float32)

    # Compare Lab to a paper sample from within the initial proposal.
    # Chroma is weighted more than lightness so shadows can stay connected.
    center = previous.mean(axis=0)
    center_x, center_y = np.rint(center).astype(int)
    radius = max(4, round(short * .055))
    patch = lab[max(0, center_y - radius):center_y + radius,
                max(0, center_x - radius):center_x + radius]
    reference = np.median(patch, axis=(0, 1))
    colour_distance = np.linalg.norm((lab - reference) * [.45, 1.25, 1.25], axis=2)
    close_size = max(5, round(short * .075) | 1)
    closing = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (close_size, close_size))
    opening = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    point = tuple(map(float, center))
    best = None
    best_rank = 0.0
    best_border = 0.0
    for threshold in (9, 14, 20, 28):
        mask = cv2.compare(colour_distance, threshold, cv2.CMP_LE)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, closing)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, opening)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:3]:
            if cv2.pointPolygonTest(contour, point, False) < 0:
                continue
            area = cv2.contourArea(contour)
            if not .12 * image_area < area < .96 * image_area:
                continue
            hull = cv2.convexHull(contour, clockwise=False)
            if area < .78 * cv2.contourArea(hull):
                continue

            paper = np.zeros_like(mask)
            cv2.drawContours(paper, [contour], -1, 255, cv2.FILLED)
            perimeter = cv2.arcLength(hull, True)
            for tolerance in (.012, .018, .028, .04, .055, .07):
                quad = cv2.approxPolyDP(hull, tolerance * perimeter, True).reshape(-1, 2)
                if len(quad) != 4:
                    continue
                fitted = quad.astype(np.float32)
                fitted_area = cv2.contourArea(fitted)
                if not 1.15 * previous_area <= fitted_area <= 2.5 * previous_area:
                    continue
                intersection, _ = cv2.intersectConvexConvex(previous, fitted)
                if intersection < .91 * previous_area:
                    continue
                border = _border_fit(fitted, lab, edge_distance, min_visible=2)
                if border < .70:
                    continue

                region = np.zeros_like(mask)
                cv2.fillConvexPoly(region, quad, 255)
                agreement = np.count_nonzero(paper & region) / np.count_nonzero(paper | region)
                if agreement < .95:
                    continue

                # With comparable surface support, keep the larger crop.
                rank = .26 * border + .30 * agreement + .44 * fitted_area / image_area
                if rank > best_rank:
                    best = fitted
                    best_border = border
                    best_rank = rank
    if best is None:
        return None
    return _boundary_result(best, best_border, edges, image.shape, scale)
