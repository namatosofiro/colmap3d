"""
COLMAP 3D Reconstruction App
─────────────────────────────
Desktop app (runs locally at http://localhost:7860) for 3D reconstruction
from images or video using COLMAP (free, open source, no cloud needed).

Input:  folder of photos  OR  video file (.mp4 / .mov / .avi / .mkv)
Output: colored 3D point cloud (.ply) + interactive 3D viewer

Usage:
  python app.py          # or: docker-compose up
  → open http://localhost:7860
"""
import logging
import os
import shutil
import tempfile
from pathlib import Path
from typing import Generator

import gradio as gr

from pipeline.colmap_runner import run_sfm
from pipeline.pointcloud import sparse_to_ply
from pipeline.video import extract_frames

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────
# GPU detection
# ──────────────────────────────────────────────

def _detect_gpu() -> bool:
    try:
        import torch
        return torch.cuda.is_available()
    except ImportError:
        pass
    try:
        result = __import__("subprocess").run(["nvidia-smi"], capture_output=True)
        return result.returncode == 0
    except Exception:
        return False

HAS_GPU = _detect_gpu()
GPU_STATUS = "✅ GPU detectada — reconstrução dense disponível" if HAS_GPU else "⚠️ Sem GPU — apenas reconstrução sparse (igualmente válida)"

# ──────────────────────────────────────────────
# Core reconstruction pipeline
# ──────────────────────────────────────────────

def reconstruct_from_images(
    image_files: list,
    fps_ignored: float,
    blur_ignored: float,
    enable_dense: bool,
) -> Generator[tuple[str, str | None], None, None]:
    """Process a set of uploaded images."""
    if not image_files:
        yield "❌ Nenhuma imagem carregada.", None
        return

    workspace = tempfile.mkdtemp(prefix="colmap3d_")
    images_dir = Path(workspace) / "images"
    images_dir.mkdir()
    output_ply = Path(workspace) / "result.ply"

    try:
        # Copy uploaded images
        log = f"📂 {len(image_files)} imagens carregadas\n"
        yield log, None

        for f in image_files:
            src = Path(f.name)
            shutil.copy(src, images_dir / src.name)

        yield from _run_pipeline(
            images_dir, workspace, output_ply,
            is_video=False, enable_dense=enable_dense, log=log
        )
    except Exception as e:
        yield f"❌ Erro: {e}", None
    finally:
        pass  # keep workspace alive for viewer (Gradio handles temp files)


def reconstruct_from_video(
    video_file,
    fps: float,
    blur_threshold: float,
    enable_dense: bool,
) -> Generator[tuple[str, str | None], None, None]:
    """Process an uploaded video file."""
    if video_file is None:
        yield "❌ Nenhum vídeo carregado.", None
        return

    workspace = tempfile.mkdtemp(prefix="colmap3d_")
    images_dir = Path(workspace) / "images"
    images_dir.mkdir()
    output_ply = Path(workspace) / "result.ply"

    log = ""
    try:
        # Extract frames from video
        for msg in extract_frames(video_file.name, images_dir, fps=fps, blur_threshold=blur_threshold):
            log += msg + "\n"
            yield log, None

        yield from _run_pipeline(
            images_dir, workspace, output_ply,
            is_video=True, enable_dense=enable_dense, log=log
        )
    except Exception as e:
        yield f"{log}\n❌ Erro: {e}", None


def _run_pipeline(
    images_dir: Path,
    workspace: str,
    output_ply: Path,
    is_video: bool,
    enable_dense: bool,
    log: str,
) -> Generator[tuple[str, str | None], None, None]:
    """Shared SfM pipeline: feature extraction → matching → sparse → export."""
    workspace_dir = Path(workspace) / "colmap_ws"

    # SfM
    for msg in run_sfm(images_dir, workspace_dir, is_video=is_video, use_gpu=HAS_GPU):
        log += msg + "\n"
        yield log, None

    # Find model directory
    model_dir = workspace_dir / "sparse" / "0"
    if not model_dir.exists():
        raise RuntimeError("Modelo não encontrado após reconstrução.")

    # Export sparse PLY
    log += "\n🔵 A exportar point cloud...\n"
    yield log, None

    n_pts = sparse_to_ply(model_dir, output_ply)
    log += f"✅ Point cloud exportado: {n_pts:,} pontos → {output_ply.name}\n"
    yield log, None

    # Optional: dense reconstruction (GPU only, slow on CPU)
    if enable_dense and HAS_GPU:
        log += "\n🟠 Dense reconstruction (GPU)...\n"
        yield log, None
        try:
            dense_ply = _run_dense(images_dir, workspace_dir, model_dir)
            if dense_ply:
                output_ply = dense_ply
                log += f"✅ Dense point cloud gerado: {output_ply}\n"
        except Exception as e:
            log += f"⚠️ Dense falhou (a usar sparse): {e}\n"
        yield log, None
    elif enable_dense and not HAS_GPU:
        log += "⚠️ Dense requer GPU — a usar sparse (igualmente válido para a maioria dos casos)\n"
        yield log, None

    log += f"\n🎉 RECONSTRUÇÃO COMPLETA — abre o viewer 3D abaixo!"
    yield log, str(output_ply)


def _run_dense(images_dir: Path, workspace_dir: Path, sparse_model_dir: Path) -> Path | None:
    """Run COLMAP dense stereo + fusion (requires GPU)."""
    import subprocess
    dense_dir = workspace_dir / "dense"
    dense_dir.mkdir(exist_ok=True)
    fused_ply = dense_dir / "fused.ply"

    cmds = [
        ["colmap", "image_undistorter",
         "--image_path", str(images_dir),
         "--input_path", str(sparse_model_dir),
         "--output_path", str(dense_dir)],
        ["colmap", "patch_match_stereo",
         "--workspace_path", str(dense_dir),
         "--PatchMatchStereo.geom_consistency", "true"],
        ["colmap", "stereo_fusion",
         "--workspace_path", str(dense_dir),
         "--output_path", str(fused_ply)],
    ]
    for cmd in cmds:
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(result.stderr[-1000:])

    return fused_ply if fused_ply.exists() else None


# ──────────────────────────────────────────────
# Gradio UI
# ──────────────────────────────────────────────

def build_ui():
    with gr.Blocks(title="COLMAP 3D Scanner") as demo:
        gr.Markdown("""
# 🏔️ COLMAP 3D Reconstruction
**Reconstrução 3D fidedigna a partir de fotos ou vídeo — 100% local, sem cloud, sem custos.**

> COLMAP usa geometria e álgebra linear (não IA aproximada) para calcular a posição exacta de cada câmara
> e triangular pontos 3D. Resultado: escala real, precisão centimétrica.
        """)

        gr.Markdown(f"**GPU:** {GPU_STATUS}")

        with gr.Tabs():
            # ── Tab 1: Images ──────────────────────────
            with gr.Tab("📷 Imagens"):
                gr.Markdown("""
**Recomendações:** 20-200 fotos, sobreposição ≥60% entre fotos adjacentes,
boa iluminação uniforme, superfícies com textura.
                """)
                with gr.Row():
                    image_input = gr.File(
                        label="Arrastar fotos aqui (JPG/PNG)",
                        file_count="multiple",
                        file_types=["image"],
                    )
                with gr.Row():
                    dense_img = gr.Checkbox(label="Reconstrução Dense (GPU, lento)", value=False, visible=HAS_GPU)
                btn_images = gr.Button("🚀 Reconstruir 3D", variant="primary")

            # ── Tab 2: Video ───────────────────────────
            with gr.Tab("🎬 Vídeo"):
                gr.Markdown("""
**Recomendações:** vídeo estável, mover devagar e de forma contínua à volta do objeto,
boa iluminação. MP4, MOV, AVI, MKV suportados.
                """)
                video_input = gr.Video(label="Carregar vídeo")
                with gr.Row():
                    fps_slider = gr.Slider(
                        minimum=0.5, maximum=5.0, value=2.0, step=0.5,
                        label="Frames por segundo a extrair (2fps é ideal para COLMAP)"
                    )
                    blur_slider = gr.Slider(
                        minimum=10, maximum=300, value=80, step=10,
                        label="Filtro de desfoque (Laplacian variance — aumentar = mais restrito)"
                    )
                dense_vid = gr.Checkbox(label="Reconstrução Dense (GPU, lento)", value=False, visible=HAS_GPU)
                btn_video = gr.Button("🚀 Reconstruir 3D", variant="primary")

        # ── Outputs (shared) ────────────────────────────
        gr.Markdown("---")
        with gr.Row():
            with gr.Column(scale=1):
                progress_log = gr.Textbox(
                    label="📋 Log de progresso",
                    lines=15,
                    max_lines=30,
                    interactive=False,
                )
            with gr.Column(scale=2):
                model_viewer = gr.Model3D(
                    label="🔵 Point Cloud 3D (arrasta para rodar, scroll para zoom)",
                    clear_color=[0.05, 0.05, 0.1, 1.0],
                )

        download_btn = gr.File(label="⬇️ Download .ply")

        # ── Wire up ─────────────────────────────────────
        def update_outputs(log, ply_path):
            return log, ply_path, ply_path

        btn_images.click(
            fn=reconstruct_from_images,
            inputs=[image_input, fps_slider, blur_slider, dense_img],
            outputs=[progress_log, model_viewer],
        )

        btn_video.click(
            fn=reconstruct_from_video,
            inputs=[video_input, fps_slider, blur_slider, dense_vid],
            outputs=[progress_log, model_viewer],
        )

        gr.Markdown("""
---
**Dicas para melhor resultado:**
| ✅ Funciona bem | ❌ Evitar |
|---|---|
| Objeto com textura (grão, padrões) | Superfícies lisas brancas/espelhadas |
| Iluminação uniforme, sem sombras duras | Luz a mudar (exterior com nuvens) |
| 60-150 fotos, sobreposição ≥60% | Menos de 10 fotos |
| Mover a câmara, objeto fixo | Mover o objeto entre fotos |
        """)

    return demo


if __name__ == "__main__":
    demo = build_ui()
    demo.queue()
    demo.launch(
        server_name="0.0.0.0",
        server_port=7860,
        share=False,
        show_error=True,
        theme=gr.themes.Soft(),
    )
