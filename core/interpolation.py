import cv2
import numpy as np


def _validate_target(width, height):
    if not isinstance(width, (int, np.integer)) or not isinstance(height, (int, np.integer)):
        raise TypeError("Target width and height must be integers")
    if width <= 0 or height <= 0:
        raise ValueError("Target width and height must be positive")


def resize_nearest_neighbor(image, new_width, new_height):
    """Resize using nearest-neighbour source-pixel sampling."""
    _validate_target(new_width, new_height)
    if image.ndim not in (2, 3) or image.size == 0:
        raise ValueError("Image must be a non-empty 2-D or 3-D array")
    height, width = image.shape[:2]
    y = np.minimum((np.arange(new_height) + 0.5) * height / new_height, height - 1).astype(int)
    x = np.minimum((np.arange(new_width) + 0.5) * width / new_width, width - 1).astype(int)
    return image[y[:, None], x[None, :]].copy()


def resize_bilinear(image, new_width, new_height):
    """Resize using bilinear interpolation and half-pixel source mapping.

    Source floor coordinates are calculated before clipping. Each neighboring
    coordinate is then clipped independently, which preserves border pixels
    for one-pixel-wide/high images and at both image boundaries.
    """
    _validate_target(new_width, new_height)
    if image.ndim not in (2, 3) or image.size == 0:
        raise ValueError("Image must be a non-empty 2-D or 3-D array")
    height, width = image.shape[:2]
    source = image.astype(np.float32)
    x = (np.arange(new_width) + 0.5) * width / new_width - 0.5
    y = (np.arange(new_height) + 0.5) * height / new_height - 0.5
    x_floor = np.floor(x).astype(int)
    y_floor = np.floor(y).astype(int)
    x0 = np.clip(x_floor, 0, width - 1)
    x1 = np.clip(x_floor + 1, 0, width - 1)
    y0 = np.clip(y_floor, 0, height - 1)
    y1 = np.clip(y_floor + 1, 0, height - 1)
    wx = (x - x_floor)[None, :]
    wy = (y - y_floor)[:, None]
    if image.ndim == 3:
        wx = wx[..., None]
        wy = wy[..., None]
    top = source[y0[:, None], x0[None, :]] * (1 - wx) + source[y0[:, None], x1[None, :]] * wx
    bottom = source[y1[:, None], x0[None, :]] * (1 - wx) + source[y1[:, None], x1[None, :]] * wx
    output = top * (1 - wy) + bottom * wy
    return np.clip(np.rint(output), 0, 255).astype(image.dtype)


def downsample_image(image, factor, *, anti_alias=True):
    if not isinstance(factor, (int, float)) or factor <= 0:
        raise ValueError("Downsampling factor must be positive")
    height, width = image.shape[:2]
    new_width = max(1, int(round(width / factor)))
    new_height = max(1, int(round(height / factor)))
    if anti_alias and factor > 1:
        return cv2.resize(image, (new_width, new_height), interpolation=cv2.INTER_AREA)
    return resize_nearest_neighbor(image, new_width, new_height)


def resize_to_max_dimension(image, max_dimension=1200, *, allow_upscale=False):
    if not isinstance(max_dimension, (int, np.integer)) or max_dimension <= 0:
        raise ValueError("max_dimension must be a positive integer")
    height, width = image.shape[:2]
    scale = max_dimension / max(height, width)
    if scale >= 1 and not allow_upscale:
        return image.copy(), (1.0, 1.0)
    new_width = max(1, round(width * scale))
    new_height = max(1, round(height * scale))
    resized = cv2.resize(image, (new_width, new_height), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
    return resized, (new_width / width, new_height / height)


def calculate_resize_scale(original_shape, resized_shape):
    return (resized_shape[1] / original_shape[1], resized_shape[0] / original_shape[0])


def map_resized_to_original(x, y, scale_x, scale_y, convention="corner"):
    """Map working coordinates to original coordinates.

    ``corner`` preserves the legacy geometric convention: ``original =
    working / scale``. ``pixel_center`` treats coordinates as pixel indices
    and uses ``(working + 0.5) / scale - 0.5``.
    """
    if scale_x <= 0 or scale_y <= 0:
        raise ValueError("Scale factors must be positive")
    if convention == "corner":
        return x / scale_x, y / scale_y
    if convention == "pixel_center":
        return (x + 0.5) / scale_x - 0.5, (y + 0.5) / scale_y - 0.5
    raise ValueError("convention must be corner or pixel_center")


def map_original_to_resized(x, y, scale_x, scale_y, convention="corner"):
    """Map original coordinates into working coordinates using the same convention."""
    if scale_x <= 0 or scale_y <= 0:
        raise ValueError("Scale factors must be positive")
    if convention == "corner":
        return x * scale_x, y * scale_y
    if convention == "pixel_center":
        return (x + 0.5) * scale_x - 0.5, (y + 0.5) * scale_y - 0.5
    raise ValueError("convention must be corner or pixel_center")


def resize_opencv(image, new_width, new_height, method="linear"):
    methods = {
        "nearest": cv2.INTER_NEAREST,
        "bilinear": cv2.INTER_LINEAR,
        "bicubic": cv2.INTER_CUBIC,
        "area": cv2.INTER_AREA,
    }
    if method not in methods:
        raise ValueError(f"Unsupported OpenCV interpolation method: {method}")
    _validate_target(new_width, new_height)
    return cv2.resize(image, (new_width, new_height), interpolation=methods[method])
