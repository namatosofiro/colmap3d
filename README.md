# COLMAP 3D Reconstruction App

Reconstrução 3D fidedigna a partir de fotos ou vídeo. Corre localmente no PC — sem cloud, sem custos.

## O que é COLMAP

COLMAP usa **geometria pura** (Structure from Motion + Multi-View Stereo):
1. Detecta pontos de interesse em cada foto (SIFT)
2. Faz correspondências entre fotos
3. Resolve as posições exactas das câmaras por álgebra linear
4. Triangula pontos 3D com escala real e precisão centimétrica

**Resultado:** mais preciso do que depth estimation por IA, mas mais lento.

## Setup — Docker (recomendado, zero instalação)

```bash
# Instalar Docker/Podman (único pré-requisito)
docker-compose up --build
# → http://localhost:7860
```

Primeira build: ~5 minutos (instala COLMAP + deps).
Builds seguintes: segundos.

## Setup — Local (sem Docker)

```bash
# 1. Instalar COLMAP
sudo apt install colmap          # Ubuntu/Debian
brew install colmap              # macOS
# Windows: https://github.com/colmap/colmap/releases

# 2. Instalar Python deps
pip install -r requirements.txt

# 3. Arrancar
python app.py
# → http://localhost:7860
```

## Como usar

### Input: Imagens
1. Abrir tab **Imagens**
2. Arrastar 20-200 fotos (JPG/PNG) com sobreposição ≥60%
3. Clicar **Reconstruir 3D**
4. Aguardar (1-10 minutos conforme número de fotos)
5. Ver resultado no viewer 3D e descarregar .ply

### Input: Vídeo
1. Abrir tab **Vídeo**
2. Carregar vídeo (.mp4, .mov, .avi, .mkv)
3. Ajustar FPS de extracção (2fps recomendado)
4. Clicar **Reconstruir 3D**
5. O app extrai os frames automaticamente e reconstrói

## Dicas para melhor resultado

| ✅ Bom | ❌ Mau |
|--------|--------|
| Objeto com textura e padrões | Superfícies brancas lisas / espelhos |
| Iluminação uniforme, difusa | Sombras duras, luz a mudar |
| 60-150 fotos, sobreposição ≥60% | Menos de 10 fotos |
| Câmara move, objeto fixo | Objeto a mover entre fotos |
| Vídeo estável, movimento lento | Vídeo trémido ou rápido |

## Reconstrução Dense (GPU)

Se tens GPU NVIDIA, activa "Reconstrução Dense" para obter um modelo muito mais denso.
Requer descomentar as linhas GPU no `docker-compose.yml`.

## Estrutura

```
colmap3d/
├── app.py                    # Gradio UI (http://localhost:7860)
├── pipeline/
│   ├── video.py              # Extracção de frames com filtro desfoque
│   ├── colmap_runner.py      # SfM pipeline (pycolmap + subprocess fallback)
│   └── pointcloud.py         # Export Open3D → .ply
├── requirements.txt
├── Dockerfile                # Ubuntu 22.04 + COLMAP pré-instalado
└── docker-compose.yml
```

## Comparação com a app Android (Depth Anything)

| | COLMAP (esta app) | Android + Depth Anything |
|---|---|---|
| Precisão | Centimétrica (geométrica) | ±10-20cm (IA relativa) |
| Escala | Métrica real | Aproximada via ARCore |
| Velocidade | 2-15 minutos | ~90 segundos |
| Hardware | PC qualquer | Android com ARCore |
| Dense | Sim (com GPU) | Não |
