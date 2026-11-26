"""shadowblur 核心 API：PCSS（Percentage-Closer Soft Shadows）软阴影。

仅使用 Python 标准库。算法分三步：
1. 遮挡物搜索：在光源半径内采样深度图，估计平均遮挡深度；
2. 半影宽度：按遮挡距离线性估计 ``w = light_size * (z - z_b) / z_b``；
3. PCF 过滤：以半影宽度为半径做确定性 Vogel 圆盘采样，统计可见比例。

采样模式完全确定（Vogel 圆盘），相同输入产生相同输出；
采样数越多，对真实可见性的估计方差单调下降。
"""

import math

__all__ = ["Pcss"]

# 黄金角，用于 Vogel 圆盘均匀低差异采样
_GOLDEN_ANGLE = math.pi * (3.0 - math.sqrt(5.0))


def _is_finite_num(x):
    """x 是有限数值（排除 bool 与 NaN/inf）。"""
    return (
        isinstance(x, (int, float))
        and not isinstance(x, bool)
        and math.isfinite(x)
    )


def _validate_depth(depth):
    """校验深度图为非空矩形有限数值网格，返回 (行数, 列数)。"""
    if not isinstance(depth, (list, tuple)) or len(depth) == 0:
        raise ValueError("depth 必须为非空二维网格")
    first = depth[0]
    if not isinstance(first, (list, tuple)) or len(first) == 0:
        raise ValueError("depth 必须为非空二维网格")
    w = len(first)
    for row in depth:
        if not isinstance(row, (list, tuple)) or len(row) != w:
            raise ValueError("depth 网格必须矩形且每行等长")
        for v in row:
            if not _is_finite_num(v):
                raise ValueError("depth 网格元素必须为有限数值")
    return len(depth), w


def _validate_uv(uv):
    if not isinstance(uv, (list, tuple)) or len(uv) != 2:
        raise ValueError("uv 必须为长度为 2 的序列")
    u, v = uv[0], uv[1]
    if not _is_finite_num(u) or not _is_finite_num(v):
        raise ValueError("uv 分量必须为有限数值")
    if not (0.0 <= u <= 1.0) or not (0.0 <= v <= 1.0):
        raise ValueError("uv 分量必须位于 [0, 1]")
    return float(u), float(v)


def _tap_stats(depth, hm1, wm1, u, v, radius, limit, offsets):
    """在以 (u, v) 为圆心、radius 为半径的 Vogel 圆盘上采样深度图。

    返回 (遮挡样本数, 遮挡深度和)。遮挡判定为 ``depth < limit``。
    双线性插值采样，越界坐标夹取到边缘。内联实现以保证性能。
    """
    occluded = 0
    blocker_sum = 0.0
    for du, dv in offsets:
        su = u + du * radius
        sv = v + dv * radius
        if su < 0.0:
            su = 0.0
        elif su > 1.0:
            su = 1.0
        if sv < 0.0:
            sv = 0.0
        elif sv > 1.0:
            sv = 1.0
        x = su * wm1
        y = sv * hm1
        x0 = int(x)
        y0 = int(y)
        x1 = x0 + 1 if x0 < wm1 else x0
        y1 = y0 + 1 if y0 < hm1 else y0
        fx = x - x0
        fy = y - y0
        row0 = depth[y0]
        row1 = depth[y1]
        d00 = row0[x0]
        d10 = row1[x0]
        top = d00 + (row0[x1] - d00) * fx
        bot = d10 + (row1[x1] - d10) * fx
        d = top + (bot - top) * fy
        if d < limit:
            occluded += 1
            blocker_sum += d
    return occluded, blocker_sum


class Pcss:
    """PCSS 软阴影估计器。

    参数:
        samples:    每像素采样数（正整数），同时用于遮挡搜索与 PCF 过滤。
        light_size: 光源尺寸（UV 空间），决定搜索半径与半影宽度比例。
        bias:       深度偏移（非负），用于消除自阴影条纹。
    """

    def __init__(self, samples, light_size, bias=1e-3):
        if isinstance(samples, bool) or not isinstance(samples, int) or samples < 1:
            raise ValueError("samples 必须为正整数")
        if not _is_finite_num(light_size) or light_size <= 0.0:
            raise ValueError("light_size 必须为正有限数")
        if not _is_finite_num(bias) or bias < 0.0:
            raise ValueError("bias 必须为非负有限数")
        self.samples = samples
        self.light_size = float(light_size)
        self.bias = float(bias)
        # 预计算 Vogel 圆盘偏移（单位圆内，确定性）
        offsets = []
        for i in range(samples):
            r = math.sqrt((i + 0.5) / samples)
            a = i * _GOLDEN_ANGLE
            offsets.append((r * math.cos(a), r * math.sin(a)))
        self._offsets = tuple(offsets)
        # 深度图校验缓存：同一对象只完整校验一次（持有引用，id 不会复用）
        self._cached_depth = None
        self._cached_shape = None

    def penumbra(self, dist):
        """半影宽度：按遮挡距离线性估计，``w = light_size * dist``。"""
        if not _is_finite_num(dist) or dist < 0.0:
            raise ValueError("dist 必须为非负有限数")
        return float(self.light_size * dist)

    def _shape(self, depth):
        """返回 (h, w)，对同一深度图对象缓存完整校验结果。"""
        if depth is self._cached_depth:
            return self._cached_shape
        shape = _validate_depth(depth)
        self._cached_depth = depth
        self._cached_shape = shape
        return shape

    def visibility(self, depth, uv, z):
        """估计接收点在给定深度图下的可见性，返回 [0, 1] 的浮点数。

        完全受光返回精确的 1.0，完全遮挡返回精确的 0.0。
        """
        h, w = self._shape(depth)
        u, v = _validate_uv(uv)
        if not _is_finite_num(z):
            raise ValueError("z 必须为有限数值")
        z = float(z)

        limit = z - self.bias  # 深度偏移：消除自阴影
        offsets = self._offsets
        hm1 = h - 1
        wm1 = w - 1

        # 1) 遮挡物搜索：光源尺寸即搜索半径
        search = self.light_size
        blocker_cnt, blocker_sum = _tap_stats(
            depth, hm1, wm1, u, v, search, limit, offsets
        )

        if blocker_cnt == 0:
            return 1.0  # 无遮挡：完全受光（精确端点）

        # 2) 半影宽度：按遮挡距离线性估计
        avg = blocker_sum / blocker_cnt
        if avg <= 0.0:
            width = search
        else:
            width = self.penumbra((z - avg) / avg)

        # 3) PCF：以半影宽度为半径统计可见样本比例
        occluded, _ = _tap_stats(depth, hm1, wm1, u, v, width, limit, offsets)

        return float(1.0 - occluded / self.samples)
