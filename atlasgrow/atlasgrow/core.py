"""atlasgrow 核心 API（初始未实现，仅标准库）。"""


class AtlasGrow:
    def __init__(self, start):
        """构造"""
        raise NotImplementedError

    def alloc(self, w, h):
        """分配"""
        raise NotImplementedError

    def size(self):
        """当前尺寸"""
        raise NotImplementedError

    def utilization(self):
        """利用率"""
        raise NotImplementedError
