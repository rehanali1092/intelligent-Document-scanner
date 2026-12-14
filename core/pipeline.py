import time
from pathlib import Path

import cv2
import numpy as np

from core.histogram import calculate_histogram, calculate_intensity_statistics
from core.interpolation import resize_to_max_dimension
from core.preprocessing import grayscale_weighted
from core.spatial_filters import gaussian_filter, mean_filter, median_filter, opencv_filter
from utils.image_io import discover_images, get_image_info, load_image


def _validate_pipeline_image(image):
    if not isinstance(image, np.ndarray) or image.dtype != np.uint8:
        raise ValueError("Pipeline images must be uint8 NumPy arrays")
    if image.ndim == 2:
        return image.copy()
    if image.ndim == 3 and image.shape[2] == 3:
        return image.copy()
    raise ValueError("Pipeline images must be grayscale or BGR with three channels")


def preprocess_document(image, config=None):
    """Run Phase 1 preprocessing without document-boundary detection."""
    settings = {"max_dimension": 1200, "smoothing": "gaussian", "kernel_size": 3, "sigma": 1.0,
                "filter_backend": "numpy", "padding_mode": "reflect"}
    settings.update(config or {})
    original = load_image(image) if isinstance(image, (str, Path)) else _validate_pipeline_image(np.asarray(image))
    original = _validate_pipeline_image(original)
    if settings["filter_backend"] not in ("numpy", "opencv"):
        raise ValueError("filter_backend must be numpy or opencv")
    start = time.perf_counter()
    working, scales = resize_to_max_dimension(original, settings["max_dimension"])
    gray = grayscale_weighted(working)
    histogram = calculate_histogram(gray)
    statistics = calculate_intensity_statistics(gray)
    smoothing = settings["smoothing"]
    if smoothing == "none":
        smoothed = gray.copy()
    elif smoothing == "mean":
        smoothed = mean_filter(gray, settings["kernel_size"], settings["padding_mode"]) if settings["filter_backend"] == "numpy" else opencv_filter(gray, "mean", settings["kernel_size"])
    elif smoothing == "gaussian":
        smoothed = gaussian_filter(gray, settings["kernel_size"], settings["sigma"], settings["padding_mode"]) if settings["filter_backend"] == "numpy" else opencv_filter(gray, "gaussian", settings["kernel_size"], settings["sigma"])
    elif smoothing == "median":
        smoothed = median_filter(gray, settings["kernel_size"], settings["padding_mode"]) if settings["filter_backend"] == "numpy" else opencv_filter(gray, "median", settings["kernel_size"])
    else:
        raise ValueError("smoothing must be none, mean, gaussian, or median")
    return {"original": original, "working_colour": working, "grayscale": gray, "smoothed": smoothed,
            "original_metadata": get_image_info(original),
            "resize_scales": scales, "histogram": histogram, "intensity_statistics": statistics,
            "configuration": settings, "processing_seconds": time.perf_counter() - start}


def preprocess_paths(paths, config=None):
    results = []
    for path in paths:
        try:
            results.append({"path": Path(path), "result": preprocess_document(path, config), "error": None})
        except (OSError, ValueError) as error:
            results.append({"path": Path(path), "result": None, "error": str(error)})
    return results


def preprocess_folder(folder, config=None):
    return preprocess_paths(discover_images(folder), config)
