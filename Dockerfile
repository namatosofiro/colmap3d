FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# ── System deps + COLMAP binary ────────────────────────────────────────────────
RUN apt-get update && apt-get install -y \
    # COLMAP and its dependencies
    colmap \
    # Python
    python3 python3-pip python3-dev \
    # OpenCV
    libgl1-mesa-glx libglib2.0-0 \
    # Open3D
    libgomp1 \
    # Video processing
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Verify COLMAP is available
RUN colmap --help > /dev/null 2>&1 && echo "✓ COLMAP installed"

# ── Python deps ────────────────────────────────────────────────────────────────
WORKDIR /app
COPY requirements.txt .
RUN pip3 install --no-cache-dir -r requirements.txt

# ── App ────────────────────────────────────────────────────────────────────────
COPY . .

EXPOSE 7860

CMD ["python3", "app.py"]
