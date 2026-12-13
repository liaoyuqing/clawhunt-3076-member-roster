"""确保从仓库根目录导入 importers 与 scripts 包（pytest 在各平台一致）。"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
