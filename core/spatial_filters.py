import cv2
import numpy as np


def _validate_kernel_size(kernel_size):
    if not isinstance(kernel_size, (int, np.integer)) or kernel_size <= 0 or kernel_size % 2 == 0:
        raise ValueError("kernel_size must be a positive odd integer")


def apply_spatial_filter(image, kernel, padding_mode="reflect"):
    """Apply a normalized/general kernel by correlation.

    The kernel is not flipped, so this educational implementation performs
    correlation. Padding is applied before the sliding-window accumulation.
    """
    array = np.asarray(image)
    kernel = np.asarray(kernel, dtype=np.float32)
    if array.ndim not in (2, 3) or array.size == 0:
        raise ValueError("Image must be a non-empty 2-D or 3-D array")
    if kernel.ndim != 2 or kernel.shape[0] != kernel.shape[1] or kernel.shape[0] % 2 == 0:
        raise ValueError("Kernel must be a square 2-D array with odd dimensions")
    if padding_mode not in ("constant", "edge", "reflect"):
        raise ValueError("padding_mode must be constant, edge, or reflect")
    radius = kernel.shape[0] // 2
    pad_mode = {"constant": "constant", "edge": "edge", "reflect": "reflect"}[padding_mode]
    pad_width = ((radius, radius), (radius, radius))
    if array.ndim == 3:
        pad_width += ((0, 0),)
    padded = np.pad(array.astype(np.float32), pad_width, mode=pad_mode)
    output = np.zeros_like(array, dtype=np.float32)
    for row in range(array.shape[0]):
        for col in range(array.shape[1]):
            window = padded[row:row + kernel.shape[0], col:col + kernel.shape[1]]
            output[row, col] = np.sum(window * kernel[..., None], axis=(0, 1)) if array.ndim == 3 else np.sum(window * kernel)
    return np.clip(np.rint(output), 0, 255).astype(array.dtype)


def mean_filter(image, kernel_size=3, padding_mode="reflect"):
    _validate_kernel_size(kernel_size)
    return apply_spatial_filter(image, np.full((kernel_size, kernel_size), 1 / kernel_size**2), padding_mode)


def generate_gaussian_kernel(kernel_size=3, sigma=1.0):
    _validate_kernel_size(kernel_size)
    if not isinstance(sigma, (int, float)) or sigma <= 0:
        raise ValueError("sigma must be positive")
    radius = kernel_size // 2
    coordinates = np.arange(-radius, radius + 1, dtype=np.float32)
    x, y = np.meshgrid(coordinates, coordinates)
    kernel = np.exp(-(x * x + y * y) / (2 * sigma * sigma))
    return kernel / kernel.sum()


def gaussian_filter(image, kernel_size=3, sigma=1.0, padding_mode="reflect"):
    return apply_spatial_filter(image, generate_gaussian_kernel(kernel_size, sigma), padding_mode)


def median_filter(image, kernel_size=3, padding_mode="reflect"):
    _validate_kernel_size(kernel_size)
    array = np.asarray(image)
    if array.ndim not in (2, 3) or array.size == 0:
        raise ValueError("Image must be a non-empty 2-D or 3-D array")
    radius = kernel_size // 2
    pad_width = ((radius, radius), (radius, radius))
    if array.ndim == 3:
        pad_width += ((0, 0),)
    padded = np.pad(array, pad_width, mode=padding_mode if padding_mode != "constant" else "constant")
    output = np.empty_like(array)
    for row in range(array.shape[0]):
        for col in range(array.shape[1]):
            window = padded[row:row + kernel_size, col:col + kernel_size]
            output[row, col] = np.median(window.reshape(-1, array.shape[2]), axis=0) if array.ndim == 3 else np.median(window)
    return output.astype(array.dtype)


def opencv_filter(image, method="gaussian", kernel_size=3, sigma=1.0):
    """Optimized uint8 backend using OpenCV BORDER_REFLECT padding.

    Unlike the educational backend's configurable NumPy padding, this
    backend consistently uses OpenCV reflection at borders. These helpers
    intentionally return display-oriented uint8 results; signed/floating
    filtering for Sobel or Laplacian responses belongs to Phase 2.
    """
    _validate_kernel_size(kernel_size)
    if method == "mean":
        return cv2.blur(image, (kernel_size, kernel_size), borderType=cv2.BORDER_REFLECT)
    if method == "gaussian":
        return cv2.GaussianBlur(image, (kernel_size, kernel_size), sigma, borderType=cv2.BORDER_REFLECT)
    if method == "median":
        return cv2.medianBlur(image, kernel_size)
    raise ValueError(f"Unsupported OpenCV filter method: {method}")
