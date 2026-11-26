import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# 尽早导入，使 caustic 包在测试收集阶段即完成裸名别名注册。
import caustic  # noqa: E402,F401
