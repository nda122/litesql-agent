#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$REPO_ROOT"

echo "============================================"
echo " LiteSQL-Agent Quickstart"
echo "============================================"

# ── 1. Conda environment ──────────────────────────
echo ""
echo ">>> Creating conda environment 'litesql' (Python 3.11)..."
conda create -y -n litesql python=3.11 2>/dev/null || true
eval "$(conda shell.bash hook)"
conda activate litesql

# ── 2. Python dependencies ────────────────────────
echo ""
echo ">>> Installing Python dependencies..."
pip install -r requirements.txt

# ── 3. Install gdown (Google Drive download helper) ─
echo ""
echo ">>> Installing gdown..."
pip install -q gdown

# ── 4. Download Spider dataset ────────────────────
echo ""
echo ">>> Downloading Spider dataset..."
SPIDER_DIR="$REPO_ROOT/spider_data"
mkdir -p "$SPIDER_DIR"
if [ ! -f "$SPIDER_DIR/spider_data/dev.json" ]; then
    gdown "1403EGqzIDoHMdQF4c9Bkyl7dZLZ5Wt6J" -O /tmp/spider.zip
    unzip -q /tmp/spider.zip -d "$SPIDER_DIR"
    echo "    Spider dataset extracted to: $SPIDER_DIR"
else
    echo "    Already exists: $SPIDER_DIR/spider_data"
fi

# ── 4. Done ───────────────────────────────────────
echo ""
echo "============================================"
echo " Setup complete!"
echo "============================================"
echo ""
echo "Activate and run:"
echo "  $ conda activate litesql"
echo "  $ python evaluate_spider.py --max-questions 50"
echo "============================================"
