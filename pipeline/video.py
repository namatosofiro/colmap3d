"""
Video frame extractor for COLMAP input.

Extracts frames at a given FPS, skipping blurry frames (Laplacian variance).
For video reconstruction, sequential ordering matters — frames are saved with
zero-padded names so COLMAP sequential_matcher follows the correct order.
"""
from __future__ import annotations
import logging
from pathlib import Path
from typing import Generator

import cv2
import numpy as np

logger = logging.getLogger(__name__)


def _is_sharp(frame: np.ndarray, threshold: float) -> bool:
    """Returns True if frame is sharp enough (Laplacian variance above threshold)."""
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var()) >= threshold


def extract_frames(
    video_path: str | Path,
    output_dir: str | Path,
    fps: float = 2.0,
    blur_threshold: float = 80.0,
    max_frames: int = 200,
) -> Generator[str, None, int]:
    """
    Extract frames from video file.

    Args:
        video_path: Path to input video (.mp4, .mov, .avi, .mkv, ...)
        output_dir: Directory to write extracted JPEG frames
        fps: Frames per second to extract (default 2.0 — enough for COLMAP)
        blur_threshold: Laplacian variance below this = blurry, skip frame
        max_frames: Hard cap on extracted frames to avoid COLMAP overload

    Yields:
        Status strings for progress display

    Returns:
        Number of frames extracted
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise ValueError(f"Cannot open video: {video_path}")

    video_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    duration_s = total_frames / video_fps

    step = max(1, int(video_fps / fps))  # read every Nth frame
    expected = min(max_frames, int(total_frames / step))

    yield f"📹 Vídeo: {duration_s:.1f}s @ {video_fps:.0f}fps | a extrair ~{expected} frames a {fps}fps"

    extracted = 0
    skipped_blur = 0
    frame_idx = 0

    while extracted < max_frames:
        ret, frame = cap.read()
        if not ret:
            break

        if frame_idx % step == 0:
            if _is_sharp(frame, blur_threshold):
                out_path = output_dir / f"frame_{extracted:05d}.jpg"
                cv2.imwrite(str(out_path), frame, [cv2.IMWRITE_JPEG_QUALITY, 95])
                extracted += 1
                if extracted % 10 == 0:
                    yield f"  Frames extraídos: {extracted} (descartados por desfoque: {skipped_blur})"
            else:
                skipped_blur += 1

        frame_idx += 1

    cap.release()
    yield f"✓ Extracção completa: {extracted} frames guardados, {skipped_blur} descartados (desfoque)"
    return extracted
