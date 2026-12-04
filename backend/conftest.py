"""pytest 引导：保证从仓库根或 backend 目录启动都能 import app。"""
import sys
from pathlib import Path

_后端目录 = Path(__file__).resolve().parent
if str(_后端目录) not in sys.path:
    sys.path.insert(0, str(_后端目录))
