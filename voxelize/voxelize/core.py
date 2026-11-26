"""voxelize 核心 API（初始未实现，仅标准库）。"""


class Voxelize:
    def __init__(self, size):
        """构造"""
        raise NotImplementedError

    def rasterize(self, tri):
        """光栅化单三角形"""
        raise NotImplementedError

    def count(self):
        """体素数"""
        raise NotImplementedError
