"""Reproducible spatial reconstruction and full-reference quality metrics."""

import math

import cv2
import numpy as np
from numpy.typing import NDArray

Image = NDArray[np.float32]
WEIGHTS = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)


def validate_image(image: Image) -> None:
    if image.ndim != 3 or image.shape[2] != 3 or min(image.shape[:2]) < 11:
        raise ValueError("Expected an RGB image of at least 11 x 11 pixels.")
    if image.dtype != np.float32 or not np.isfinite(image).all():
        raise ValueError("Expected finite float32 pixel values.")
    if image.min() < 0 or image.max() > 1:
        raise ValueError("Expected pixel values in [0, 1].")


def luma(image: Image) -> Image:
    return image @ WEIGHTS


def quantize(image: Image) -> NDArray[np.uint8]:
    return np.rint(np.clip(image, 0, 1) * 255).astype(np.uint8)


def reconstruct(
    low: Image, size: tuple[int, int], kind: str, amount: float = 0.5
) -> Image:
    """Reconstruct RGB in the encoded display domain; size is (width, height)."""
    if amount < 0 or not math.isfinite(amount):
        raise ValueError("Sharpening amount must be finite and nonnegative.")
    modes = {
        "bilinear": cv2.INTER_LINEAR,
        "bicubic": cv2.INTER_CUBIC,
        "lanczos4": cv2.INTER_LANCZOS4,
        "usm": cv2.INTER_CUBIC,
        "adaptive": cv2.INTER_CUBIC,
        "adaptive_no_clip": cv2.INTER_CUBIC,
    }
    if kind not in modes:
        raise ValueError(f"Unknown reconstruction method: {kind}")
    base = np.clip(cv2.resize(low, size, interpolation=modes[kind]), 0, 1)
    if kind in {"bilinear", "bicubic", "lanczos4"} or amount == 0:
        return base
    y = luma(base)
    blur = cv2.GaussianBlur(y, (5, 5), 1.0, borderType=cv2.BORDER_REFLECT_101)
    detail = y - blur
    if kind == "usm":
        target = y + amount * detail
    else:
        kernel = np.ones((3, 3), dtype=np.uint8)
        lo = cv2.erode(y, kernel, borderType=cv2.BORDER_REFLECT_101)
        hi = cv2.dilate(y, kernel, borderType=cv2.BORDER_REFLECT_101)
        gain = amount / (1.0 + 8.0 * (hi - lo))
        target = y + gain * detail
        if kind == "adaptive":
            target = np.clip(target, lo, hi)
    return np.clip(base + (target - y)[..., None], 0, 1)


def metrics(reference: Image, output: Image) -> dict[str, float]:
    validate_image(reference)
    validate_image(output)
    if reference.shape != output.shape:
        raise ValueError("Reference and output must have identical shapes.")
    difference = reference.astype(np.float64) - output.astype(np.float64)
    mse = float(np.mean(difference * difference))
    psnr = math.inf if mse == 0 else -10 * math.log10(mse)
    a = luma(reference).astype(np.float64)
    b = luma(output).astype(np.float64)

    def smooth(x: NDArray[np.float64]) -> NDArray[np.float64]:
        return cv2.GaussianBlur(x, (11, 11), 1.5)[5:-5, 5:-5]

    ma, mb = smooth(a), smooth(b)
    va = np.maximum(smooth(a * a) - ma * ma, 0)
    vb = np.maximum(smooth(b * b) - mb * mb, 0)
    covariance = smooth(a * b) - ma * mb
    c1, c2 = 0.01**2, 0.03**2
    ssim_map = ((2 * ma * mb + c1) * (2 * covariance + c2)) / (
        (ma * ma + mb * mb + c1) * (va + vb + c2)
    )
    gx = cv2.Sobel(a, cv2.CV_64F, 1, 0, ksize=3, scale=1 / 8)
    gy = cv2.Sobel(a, cv2.CV_64F, 0, 1, ksize=3, scale=1 / 8)
    edge_mask = np.hypot(gx, gy) > 0.10
    edge_mae = float(np.mean(np.abs(a[edge_mask] - b[edge_mask]))) if edge_mask.any() else math.nan
    return {"psnr_db": psnr, "ssim_y": float(ssim_map.mean()), "edge_mae": edge_mae}
