"""atlasgrow 核心 API：动态图集增长（货架式装箱，仅使用标准库）。

设计要点
--------
* 图集始终为正方形，边长 ``size`` 为 2 的幂。
* 采用"货架（shelf）"装箱：每个货架是一条固定高度、自左向右填充的横带。
  分配时优先复用 ``free`` 产生的空洞，其次使用货架尾部空间，最后新开货架；
  新货架堆叠在现有货架上方。
* 增长时只把边长扩大到"能容纳所需尺寸的最小 2 的幂"，
  已有矩形的坐标完全不变（稳定性）；扩容区域位于右侧与上方。
* 释放只回收空间，绝不缩小图集。
* 货架按高度分桶索引，顺序分配的典型复杂度为摊还 O(1)。
"""

import bisect
import math

__all__ = ["AtlasGrow"]


def _next_pow2(n):
    """不小于 n 的最小 2 的幂；n 为正整数。"""
    if n <= 1:
        return 1
    return 1 << (n - 1).bit_length()


def _dim(value, name):
    """校验尺寸参数为正整数，返回 int；否则抛 ValueError。

    整数值的浮点（如 ``8.0``）可接受；bool、NaN、inf、非整值浮点、
    非数值类型一律拒绝。
    """
    if isinstance(value, bool):
        raise ValueError("%s 必须为正整数，收到布尔值 %r" % (name, value))
    if isinstance(value, int):
        result = value
    elif isinstance(value, float):
        if not math.isfinite(value) or value != int(value):
            raise ValueError("%s 必须为有限的正整数，收到 %r" % (name, value))
        result = int(value)
    else:
        raise ValueError(
            "%s 必须为正整数，收到 %r (%s)" % (name, value, type(value).__name__)
        )
    if result <= 0:
        raise ValueError("%s 必须为正整数，收到 %r" % (name, value))
    return result


class _Shelf:
    """一条水平货架。

    ``index`` 为创建序号，``y``/``height`` 为纵坐标与高度；
    ``cursor`` 为最右侧已使用位置的 x 坐标；
    ``gaps`` 保存释放后产生的空洞 ``[x0, x1)``，按 x 升序且互不相邻；
    ``pos`` 为它在所属高度桶中的位置（只追加，故稳定）。
    """

    __slots__ = ("index", "y", "height", "cursor", "gaps", "pos", "bucket")

    def __init__(self, index, y, height, bucket):
        self.index = index
        self.y = y
        self.height = height
        self.cursor = 0
        self.gaps = []
        self.pos = 0
        self.bucket = bucket

    def best_room(self, size):
        """本货架单个连续可用区间的最大宽度。"""
        room = size - self.cursor
        for g0, g1 in self.gaps:
            if g1 - g0 > room:
                room = g1 - g0
        return room

    def fit_x(self, w, size):
        """若宽 ``w`` 的矩形能放入本货架，返回起始 x；否则返回 None。"""
        for g0, g1 in self.gaps:
            if g1 - g0 >= w:
                return g0
        if size - self.cursor >= w:
            return self.cursor
        return None

    def take_at(self, x, w):
        """占用 ``fit_x`` 返回的 x 处、宽 ``w`` 的空间。"""
        if x == self.cursor:
            self.cursor += w
            return
        gaps = self.gaps
        for i, (g0, g1) in enumerate(gaps):
            if g0 == x:
                if g1 - g0 == w:
                    del gaps[i]
                else:
                    gaps[i] = (x + w, g1)
                return
        raise AssertionError("货架空间状态不一致")

    def has_room(self, size):
        """在给定图集边长下是否仍存在任何可用空间（含空洞）。"""
        return self.cursor < size or bool(self.gaps)

    def release(self, x, w):
        """释放本货架上的水平区间 [x, x+w)；不移动任何其它矩形。"""
        end = x + w
        if end == self.cursor:
            # 紧邻尾部：直接回退指针，并与前置空洞合并。
            cursor = x
            gaps = self.gaps
            while gaps and gaps[-1][1] == cursor:
                cursor = gaps[-1][0]
                gaps.pop()
            self.cursor = cursor
            return

        new0, new1 = x, end
        out = []
        inserted = False
        for g0, g1 in self.gaps:
            if g1 < new0:
                out.append((g0, g1))
            elif g0 > new1:
                if not inserted:
                    out.append((new0, new1))
                    inserted = True
                out.append((g0, g1))
            else:
                new0 = min(new0, g0)
                new1 = max(new1, g1)
        if not inserted:
            out.append((new0, new1))
        self.gaps = out


class _Bucket:
    """同一高度的货架集合。

    ``start`` 为扫描起点（跳过已完全填满的货架）；
    ``max_room`` 是桶内最大可用宽度的上界，用于 O(1) 跳过整桶。
    """

    __slots__ = ("shelves", "start", "max_room")

    def __init__(self):
        self.shelves = []
        self.start = 0
        self.max_room = 0

    def add(self, shelf, size):
        shelf.pos = len(self.shelves)
        self.shelves.append(shelf)
        if size > self.max_room:
            self.max_room = size

    def note_freed(self, shelf, size):
        """释放后该货架重新可用：放宽扫描起点并刷新可用宽度上界。"""
        if shelf.pos < self.start:
            self.start = shelf.pos
        room = shelf.best_room(size)
        if room > self.max_room:
            self.max_room = room

    def reset(self, size):
        self.start = 0
        self.max_room = size

    def find(self, w, size):
        """返回 ``(shelf, x)`` 或 None。

        ``max_room`` 是桶内最大可用宽度的上界：若它已小于 w，可 O(1) 跳过
        整桶；若扫描后确认仍不足，则把它收紧为真实最大值。
        """
        if self.max_room < w:
            return None
        shelves = self.shelves
        start = self.start
        n = len(shelves)
        while start < n and not shelves[start].has_room(size):
            start += 1
        self.start = start
        true_max = 0
        for i in range(start, n):
            shelf = shelves[i]
            x = shelf.fit_x(w, size)
            if x is not None:
                return shelf, x
            room = shelf.best_room(size)
            if room > true_max:
                true_max = room
        if true_max >= w:
            # 理论上不会到达此处（fit_x 应已命中）；若到达，保守地不收紧上界。
            return None
        self.max_room = true_max
        return None


class AtlasGrow:
    """可增长的 2D 图集分配器。

    参数
    ----
    start : int
        初始边长（默认 64）。非 2 的幂时向上取整到最近的 2 的幂，
        以保证 ``size()`` 恒为 2 的幂；非正或非整数抛 ValueError。

    主要方法
    --------
    alloc(w, h) -> (x, y, w, h)
        分配矩形并返回其位置与尺寸（均为 int）。
    free(rect) / free(x, y, w, h) -> bool
        释放 ``alloc`` 返回的矩形；命中返回 True，否则 False。
    size() -> int
        当前边长，始终为 2 的幂且只增不减。
    utilization() -> float
        面积利用率 = 已分配面积 / 图集面积。
    growth_factor() -> float
        最近一次增长的倍率（新边长 / 旧边长）；从未增长为 1.0。
    area_growth_factor() -> float
        最近一次增长的面积倍率（growth_factor 的平方）。
    growth_history() -> tuple
        所有增长事件 ``(旧边长, 新边长)``。
    stats() -> dict
        尺寸、利用率、增长倍率等报告字段的汇总。
    """

    def __init__(self, start=64):
        requested = _dim(start, "start")
        self._initial_size = _next_pow2(requested)
        self._size = self._initial_size
        self._shelves = []        # 按创建顺序（y 递增）
        self._buckets = {}        # 高度 -> _Bucket
        self._heights = []        # 有货架的高度，升序
        self._top = 0             # 所有货架高度之和（= 下一个新货架的 y）
        self._live = {}           # (x, y, w, h) -> _Shelf
        self._used_area = 0
        self._last_growth = 1.0
        self._growth_history = []  # [(旧边长, 新边长), ...]

    # ------------------------------------------------------------------ 分配
    def alloc(self, w, h):
        """分配 ``w``×``h`` 的矩形，返回 ``(x, y, w, h)``。"""
        w = _dim(w, "w")
        h = _dim(h, "h")

        while True:
            size = self._size
            found = self._find(w, h, size)
            if found is not None:
                return self._commit(found[0], found[1], w, h)

            # 现有货架放不下：在顶部新开一条高度恰为 h 的货架。
            need_h = self._top + h
            if w <= size and need_h <= size:
                shelf = self._new_shelf(h)
                return self._commit(shelf, 0, w, h)

            # 图集不够大：扩大后重试。通常一次增长即可完成分配。
            self._grow(self._grow_plan(w, h))

    def _new_shelf(self, height):
        bucket = self._bucket_for(height)
        shelf = _Shelf(len(self._shelves), self._top, height, bucket)
        self._shelves.append(shelf)
        self._top += height
        bucket.add(shelf, self._size)
        return shelf

    def _commit(self, shelf, x, w, h):
        shelf.take_at(x, w)
        rect = (x, shelf.y, w, h)
        self._live[rect] = shelf
        self._used_area += w * h
        return rect

    def _find(self, w, h, size):
        """按高度从小到大寻找第一条能放下 w×h 的货架。"""
        heights = self._heights
        for idx in range(bisect.bisect_left(heights, h), len(heights)):
            found = self._buckets[heights[idx]].find(w, size)
            if found is not None:
                return found
        return None

    def _grow_plan(self, w, h):
        """计算目标边长（调用时已确认当前边长下放不下 w×h）。

        基本规则：不小于本次请求的最小的 2 的幂，即
        ``max(_next_pow2(w), _next_pow2(h))``，满足"所需 ≤ 新边长"。
        但若矩形必须落在现有货架之上的新货架，其 y 坐标为 ``self._top``，
        仅按矩形自身尺寸扩容可能仍不够高；此时把
        ``self._top + h`` 也纳入考虑，使一次增长后即可完成分配。
        两种情况取最大，仍为 2 的幂。
        """
        base = max(_next_pow2(w), _next_pow2(h))
        with_top = _next_pow2(self._top + h)
        target = max(base, with_top)
        return max(target, self._size * 2)

    def _bucket_for(self, height):
        bucket = self._buckets.get(height)
        if bucket is None:
            bucket = _Bucket()
            self._buckets[height] = bucket
            bisect.insort(self._heights, height)
        return bucket

    # ------------------------------------------------------------------ 释放
    def free(self, *args):
        """释放矩形。

        接受 ``free((x, y, w, h))``、``free([x, y, w, h])`` 或
        ``free(x, y, w, h)``。命中返回 True，否则返回 False。
        """
        if len(args) == 1:
            rect = args[0]
            if not isinstance(rect, (tuple, list)) or len(rect) != 4:
                raise ValueError("free 需要 (x, y, w, h) 形式的矩形")
            values = rect
        elif len(args) == 4:
            values = args
        else:
            raise ValueError("free 需要 1 个矩形或 4 个坐标/尺寸参数")

        x, y, w, h = values
        shelf = self._live.pop((x, y, w, h), None)
        if shelf is None:
            return False
        shelf.release(x, w)
        self._used_area -= w * h
        if self._used_area < 0:  # 防御性处理，理论上不可达
            self._used_area = 0
        shelf.bucket.note_freed(shelf, self._size)
        return True

    # free 的别名，便于与"释放"语义的调用方对接。
    release = free

    # ------------------------------------------------------------------ 增长
    def _grow(self, required):
        """扩容到不小于 required 的最小 2 的幂；已有矩形位置不变。"""
        old = self._size
        new = _next_pow2(required)
        if new <= old:  # 防御：任何情况下都必须真正变大
            new = old * 2
        self._size = new
        self._last_growth = new / old
        self._growth_history.append((old, new))
        # 变宽后所有货架的尾部空间都可能重新可用。
        for bucket in self._buckets.values():
            bucket.reset(new)

    # ------------------------------------------------------------------ 查询
    def size(self):
        """当前图集边长（2 的幂，只增不减）。"""
        return self._size

    def utilization(self):
        """面积利用率：已分配面积 / (size × size)，范围 [0, 1]。"""
        total = self._size * self._size
        if total <= 0:
            return 0.0
        value = self._used_area / total
        if value < 0.0:
            return 0.0
        if value > 1.0:
            return 1.0
        return float(value)

    def growth_factor(self):
        """最近一次增长的倍率（边长比：新边长 / 旧边长）；从未增长返回 1.0。

        由于图集为正方形，面积倍率为该值的平方，见 ``area_growth_factor``。
        """
        return float(self._last_growth)

    def area_growth_factor(self):
        """最近一次增长的面积倍率（新面积 / 旧面积）；从未增长返回 1.0。"""
        return float(self._last_growth * self._last_growth)

    def growth_history(self):
        """所有增长事件 ``(旧边长, 新边长)`` 的元组。"""
        return tuple(self._growth_history)

    def used_area(self):
        """已分配矩形总面积。"""
        return self._used_area

    def allocated(self):
        """当前仍存活的矩形列表（按坐标排序）。"""
        return sorted(self._live)

    def stats(self):
        """便于报告与断言的统计字典。"""
        return {
            "size": self._size,
            "initial_size": self._initial_size,
            "used_area": self._used_area,
            "utilization": self.utilization(),
            "growth_factor": self._last_growth,
            "area_growth_factor": self._last_growth * self._last_growth,
            "growth_history": tuple(self._growth_history),
            "allocated": len(self._live),
        }

    def __repr__(self):
        return "AtlasGrow(size=%d, utilization=%.4f, allocated=%d)" % (
            self._size,
            self.utilization(),
            len(self._live),
        )
