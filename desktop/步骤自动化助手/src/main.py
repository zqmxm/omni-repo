"""步骤自动化助手 — 程序入口（MVP）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ui import main

if __name__ == "__main__":
    main()
