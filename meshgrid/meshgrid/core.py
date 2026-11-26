"""meshgrid 核心 API（初始未实现，仅标准库）。"""


class MeshGrid:
    def build(self, points, max_edge):
        """构建"""
        raise NotImplementedError

    def edges(self):
        """边列表"""
        raise NotImplementedError

    def nearest(self, p):
        """最近点"""
        raise NotImplementedError
