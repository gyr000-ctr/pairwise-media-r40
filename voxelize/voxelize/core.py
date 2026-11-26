"""三角形体素化核心实现（仅使用 Python 标准库）。

坐标约定
--------
体素 ``(i, j, k)`` 是世界坐标中的轴对齐立方体::

    [i*s, (i+1)*s] x [j*s, (j+1)*s] x [k*s, (k+1)*s]

网格原点固定在世界坐标原点，三条网格轴与世界坐标轴平行并等距。
候选索引范围直接由三角形包围盒给出::

    i in [floor(min_x/s), floor(max_x/s)]   （j、k 同理）

因此“坐标系与包围盒对齐”：包围盒的每个面都落在体素索引边界上，索引一旦
确定，体素盒子就唯一确定，与调用顺序、已写入的其他三角形无关。

相交判定
--------
对每个候选体素执行精确的三角形—立方体分离轴测试（SAT）。由于候选范围
已保证盒轴方向与三角形包围盒重叠，只需测试三角形所在平面法线与 9 条
“三角形边 x 盒轴”轴。判定为闭集相交：仅在一个 1e-12（相对尺度）容差内
接触也视为相交，保证与任何采用相同容差的三角形—体素相交测试一致。

为了速度，先按最贴近平面法线的轴把三维扫描拆成“外两层 + 内层”。固定外
两层索引后，每条分离轴都化为内层索引的线性不等式，因此合法的内层索引必
为连续区间：用整数除法区间求交直接得到闭合区间，无需逐格测试。

写入语义
--------
网格按体素索引累积，同一三角形重复写入不会产生重复体素（集合语义），
``rasterize`` 返回该三角形贡献的、按索引升序排列的体素列表。面积为 0 的
退化三角形（含三个点重合）不产生任何体素。
"""

import math
import numbers

# 相交判定使用的相对容差；题面要求与相交测试一致到 1e-12。
_REL_EPS = 1e-12


def _as_coord(value):
    """把单个坐标转换为有限浮点数，否则抛出 ValueError。"""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValueError("triangle coordinates must be real finite numbers")
    coord = float(value)
    if not math.isfinite(coord):
        raise ValueError("triangle coordinates must be real finite numbers")
    return coord


def _parse_triangle(tri):
    """校验并规范化三角形输入，返回 3 个 (x, y, z) 浮点元组。"""
    if tri is None or isinstance(tri, (str, bytes)):
        raise ValueError("triangle must be a sequence of 3 points")
    try:
        points = list(tri)
    except TypeError:
        raise ValueError("triangle must be a sequence of 3 points") from None
    if len(points) != 3:
        raise ValueError("triangle must contain exactly 3 points")

    parsed = []
    for point in points:
        if point is None or isinstance(point, (str, bytes)):
            raise ValueError("each point must be a sequence of 3 coordinates")
        try:
            coords = list(point)
        except TypeError:
            raise ValueError(
                "each point must be a sequence of 3 coordinates"
            ) from None
        if len(coords) != 3:
            raise ValueError("each point must contain exactly 3 coordinates")
        parsed.append(tuple(_as_coord(c) for c in coords))
    return parsed


def _build_axes(ax, ay, az, bx, by, bz, cx, cy, cz, size, eps):
    """构造 SAT 所需的分离轴，返回 ``(axes, normal)``。

    ``axes`` 的元素为 ``(kx, ky, kz, alpha, lo, hi)``。对体素 ``(i, j, k)``，
    把三角形顶点投影到该轴后与体素中心的投影差为::

        t = alpha + kx*i + ky*j + kz*k

    只有 ``lo <= t <= hi`` 对所有轴成立时，三角形与体素才可能相交。立方体
    三条轴方向的测试因候选范围已保证包围盒重叠而省略。

    三角形法线为零向量（退化三角形）时返回 ``None``。
    """
    e0x, e0y, e0z = bx - ax, by - ay, bz - az
    e1x, e1y, e1z = cx - bx, cy - by, cz - bz
    e2x, e2y, e2z = ax - cx, ay - cy, az - cz

    nx = e0y * e1z - e0z * e1y
    ny = e0z * e1x - e0x * e1z
    nz = e0x * e1y - e0y * e1x
    if nx == 0.0 and ny == 0.0 and nz == 0.0:
        return None

    half = 0.5 * size
    axes = []

    # 三角形所在平面法线：|n . (center - vertex)| <= 盒半径
    radius = half * (abs(nx) + abs(ny) + abs(nz))
    d0 = nx * ax + ny * ay + nz * az
    axes.append(
        (nx * size, ny * size, nz * size,
         0.5 * size * (nx + ny + nz),
         d0 - radius - eps, d0 + radius + eps)
    )

    # 9 条“三角形边 x 盒轴”轴
    for ex, ey, ez in (
        (e0x, e0y, e0z),
        (e1x, e1y, e1z),
        (e2x, e2y, e2z),
    ):
        for ux, uy, uz in ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)):
            sx = ey * uz - ez * uy
            sy = ez * ux - ex * uz
            sz = ex * uy - ey * ux
            if sx == 0.0 and sy == 0.0 and sz == 0.0:
                # 边与盒轴平行，该分离轴退化，永远不会分离。
                continue
            p0 = sx * ax + sy * ay + sz * az
            p1 = sx * bx + sy * by + sz * bz
            p2 = sx * cx + sy * cy + sz * cz
            radius = half * (abs(sx) + abs(sy) + abs(sz))
            axes.append(
                (sx * size, sy * size, sz * size,
                 0.5 * size * (sx + sy + sz),
                 min(p0, p1, p2) - radius - eps,
                 max(p0, p1, p2) + radius + eps)
            )
    return axes, (nx, ny, nz)


class Voxelize:
    """把三角形光栅化到与世界坐标轴对齐的规则体素网格。"""

    __slots__ = ("_size", "_voxels")

    def __init__(self, size):
        """构造体素尺寸为 ``size`` 的网格；尺寸非法时抛出 ValueError。"""
        if isinstance(size, bool) or not isinstance(size, numbers.Real):
            raise ValueError("voxel size must be a positive finite number")
        s = float(size)
        if not math.isfinite(s) or s <= 0.0:
            raise ValueError("voxel size must be a positive finite number")
        self._size = s
        self._voxels = set()

    @property
    def size(self):
        """体素边长。"""
        return self._size

    def rasterize(self, tri):
        """把单个三角形写入网格，返回它覆盖的体素索引列表。

        返回值为按 ``(i, j, k)`` 升序排列的整数三元组列表；同一三角形
        重复调用不会改变网格内容，也不会产生重复体素。
        """
        v0, v1, v2 = _parse_triangle(tri)
        ax, ay, az = v0
        bx, by, bz = v1
        cx, cy, cz = v2

        size = self._size
        scale = max(
            abs(ax), abs(ay), abs(az),
            abs(bx), abs(by), abs(bz),
            abs(cx), abs(cy), abs(cz),
            size,
        )
        eps = _REL_EPS * (1.0 + scale)

        built = _build_axes(ax, ay, az, bx, by, bz, cx, cy, cz, size, eps)
        if built is None:
            # 退化三角形（面积为零）：不覆盖任何体素。
            return []
        axes, normal = built

        bounds = []
        for lo_v, hi_v in (
            (min(ax, bx, cx), max(ax, bx, cx)),
            (min(ay, by, cy), max(ay, by, cy)),
            (min(az, bz, cz), max(az, bz, cz)),
        ):
            bounds.append((math.floor(lo_v / size), math.floor(hi_v / size)))
        (i0, i1), (j0, j1), (k0, k1) = bounds

        # 最贴近平面法线的轴作为内层扫描轴，其候选区间最紧。
        inner = max(range(3), key=lambda m: abs(normal[m]))
        a, b = [m for m in range(3) if m != inner]

        low = (i0, j0, k0)
        high = (i1, j1, k1)

        # 按“外两层系数 / 内层系数”拆分每条分离轴。
        const_axes = []
        var_axes = []
        for kx, ky, kz, alpha, lo, hi in axes:
            coef = (kx, ky, kz)
            entry = (coef[a], coef[b], coef[inner], alpha, lo, hi)
            if coef[inner] == 0.0:
                const_axes.append(entry)
            else:
                var_axes.append(entry)

        m_lo_bound = low[inner]
        m_hi_bound = high[inner]

        # 每条约束在固定两层索引后作用于内层索引 um：
        #   lo <= alpha + ca*ua + cb*ub + cm*um <= hi
        # 预先按 cm 的符号把整式取反，使循环内 cm 恒为正。
        sub_axes = []
        for ca, cb, cm, alpha, lo, hi in var_axes:
            if cm > 0.0:
                sub_axes.append((ca, cb, cm, alpha, lo, hi))
            else:
                # lo <= base + cm*um <= hi（cm < 0）等价于
                # -hi <= -base + (-cm)*um <= -lo。
                sub_axes.append((-ca, -cb, -cm, -alpha, -hi, -lo))

        out = []
        append = out.append
        idx = [0, 0, 0]
        ceil = math.ceil
        floor = math.floor
        for ua in range(low[a], high[a] + 1):
            for ub in range(low[b], high[b] + 1):
                ok = True
                for ca, cb, cm, alpha, lo, hi in const_axes:
                    t = alpha + ca * ua + cb * ub
                    if t < lo or t > hi:
                        ok = False
                        break
                if not ok:
                    continue

                # 候选区间：各约束解出的整数端点取交集。端点由除法浮点计算
                # 得到，误差不超过几个 ulp（相对 1e-16），只可能让“擦边”的
                # 体素被判为相交，它到三角形平面的真实距离远小于 1e-12 的
                # 相对容差，因此与相交测试仍然一致。
                # 退化到极小系数时商可能溢出，此时区间按包围盒饱和处理。
                m_lo = m_lo_bound
                m_hi = m_hi_bound
                for ca, cb, cm, alpha, lo, hi in sub_axes:
                    base = alpha + ca * ua + cb * ub
                    try:
                        q_lo = ceil((lo - base) / cm)
                    except OverflowError:
                        q_lo = m_hi_bound + 1
                    if q_lo > m_lo:
                        m_lo = q_lo
                    try:
                        q_hi = floor((hi - base) / cm)
                    except OverflowError:
                        q_hi = m_lo_bound - 1
                    if q_hi < m_hi:
                        m_hi = q_hi
                    if m_lo > m_hi:
                        ok = False
                        break
                if not ok:
                    continue

                idx[a] = ua
                idx[b] = ub
                for um in range(m_lo, m_hi + 1):
                    idx[inner] = um
                    append((idx[0], idx[1], idx[2]))

        out.sort()
        if out:
            self._voxels.update(out)
        return out

    def count(self):
        """当前网格中已占用的体素数量。"""
        return len(self._voxels)

    def voxels(self):
        """返回当前网格中全部已占用体素索引（升序列表）。"""
        return sorted(self._voxels)
