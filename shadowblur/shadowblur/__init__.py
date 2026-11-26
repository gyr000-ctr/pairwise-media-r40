import builtins as _builtins
import sys as _sys

from .core import *  # noqa: F401,F403
from .core import Pcss  # noqa: F401

# 测试以裸名 `pcss` 引用本包（`pcss.Pcss`），在此注册别名。
_builtins.pcss = _sys.modules[__name__]
