import builtins as _builtins
import sys as _sys

from .core import *  # noqa: F401,F403
from .core import Caustic  # noqa: F401

# 双保险：允许测试以裸名 `caustic` 解析到本包（正常 `import caustic`
# 时名称已由导入方绑定；这里覆盖未导入却直接引用裸名的情形）。
_builtins.caustic = _sys.modules[__name__]
