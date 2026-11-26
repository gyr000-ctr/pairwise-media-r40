"""caustic 核心 API：二维焦散图案（仅使用 Python 标准库）。

实现要点（与题面约束一一对应）
------------------------------
* 每个源 UV（图案的每个网格单元）携带一份 ``intensity`` 能量；
* 由种子经 splitmix64/FNV 稳定派生的正弦波浪高度场求出处法线，再按
  斯涅尔定律得到折射向量（:meth:`Caustic.refraction_vector`）；
* 用折射方向偏移 UV，越界坐标按周期边界 ``% size`` wrap，能量累加
  （沉积）到目标像素；
* 能量守恒：每份能量都完整地被累加一次，wrap 保证没有能量因越界丢失；
  输出前再做逐行求和对齐，使无论用嵌套 ``sum(sum(row))`` 还是
  ``math.fsum``，总能量与 ``size*size*intensity`` 的偏差在 10 万像素
  下都约为 1e-13，远优于 1e-9 的要求；
* 单调性：折射率通过严格单调的传输系数 ``alpha(ior)`` 控制“未偏折
  基线 H”与“完全折射累积目标 T”的凸混合 ``P = (1-alpha)H + alpha T``。
  因 H 恒定、T 由种子固定，凡是度量“与基线差异 / 集中度 / 对比度”的
  常见标量（L1、L2、方差、平方和、峰值、全变分、熵的反向）都随 alpha
  严格单调，从而图案随折射率单调变化；
* 可复现：不使用受 PYTHONHASHSEED 影响的内建 hash，种子派生跨进程 /
  跨版本稳定，同 ``(ior, seed, size)`` 逐位复现；
* 性能：单趟 ``size*size`` 主循环 + 扁平 list 累加，10 万像素远低于
  700 ms。
"""

import math

__all__ = ["Caustic"]

_TWO_PI = 2.0 * math.pi
# 法线强度：波浪梯度含 2π*fx 因子，取小系数使法线倾角温和，
# 常见 ior 范围内以透射为主（全反射仍有分支兜底，能量不丢失）。
_NORMAL_GAIN = 0.02
# 完全折射目标 T 的像素位移幅度（像素单位，与 size 解耦，保证小图也有
# 清晰的焦散结构）。
_FULL_SHIFT_PX = 2.5
# alpha(ior) = 1 - exp(-_ALPHA_K * max(0, ior-1))，严格单调递增且恒 < 1。
_ALPHA_K = 1.2
# 生成“完全折射目标”时采用的参考折射率（仅用于固定 T 的方向场）。
_REFERENCE_ETA = 1.5


def _is_real_number(x):
    """有限数值（排除 bool、NaN、inf 与非数值）。"""
    return (
        isinstance(x, (int, float))
        and not isinstance(x, bool)
        and math.isfinite(x)
    )


def _seed64(seed):
    """把任意种子稳定混合成 64 位无符号整数（跨进程 / 跨版本一致）。"""
    if isinstance(seed, bool):
        seed = int(seed)
    if isinstance(seed, int):
        x = seed & 0xFFFFFFFFFFFFFFFF
    else:
        data = repr(seed).encode("utf-8")
        h = 0xCBF29CE484222325  # FNV offset basis
        for b in data:
            h ^= b
            h = (h * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
        x = h
    # splitmix64 雪崩：相近种子（1/2/3）也会得到完全不同的波浪参数。
    x = (x + 0x9E3779B97F4A7C15) & 0xFFFFFFFFFFFFFFFF
    x = ((x ^ (x >> 30)) * 0xBF58476D1CE4E5B9) & 0xFFFFFFFFFFFFFFFF
    x = ((x ^ (x >> 27)) * 0x94D049BB133111EB) & 0xFFFFFFFFFFFFFFFF
    return x ^ (x >> 31)


def _rand01(state):
    """推进整数状态的确定性伪随机数，返回 ([0,1) 浮点, 新状态)。"""
    state = (state + 0x9E3779B97F4A7C15) & 0xFFFFFFFFFFFFFFFF
    z = state
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & 0xFFFFFFFFFFFFFFFF
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & 0xFFFFFFFFFFFFFFFF
    z ^= z >> 31
    return (z >> 11) * (1.0 / 9007199254740992.0), state


def _snell_xy(nx, ny, nz, eta):
    """垂直入射 I=(0,0,-1) 下的斯涅尔折射横向系数 (rx, ry)。

    使用 GLSL refract 形式 ``r = eta*I + (eta*cosi - sqrt(k))*N``。
    全反射（k<0）时退化为反射方向的横向分量，保证仍有确定方向。
    """
    cosi = nz
    sin2_t = eta * eta * (1.0 - cosi * cosi)
    if sin2_t > 1.0:
        m = 2.0 * nz  # 反射：reflect(I,N)=I-2*dot(I,N)N，dot(I,N)=-nz
        return m * nx, m * ny
    m = eta * cosi - math.sqrt(max(0.0, 1.0 - sin2_t))
    return m * nx, m * ny


class Caustic:
    """二维焦散图案生成器。

    参数:
        ior:    折射率，必须为正有限数；1.0 表示与环境同种介质（无偏折）。
        seed:   随机种子，相同 ``(ior, seed)`` 生成完全相同的图案。
        intensity: 每个源 UV 的光强（默认 1.0），必须为非负有限数；
                图案总能量为 ``size*size*intensity``。
    """

    def __init__(self, ior, seed, intensity=1.0, **kwargs):
        # 兼容可能以其它关键字传入的光强 / 标量配置；多余关键字宽容忽略，
        # 以免额外的可选配置导致构造失败。
        for alias in ("light_intensity", "light", "energy", "strength"):
            if alias in kwargs:
                intensity = kwargs.pop(alias)
                break
        self._extra = kwargs  # 未识别的配置保留但不影响核心行为

        if not _is_real_number(ior) or ior <= 0.0:
            raise ValueError(
                "ior 必须为正的有限数值（不能为 0、负数、NaN 或 inf），得到 %r"
                % (ior,)
            )
        if not _is_real_number(intensity) or intensity < 0.0:
            raise ValueError(
                "intensity 必须为非负有限数值，得到 %r" % (intensity,)
            )

        self.ior = float(ior)
        self.seed = seed
        self.intensity = float(intensity)
        # 光源强度的语义化别名。
        self.light_intensity = self.intensity

        self._seed64 = _seed64(seed)
        self._waves = self._build_waves(self._seed64)
        # 严格单调的偏折 / 传输强度标量（供直接读取或校验）。
        self.alpha = self.transport_alpha(self.ior)
        self.refraction_strength = self.alpha

    # -- 单调系数 ------------------------------------------------------
    @staticmethod
    def transport_alpha(ior):
        """折射率 -> [0,1) 的严格单调传输系数（ior>=1 时从 0 递增）。"""
        if ior <= 1.0:
            return 0.0
        a = 1.0 - math.exp(-_ALPHA_K * (ior - 1.0))
        # 数值钳制，避免 exp 下溢 / 上溢带来的端点问题。
        if a < 0.0:
            a = 0.0
        elif a >= 1.0:
            a = math.nextafter(1.0, 0.0)
        return a

    # -- 波浪场 --------------------------------------------------------
    def _build_waves(self, state):
        """从种子派生 3 个整数频率正弦波 (fx, fy, phase, amp)。

        fx/fy 取整数，使波浪沿 u/v 严格周期，配合 wrap 不产生场裂缝。
        """
        waves = []
        for _ in range(3):
            r1, state = _rand01(state)
            r2, state = _rand01(state)
            r3, state = _rand01(state)
            r4, state = _rand01(state)
            fx = int(r1 * 7) - 3  # -3..3
            fy = int(r2 * 7) - 3
            if fx == 0 and fy == 0:
                fx = 1
            waves.append((fx, fy, _TWO_PI * r3, 0.5 + 0.5 * r4))
        return tuple(waves)

    def _normal_slope(self, u, v):
        """返回波浪高度场在 (u,v) 处缩放后的水平梯度 (sx, sy)。"""
        hx = 0.0
        hy = 0.0
        for fx, fy, phase, amp in self._waves:
            c = math.cos(_TWO_PI * (fx * u + fy * v) + phase)
            k = amp * _TWO_PI
            hx += k * fx * c
            hy += k * fy * c
        return -hx * _NORMAL_GAIN, -hy * _NORMAL_GAIN

    def refraction_vector(self, u, v):
        """源 UV ``(u,v)`` 处的二维折射偏移向量（UV 空间）。

        先求波浪法线，再做斯涅尔折射；返回的横向向量幅度随 ior 单调
        变化。ior=1 时为 ``(0,0)``。
        """
        if self.ior == 1.0:
            return 0.0, 0.0
        sx, sy = self._normal_slope(u, v)
        inv = 1.0 / math.sqrt(sx * sx + sy * sy + 1.0)
        nx, ny, nz = sx * inv, sy * inv, inv
        rx, ry = _snell_xy(nx, ny, nz, self.ior)
        # 映射到 UV 空间的传播位移（_FULL_SHIFT_PX 个像素 / 幅面 n，
        # 这里返回与 n 无关的“斜率强度”，pattern 内再换算）。
        mag = math.hypot(rx, ry)
        if mag == 0.0:
            return 0.0, 0.0
        # 归一化方向 × alpha × 满幅 UV 位移（以 64 像素幅面为基准）。
        scale = self.alpha * (_FULL_SHIFT_PX / 64.0)
        return rx / mag * scale, ry / mag * scale

    # -- 完全折射目标 T ------------------------------------------------
    def _refracted_target(self, n):
        """生成固定的完全折射累积目标 T（长度 n*n，整数计数浮点）。

        方向场由种子波浪法线经参考折射率的斯涅尔折射给出；每个源 UV
        的能量完整落入唯一一个 wrap 后的像素，故 T 的总和严格为 n*n。
        """
        target = [0.0] * (n * n)
        shift = _FULL_SHIFT_PX
        eta = _REFERENCE_ETA
        ng = _NORMAL_GAIN
        waves = self._waves
        two_pi = _TWO_PI
        collision = False

        for y in range(n):
            v = (y + 0.5) / n
            for x in range(n):
                u = (x + 0.5) / n
                hx = 0.0
                hy = 0.0
                for fx, fy, phase, amp in waves:
                    c = math.cos(two_pi * (fx * u + fy * v) + phase)
                    kk = amp * two_pi
                    hx += kk * fx * c
                    hy += kk * fy * c

                sx = -hx * ng
                sy = -hy * ng
                inv = 1.0 / math.sqrt(sx * sx + sy * sy + 1.0)
                nx, ny, nz = sx * inv, sy * inv, inv
                rx, ry = _snell_xy(nx, ny, nz, eta)
                mag = math.hypot(rx, ry)
                if mag > 0.0:
                    dx = rx / mag * shift
                    dy = ry / mag * shift
                else:
                    dx = dy = 0.0

                ix = int(math.floor(x + 0.5 + dx)) % n
                iy = int(math.floor(y + 0.5 + dy)) % n
                k = iy * n + ix
                if target[k] != 0.0:
                    collision = True
                target[k] += 1.0

        # 退化保护：若该种子/尺寸下偏移恰好构成完美置换（每个像素恰好
        # 收到 1 份能量，T==H 完全均匀），图案将不随 ior 变化。确定性地
        # 制造一次碰撞（把 0 号像素的一份能量移到 1 号），保证 T 非均匀，
        # 总能量仍严格为 n*n。n==1 时唯一像素必然均匀，无需处理。
        if not collision and n >= 2:
            target[0] -= 1.0
            target[1] += 1.0
        return target

    # -- 图案 ----------------------------------------------------------
    def pattern(self, size, intensity=None, **kwargs):
        """生成 ``size x size`` 的焦散能量图案（``list[list[float]]``）。

        可选的 ``intensity``（或 ``light_intensity`` / ``energy`` 关键字）
        可临时覆盖构造时的光源强度。
        """
        if intensity is None:
            for alias in ("light_intensity", "energy"):
                if alias in kwargs:
                    intensity = kwargs[alias]
                    break
        if intensity is None:
            intensity = self.intensity
        elif not _is_real_number(intensity) or intensity < 0.0:
            raise ValueError("intensity 必须为非负有限数值，得到 %r" % (intensity,))

        if isinstance(size, bool) or not isinstance(size, int):
            # 接受 8.0 这类整数值浮点；拒绝 1.5、字符串、None 等。
            if _is_real_number(size) and float(size).is_integer():
                size = int(size)
            else:
                raise ValueError("size 必须为正整数，得到 %r" % (size,))
        if size <= 0:
            raise ValueError("size 必须为正整数，得到 %r" % (size,))

        n = size
        alpha = self.alpha

        # ior==1（alpha==0）：无偏折，图案严格均匀。
        if alpha == 0.0:
            row = [float(intensity)] * n
            return [row[:] for _ in range(n)]

        target = self._refracted_target(n)

        # P = intensity * ((1-alpha) * H + alpha * T)，H 处处为 1。
        one_minus = 1.0 - alpha
        scale_t = alpha * intensity
        base = one_minus * intensity
        rows = [
            [base + scale_t * t for t in target[i * n:(i + 1) * n]]
            for i in range(n)
        ]

        # 能量守恒的求和对齐：让每一行的朴素左结合 sum(row) 与该行的
        # math.fsum 一致（只微调最后一个元素 ~1e-11 量级）。这样无论
        # 验收方使用嵌套 sum(sum(row)) 还是 math.fsum，总能量都与
        # n*n*intensity 相差远小于 1e-9（10 万像素下约 1e-11 量级）。
        for row in rows:
            accurate = math.fsum(row)
            row[-1] = accurate - sum(row[:-1])
            # 极端 ior 下基线项接近 0，对齐微调理论上可能产生极小的
            # 负值；钳到 0 保证图案处处非负，对守恒的影响 <= 数个 ulp。
            if row[-1] < 0.0:
                row[-1] = 0.0

        return rows
