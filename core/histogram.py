import numpy as np


def _gray_uint8(image):
    array = np.asarray(image)
    if array.ndim != 2 or array.size == 0:
        raise ValueError("Histogram input must be a non-empty grayscale image")
    if array.dtype != np.uint8:
        if np.any(array < 0) or np.any(array > 255):
            raise ValueError("Histogram intensities must be in the range 0..255")
        array = np.rint(array).astype(np.uint8)
    return array


def calculate_histogram(image):
    values = _gray_uint8(image)
    return np.bincount(values.ravel(), minlength=256).astype(np.int64)


def calculate_normalized_histogram(image):
    histogram = calculate_histogram(image).astype(np.float64)
    return histogram / image.size


def calculate_cdf(image):
    return np.cumsum(calculate_normalized_histogram(image))


def calculate_intensity_statistics(image):
    values = _gray_uint8(image).astype(np.float64)
    return {
        "mean": float(np.mean(values)),
        "standard_deviation": float(np.std(values)),
        "minimum": float(np.min(values)),
        "maximum": float(np.max(values)),
        "percentile_1": float(np.percentile(values, 1)),
        "percentile_99": float(np.percentile(values, 99)),
    }


def save_histogram_visualization(image, output_path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    gray = _gray_uint8(image)
    histogram = calculate_histogram(gray)
    normalized = calculate_normalized_histogram(gray)
    cdf = calculate_cdf(gray)
    figure, axes = plt.subplots(2, 2, figsize=(12, 8))
    axes[0, 0].imshow(gray, cmap="gray", vmin=0, vmax=255)
    axes[0, 0].set_title("Grayscale Image")
    axes[0, 1].plot(histogram)
    axes[0, 1].set_title("Intensity Histogram")
    axes[1, 0].plot(normalized)
    axes[1, 0].set_title("Normalized Histogram")
    axes[1, 1].plot(cdf)
    axes[1, 1].set_title("CDF")
    for axis in axes.flat:
        axis.set_xlim(0, 255) if axis is not axes[0, 0] else None
    axes[0, 0].axis("off")
    figure.tight_layout()
    figure.savefig(output_path, dpi=150)
    plt.close(figure)
    return output_path
