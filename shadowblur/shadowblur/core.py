"""shadowblur 核心 API（初始未实现，仅标准库）。"""


class Pcss:
    def __init__(self, samples, light_size):
        """构造"""
        raise NotImplementedError

    def penumbra(self, dist):
        """半影宽度"""
        raise NotImplementedError

    def visibility(self, depth, uv, z):
        """可见性"""
        raise NotImplementedError
