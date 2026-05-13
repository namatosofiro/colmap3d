# colmap3d

**Reconstrução 3D a partir de fotos ou vídeo — 100% local, sem cloud, sem custos.**

Envolve o [COLMAP](https://colmap.github.io/) (ETH Zurich) numa interface web simples. Carregas fotos ou um vídeo, recebes um point cloud `.ply` colorido e um viewer 3D interactivo no browser.

```
Fotos / Vídeo  →  COLMAP SfM  →  Point Cloud 3D (.ply)  →  Viewer interactivo
```

---

## Porquê COLMAP e não depth estimation por IA

| | **colmap3d** (este projecto) | Depth Estimation (IA) |
|---|---|---|
| Método | Geometria pura (SfM + MVS) | Rede neuronal |
| Precisão | Centimétrica, escala métrica real | ±10–20 cm, escala relativa |
| Input mínimo | ~20 fotos com sobreposição | 1 foto |
| Velocidade | 2–15 minutos | Segundos |
| Dense (CPU) | Sparse apenas | Sim |
| Dense (GPU) | Sim, via patch match stereo | Sim |
| Custo | Gratuito, local | API paga ou GPU local |

**Quando usar este projecto:** precisas de escala real (arquitectura, construção, topografia, arqueologia), ou queres exportar para software CAD/BIM.

---

## Quickstart

### Docker (recomendado — zero instalação)

```bash
git clone https://github.com/namatosofiro/colmap3d
cd colmap3d
docker-compose up --build
```

Abre **http://localhost:7860**

> Primeira build: ~5 minutos (instala COLMAP + deps). Builds seguintes: segundos.

### Local (sem Docker)

```bash
# 1. Instalar COLMAP
sudo apt install colmap          # Ubuntu / Debian
brew install colmap              # macOS
# Windows: https://github.com/colmap/colmap/releases (binários pré-compilados)

# 2. Instalar dependências Python
pip install -r requirements.txt

# 3. Arrancar
python app.py
# → http://localhost:7860
```

---

## Como usar

### Input: Fotos

1. Abre o tab **📷 Imagens**
2. Arrasta 20–200 fotos (JPG ou PNG)
3. Clica **Reconstruir 3D**
4. Aguarda 2–15 minutos (depende do número de fotos e do hardware)
5. O point cloud aparece no viewer 3D — descarrega o `.ply`

### Input: Vídeo

1. Abre o tab **🎬 Vídeo**
2. Carrega um ficheiro `.mp4`, `.mov`, `.avi` ou `.mkv`
3. Ajusta o FPS de extracção (2 fps é o valor ideal para COLMAP)
4. Clica **Reconstruir 3D**
5. Os frames são extraídos automaticamente — frames desfocados são descartados

---

## Boas práticas para melhores resultados

| ✅ Fazer | ❌ Evitar |
|---|---|
| 60–150 fotos com sobreposição ≥ 60% entre adjacentes | Menos de 10 fotos |
| Iluminação uniforme e difusa | Sombras duras ou luz a mudar (exterior com nuvens) |
| Objeto com textura rica (pedra, madeira, tecido) | Superfícies lisas, brancas ou espelhadas |
| Câmara a mover-se, objeto fixo | Mover o objeto entre fotos |
| Percurso contínuo à volta do objeto | Fotos aleatórias sem padrão de cobertura |
| Vídeo estável, movimento lento e uniforme | Vídeo trémido ou panorâmicas rápidas |

---

## Pipeline técnico

```
Imagens
  │
  ├─ [1/3] Feature Extraction
  │        SIFT — detecta pontos de interesse em cada imagem
  │
  ├─ [2/3] Feature Matching
  │        Imagens:  exhaustive matcher (todos os pares)
  │        Vídeo:    sequential matcher (pares adjacentes, mais rápido)
  │
  ├─ [3/3] Sparse Reconstruction (SfM)
  │        Resolve posições de câmara por álgebra linear (bundle adjustment)
  │        Triangula pontos 3D com escala real
  │
  └─ Export
           Open3D → remoção de outliers → .ply colorido
```

**Dense reconstruction (GPU opcional):**
```
Sparse model
  → image_undistorter
  → patch_match_stereo   (requer NVIDIA GPU)
  → stereo_fusion
  → fused.ply            (10–100× mais pontos que sparse)
```

---

## GPU (Dense Reconstruction)

Por omissão, o pipeline corre em CPU e produz uma reconstrução **sparse** — suficiente para a maioria dos casos de uso.

Para activar reconstrução **dense** (muito mais densa, requer NVIDIA GPU):

```yaml
# docker-compose.yml — descomentar:
deploy:
  resources:
    reservations:
      devices:
        - driver: nvidia
          count: 1
          capabilities: [gpu]
```

Depois na interface, activa a checkbox **"Reconstrução Dense (GPU)"**.

---

## Estrutura do projecto

```
colmap3d/
├── app.py                      # Interface Gradio (http://localhost:7860)
├── pipeline/
│   ├── colmap_runner.py        # SfM pipeline — pycolmap bindings + fallback CLI
│   ├── pointcloud.py           # COLMAP points3D → .ply via Open3D
│   └── video.py                # Extracção de frames com filtro de desfoque (Laplacian)
├── requirements.txt
├── Dockerfile                  # Ubuntu 22.04 + COLMAP pré-instalado
└── docker-compose.yml
```

### Dependências principais

| Pacote | Versão mínima | Para quê |
|---|---|---|
| `gradio` | 4.44 | Interface web |
| `pycolmap` | 0.6.1 | Python bindings para COLMAP (SfM) |
| `opencv-python-headless` | 4.10 | Extracção de frames + filtro de desfoque |
| `open3d` | 0.18 | Leitura/escrita de point clouds `.ply` |
| `numpy` | 1.26 | Operações matriciais |

---

## Formatos de output

O ficheiro `.ply` exportado é compatível com:

- **MeshLab** — visualização e processamento avançado
- **CloudCompare** — medições, comparação de nuvens
- **Blender** — importação via Add-on "Import PLY"
- **AutoCAD / Revit** — via plugin de point cloud
- **QGIS** — para casos topográficos

---

## Troubleshooting

**"COLMAP não conseguiu reconstruir nenhum modelo"**
- Sobreposição insuficiente entre imagens (precisa de ≥ 60%)
- Superfícies sem textura (paredes brancas, vidro, água)
- Menos de 10 imagens utilizáveis

**"Poucos pontos no resultado"**
- Aumentar número de fotos
- Melhorar a iluminação
- Adicionar mais fotos de ângulos diferentes para zonas mal cobertas

**Build Docker demora muito**
- Normal na primeira vez (~5 min) — o COLMAP tem ~500 MB de dependências
- As builds seguintes usam cache e demoram segundos

**GPU não detectada**
- Verificar `nvidia-container-toolkit` instalado no host
- Confirmar que `docker run --gpus all nvidia/cuda:12.0-base nvidia-smi` funciona

---

## Casos de uso reais

- **Arquitectura e construção** — documentação de obra, as-built, alternativa a scanner LiDAR (€10 000+)
- **Arqueologia** — registo fotogramétrico de achados e escavações
- **Topografia** — modelação de terreno com drone ou câmara terrestre
- **Produto / e-commerce** — modelos 3D de objectos para visualização web
- **Forense** — registo 3D de cenas para documentação legal

---

## Licença

MIT — ver [LICENSE](LICENSE)

COLMAP é software de investigação da ETH Zurich, distribuído sob licença BSD.
