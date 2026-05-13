"""
COLMAP Structure from Motion pipeline.

Uses pycolmap (Python bindings) when available, falls back to subprocess CLI.
Pipeline: feature extraction → matching → sparse mapper → export cameras/points.

Sequential matcher is used for video input (faster, uses temporal order).
Exhaustive matcher is used for image sets (checks all pairs).
"""
from __future__ import annotations
import logging
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Generator

logger = logging.getLogger(__name__)


def _has_pycolmap() -> bool:
    try:
        import pycolmap  # noqa: F401
        return True
    except ImportError:
        return False


def _has_colmap_binary() -> bool:
    return shutil.which("colmap") is not None


def run_sfm(
    images_dir: str | Path,
    workspace_dir: str | Path,
    is_video: bool = False,
    use_gpu: bool = False,
) -> Generator[str, None, Path]:
    """
    Run the full COLMAP SfM pipeline.

    Args:
        images_dir: Directory with input images (JPEG/PNG)
        workspace_dir: Scratch workspace for COLMAP database + sparse model
        is_video: True → sequential_matcher; False → exhaustive_matcher
        use_gpu: Enable GPU for feature extraction + matching (faster)

    Yields:
        Status strings for progress log

    Returns:
        Path to sparse reconstruction directory (contains cameras.bin, images.bin, points3D.bin)
    """
    images_dir = Path(images_dir)
    workspace_dir = Path(workspace_dir)
    workspace_dir.mkdir(parents=True, exist_ok=True)

    db_path = workspace_dir / "database.db"
    sparse_dir = workspace_dir / "sparse"
    sparse_dir.mkdir(exist_ok=True)

    n_images = len(list(images_dir.glob("*.jpg")) + list(images_dir.glob("*.png")))
    yield f"📸 {n_images} imagens encontradas para reconstrução"

    if n_images < 3:
        raise ValueError(f"São necessárias pelo menos 3 imagens. Encontradas: {n_images}")

    matcher = "sequential_matcher" if is_video else "exhaustive_matcher"
    yield f"🔧 Matcher: {matcher} ({'vídeo — mais rápido' if is_video else 'imagens — todos os pares'})"

    if _has_pycolmap():
        yield "⚙️ Usando pycolmap (Python bindings)..."
        yield from _run_pycolmap(images_dir, db_path, sparse_dir, is_video, use_gpu)
    elif _has_colmap_binary():
        yield "⚙️ Usando COLMAP CLI..."
        yield from _run_colmap_cli(images_dir, db_path, sparse_dir, is_video, use_gpu)
    else:
        raise RuntimeError(
            "COLMAP não encontrado. Instala via Docker (recomendado) ou "
            "apt install colmap / conda install colmap"
        )

    # Find the best model (highest image count)
    model_dirs = sorted(sparse_dir.glob("*"), key=lambda p: p.name)
    if not model_dirs:
        raise RuntimeError(
            "COLMAP não conseguiu reconstruir nenhum modelo. "
            "Causas comuns: sobreposição insuficiente entre imagens, "
            "iluminação inconsistente, ou superfície sem textura."
        )

    best_model = model_dirs[0]
    n_pts = sum(1 for _ in (best_model / "points3D.txt").open()) if (best_model / "points3D.txt").exists() else "?"
    yield f"✓ Reconstrução completa: modelo em {best_model} ({n_pts} pontos)"
    return best_model


def _run_pycolmap(
    images_dir: Path,
    db_path: Path,
    sparse_dir: Path,
    is_video: bool,
    use_gpu: bool,
) -> Generator[str, None, None]:
    import pycolmap

    yield "  [1/3] Extracção de features..."
    pycolmap.extract_features(
        database_path=str(db_path),
        image_path=str(images_dir),
        sift_options={"use_gpu": use_gpu},
    )
    yield "  ✓ Features extraídas"

    yield "  [2/3] Matching de features..."
    if is_video:
        pycolmap.match_sequential(database_path=str(db_path), sift_options={"use_gpu": use_gpu})
    else:
        pycolmap.match_exhaustive(database_path=str(db_path), sift_options={"use_gpu": use_gpu})
    yield "  ✓ Matching concluído"

    yield "  [3/3] Reconstrução sparse (SfM)..."
    maps = pycolmap.incremental_mapping(
        database_path=str(db_path),
        image_path=str(images_dir),
        output_path=str(sparse_dir),
    )
    yield f"  ✓ SfM concluído: {len(maps)} modelo(s) encontrado(s)"

    # Convert binary model to text for easier reading
    if maps:
        model = maps[0]
        txt_dir = sparse_dir / "0"
        txt_dir.mkdir(exist_ok=True)
        model.write_text(str(txt_dir))


def _run_colmap_cli(
    images_dir: Path,
    db_path: Path,
    sparse_dir: Path,
    is_video: bool,
    use_gpu: bool,
) -> Generator[str, None, None]:
    """Fallback: call COLMAP binary via subprocess."""

    gpu_flag = "1" if use_gpu else "0"

    def run(cmd: list[str]) -> None:
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(f"COLMAP falhou:\n{result.stderr[-2000:]}")

    yield "  [1/3] Extracção de features..."
    run(["colmap", "feature_extractor",
         "--database_path", str(db_path),
         "--image_path", str(images_dir),
         "--ImageReader.single_camera", "1",
         "--SiftExtraction.use_gpu", gpu_flag])
    yield "  ✓ Features extraídas"

    yield "  [2/3] Matching..."
    matcher_cmd = "sequential_matcher" if is_video else "exhaustive_matcher"
    run(["colmap", matcher_cmd,
         "--database_path", str(db_path),
         "--SiftMatching.use_gpu", gpu_flag])
    yield "  ✓ Matching concluído"

    yield "  [3/3] Reconstrução sparse..."
    run(["colmap", "mapper",
         "--database_path", str(db_path),
         "--image_path", str(images_dir),
         "--output_path", str(sparse_dir)])
    yield "  ✓ SfM concluído"

    # Convert to text format
    model_dir = sparse_dir / "0"
    if model_dir.exists():
        run(["colmap", "model_converter",
             "--input_path", str(model_dir),
             "--output_path", str(model_dir),
             "--output_type", "TXT"])
