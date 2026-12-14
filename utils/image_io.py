
from pathlib import Path
import cv2
import numpy as np


SUPPORTED_FORMATS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".bmp",
    ".tiff",
    ".tif",
    ".webp"
}


def _validate_image_path(image_path):
    """Validate an input path before attempting to decode it."""
    path = Path(image_path)

    if not path.is_file():
        raise FileNotFoundError(f"Image not found: {path}")

    if path.stat().st_size == 0:
        raise ValueError(f"Image file is empty: {path}")

    if path.suffix.lower() not in SUPPORTED_FORMATS:
        raise ValueError(f"Unsupported image format: {path.suffix or '<none>'}")

    return path


def validate_image_dimensions(image, *, min_width=1, min_height=1,
                              max_width=None, max_height=None):
    """Validate that an image has a non-empty, permitted spatial size."""
    if not isinstance(image, np.ndarray) or image.ndim not in (2, 3):
        raise ValueError("Image must be a 2-D grayscale or 3-D colour NumPy array")

    height, width = image.shape[:2]
    if width < min_width or height < min_height:
        raise ValueError(
            f"Image dimensions must be at least {min_width}x{min_height}; "
            f"received {width}x{height}"
        )
    if max_width is not None and width > max_width:
        raise ValueError(f"Image width {width} exceeds maximum {max_width}")
    if max_height is not None and height > max_height:
        raise ValueError(f"Image height {height} exceeds maximum {max_height}")

    return image


def load_image(image_path):
    """
    Load and validate an input document image.

    Returns:
        NumPy array containing the BGR image.
    """

    path = _validate_image_path(image_path)

    # Reading bytes and decoding them explicitly also handles Windows paths
    # containing Unicode characters more reliably than cv2.imread on some
    # OpenCV builds.
    encoded = np.fromfile(str(path), dtype=np.uint8)
    image = cv2.imdecode(encoded, cv2.IMREAD_COLOR)

    # Check whether decoding succeeded
    if image is None or image.size == 0:
        raise ValueError(f"Unable to decode image: {path}")

    validate_image_dimensions(image)

    return image


def discover_images(folder_path):
    """Return supported images in a folder in deterministic filename order."""
    folder = Path(folder_path)
    if not folder.exists():
        raise FileNotFoundError(f"Image folder not found: {folder}")
    if not folder.is_dir():
        raise NotADirectoryError(f"Expected an image folder: {folder}")

    return sorted(
        (path for path in folder.iterdir()
         if path.is_file() and path.suffix.lower() in SUPPORTED_FORMATS),
        key=lambda path: (path.name.casefold(), path.name),
    )


def save_image(image_path, image, *, source_path=None, overwrite=False):
    """Save an image safely, refusing accidental replacement by default."""
    path = Path(image_path)
    validate_image_dimensions(image)

    if path.suffix.lower() not in SUPPORTED_FORMATS:
        raise ValueError(f"Unsupported output image format: {path.suffix or '<none>'}")
    if source_path is not None and path.resolve() == Path(source_path).resolve():
        raise ValueError("Output path must not overwrite the original input image")
    if path.exists() and not overwrite:
        raise FileExistsError(f"Output already exists: {path}")

    path.parent.mkdir(parents=True, exist_ok=True)
    success, encoded = cv2.imencode(path.suffix.lower(), image)
    if not success:
        raise ValueError(f"Unable to encode image for output: {path}")
    encoded.tofile(str(path))
    return path


def get_image_info(image):
    """
    Extract image representation, intensity, and memory information.

    Spatial coordinates are conventionally expressed as (x, y), while
    NumPy indexes the array as image[y, x].
    """
    validate_image_dimensions(image)

    height, width = image.shape[:2]

    channels = (
        image.shape[2] if image.ndim == 3 else 1
    )

    bits_per_channel = image.dtype.itemsize * 8
    channels = image.shape[2] if image.ndim == 3 else 1
    intensity_min = float(np.min(image))
    intensity_max = float(np.max(image))

    return {
        "width": width,
        "height": height,
        "channels": channels,
        "shape": image.shape,
        "data_type": str(image.dtype),
        "total_pixels": height * width,
        "bits_per_channel": bits_per_channel,
        "bits_per_pixel": bits_per_channel * channels,
        "theoretical_intensity_range": (
            0, (2 ** bits_per_channel) - 1
        ),
        "minimum_intensity": intensity_min,
        "maximum_intensity": intensity_max,
        "mean_intensity": float(np.mean(image)),
        "standard_deviation": float(np.std(image)),
        "memory_bytes": image.nbytes
    }


def inspect_pixel(image, x, y):
    """Return the pixel at spatial coordinate (x, y).

    The public coordinate order is (x, y), but the implementation uses the
    NumPy indexing order [y, x]. A copy is returned so callers cannot mutate
    the source image through the result.
    """
    validate_image_dimensions(image)
    if not isinstance(x, (int, np.integer)) or not isinstance(y, (int, np.integer)):
        raise TypeError("Pixel coordinates x and y must be integers")

    height, width = image.shape[:2]
    if not (0 <= x < width and 0 <= y < height):
        raise IndexError(
            f"Pixel coordinate (x={x}, y={y}) is outside image bounds "
            f"0 <= x < {width}, 0 <= y < {height}"
        )
    return np.array(image[y, x], copy=True)
