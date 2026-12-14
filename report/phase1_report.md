# IntelliScan Phase 1 Report

## Scope

Phase 1 implements classical image acquisition, representation, grayscale conversion, sampling, interpolation, histogram analysis, spatial smoothing, reproducible experiments, and an integrated preprocessing pipeline. Document boundary detection and perspective correction are intentionally excluded.

## Implemented algorithms

- Safe BGR image loading and deterministic discovery for JPG, JPEG, PNG, BMP, TIFF, and WebP.
- Average and weighted grayscale conversion implemented with NumPy; OpenCV reference comparison.
- Nearest-neighbour and bilinear interpolation implemented with NumPy; OpenCV nearest, bilinear, bicubic, and area references.
- Area downsampling and aspect-ratio-preserving working-image resizing.
- Histogram, normalized histogram, CDF, intensity statistics, mean, Gaussian, and median filtering.
- Integrated configurable preprocessing pipeline with `none`, `mean`, `gaussian`, and `median` smoothing.

## Actual verification

At the end of Phase 1, all 62 automated tests passed. The sample image was processed successfully and its SHA-256 hash remained unchanged.

## Recommended provisional configuration

Use the original image for preservation, a maximum working dimension of 1200, weighted grayscale, and conservative Gaussian smoothing with a 3×3 kernel when noise type is unknown. In the controlled experiments, Gaussian noise performed best with Gaussian 5×5 (31.0937 dB PSNR, 0.7973 SSIM), while salt-and-pepper noise performed best with median 3×3 (38.1006 dB PSNR, 0.9644 SSIM). These metrics are provisional and must be reevaluated for boundary detection in Phase 2.

## Viva concepts

- Spatial pixels: `height × width`.
- Intensity levels: `2^k` for `k` bits per channel.
- Weighted grayscale: `0.299R + 0.587G + 0.114B`.
- Histogram frequency, normalized histogram, and cumulative distribution function.
- Correlation versus convolution and the effect of border padding.
- Sampling, aliasing, interpolation, and coordinate mapping.

## Limitations

Pipeline metadata uses `get_image_info`; uint8 grayscale/BGR validation is enforced. NumPy filters use configurable padding, while the optimized backend uses OpenCV `BORDER_REFLECT`. Signed or floating-point filtering for Sobel and Laplacian responses is reserved for Phase 2.

The educational sliding-window filters are slower than OpenCV equivalents. Coordinate mapping returns floating-point coordinates. For the current web workflow and features, see [project progress](../PROJECT_PROGRESS.md).
