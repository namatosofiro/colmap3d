"""
Convert COLMAP sparse reconstruction to a colored .ply point cloud.

COLMAP's points3D.txt format:
  POINT3D_ID X Y Z R G B ERROR TRACK[]
"""
from __future__ import annotations
import logging
from pathlib import Path

import numpy as np
import open3d as o3d

logger = logging.getLogger(__name__)


def sparse_to_ply(model_dir: str | Path, output_ply: str | Path) -> int:
    """
    Read COLMAP points3D.txt and write a colored .ply point cloud.

    Args:
        model_dir: COLMAP model directory (contains points3D.txt or points3D.bin)
        output_ply: Output .ply file path

    Returns:
        Number of 3D points written
    """
    model_dir = Path(model_dir)
    output_ply = Path(output_ply)

    # Try text format first, then binary via pycolmap
    txt_path = model_dir / "points3D.txt"
    bin_path = model_dir / "points3D.bin"

    if txt_path.exists():
        points, colors = _read_points3d_txt(txt_path)
    elif bin_path.exists():
        points, colors = _read_points3d_bin(bin_path)
    else:
        raise FileNotFoundError(f"No points3D.txt or points3D.bin in {model_dir}")

    if len(points) == 0:
        raise ValueError("Reconstruction has 0 3D points — try more/better images")

    pcd = o3d.geometry.PointCloud()
    pcd.points = o3d.utility.Vector3dVector(points)
    pcd.colors = o3d.utility.Vector3dVector(colors / 255.0)

    # Clean up noise
    pcd, _ = pcd.remove_statistical_outlier(nb_neighbors=20, std_ratio=2.0)

    output_ply.parent.mkdir(parents=True, exist_ok=True)
    o3d.io.write_point_cloud(str(output_ply), pcd)
    logger.info(f"PLY saved: {output_ply} ({len(pcd.points):,} points)")
    return len(pcd.points)


def _read_points3d_txt(path: Path) -> tuple[np.ndarray, np.ndarray]:
    points, colors = [], []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            # POINT3D_ID X Y Z R G B ERROR TRACK...
            x, y, z = float(parts[1]), float(parts[2]), float(parts[3])
            r, g, b = float(parts[4]), float(parts[5]), float(parts[6])
            points.append([x, y, z])
            colors.append([r, g, b])
    return np.array(points, dtype=np.float64), np.array(colors, dtype=np.float64)


def _read_points3d_bin(path: Path) -> tuple[np.ndarray, np.ndarray]:
    try:
        import pycolmap
        rec = pycolmap.Reconstruction()
        rec.read_binary(str(path.parent))
        pts = rec.points3D
        points = np.array([[p.xyz[0], p.xyz[1], p.xyz[2]] for p in pts.values()])
        colors = np.array([[p.color[0], p.color[1], p.color[2]] for p in pts.values()], dtype=np.float64)
        return points, colors
    except Exception as e:
        raise RuntimeError(f"Cannot read binary points3D: {e}. Try converting to text first.")


def dense_to_ply(fused_ply_path: str | Path, output_ply: str | Path) -> int:
    """
    Clean and re-export the dense fused point cloud from COLMAP stereo_fusion.
    Input is already a .ply from COLMAP, we just clean outliers.
    """
    pcd = o3d.io.read_point_cloud(str(fused_ply_path))
    pcd, _ = pcd.remove_statistical_outlier(nb_neighbors=30, std_ratio=1.5)
    o3d.io.write_point_cloud(str(output_ply), pcd)
    return len(pcd.points)
