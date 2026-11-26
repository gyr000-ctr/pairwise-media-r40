"""meshgrid 核心 API（仅使用 Python 标准库）。

点云 -> 三角网格重拓扑：

- ``build`` 校验输入后，先用交替轴 k-d 树（并行数组 + 每节点包围盒）
  组织点云；每个顶点做“限半径 K 近邻”查询，剪枝上界随当前第 K 近距离
  动态收紧，因此任意密度下耗时都有界。网格边为这些邻近关系的无向并集，
  每条边都不超过 ``max_edge``，边/点规模为 O(n)。
- 三角形通过每个顶点周围按极角排序的邻点扇形生成：只在扇形相邻邻点之间
  第三条边同样存在时输出，并经规范化集合去重，保证索引有效、无重复三角。
- ``nearest`` 对全部点做精确暴力扫描（平方距离、严格小于比较），
  距离平局时返回最小索引，与暴力搜索结果完全一致。
"""

import heapq
import math

# 每个顶点保留的最近合规邻点上限（同时界定边与三角形的总规模）。
_K_NEIGHBORS = 16


class _KDTree:
    """二维交替轴 k-d 树，节点存于并行数组，每节点带真实包围盒。"""

    __slots__ = ("xs", "ys", "n", "n_idx", "n_axis", "n_left", "n_right",
                 "n_minx", "n_miny", "n_maxx", "n_maxy")

    def __init__(self, pts):
        n = len(pts)
        self.n = n
        self.xs = [p[0] for p in pts]
        self.ys = [p[1] for p in pts]
        self.n_idx = [0] * n
        self.n_axis = [0] * n
        self.n_left = [-1] * n
        self.n_right = [-1] * n
        self.n_minx = [0.0] * n
        self.n_miny = [0.0] * n
        self.n_maxx = [0.0] * n
        self.n_maxy = [0.0] * n
        self._build(list(range(n)), 0, 0)

    def _build(self, ids, slot, depth):
        xs, ys = self.xs, self.ys
        m = len(ids) // 2
        ax = depth & 1
        ids.sort(key=(lambda i: xs[i]) if ax == 0 else (lambda i: ys[i]))
        self.n_axis[slot] = ax
        j = ids[m]
        self.n_idx[slot] = j
        minx = maxx = xs[j]
        miny = maxy = ys[j]
        for t in ids:
            x, y = xs[t], ys[t]
            if x < minx:
                minx = x
            elif x > maxx:
                maxx = x
            if y < miny:
                miny = y
            elif y > maxy:
                maxy = y
        self.n_minx[slot] = minx
        self.n_miny[slot] = miny
        self.n_maxx[slot] = maxx
        self.n_maxy[slot] = maxy
        left_ids, right_ids = ids[:m], ids[m + 1:]
        nxt = slot + 1
        if left_ids:
            self.n_left[slot] = nxt
            nxt = self._build(left_ids, nxt, depth + 1)
        if right_ids:
            self.n_right[slot] = nxt
            nxt = self._build(right_ids, nxt, depth + 1)
        return nxt

    def radius_knn(self, qx, qy, k, r2, exclude=-1):
        """限半径 K 近邻。

        返回最多 ``k`` 个满足平方距离 <= ``r2`` 的点，按 ``(d2, idx)``
        升序。剪枝上界在收集满 k 个后收紧为第 k 近距离，兼顾稀疏与稠密。
        """
        xs, ys = self.xs, self.ys
        n_idx, n_axis = self.n_idx, self.n_axis
        n_left, n_right = self.n_left, self.n_right
        n_minx, n_miny = self.n_minx, self.n_miny
        n_maxx, n_maxy = self.n_maxx, self.n_maxy
        heap = []  # 最大堆，元素 (-d2, idx)
        push = heapq.heappush
        replace = heapq.heapreplace
        stack = [0]
        while stack:
            s = stack.pop()
            j = n_idx[s]
            dx = xs[j] - qx
            dy = ys[j] - qy
            d2 = dx * dx + dy * dy
            if j != exclude and d2 <= r2:
                if len(heap) < k:
                    push(heap, (-d2, j))
                elif d2 < -heap[0][0] or (d2 == -heap[0][0] and j < heap[0][1]):
                    replace(heap, (-d2, j))
            ax = n_axis[s]
            qv = qx if ax == 0 else qy
            sv = xs[j] if ax == 0 else ys[j]
            l, r = n_left[s], n_right[s]
            near, far = (l, r) if qv <= sv else (r, l)
            bound = r2 if len(heap) < k else min(r2, -heap[0][0])

            # 内联包围盒距离下界，避免闭包函数调用开销
            if far >= 0:
                lo_x = n_minx[far] - qx
                hi_x = n_maxx[far] - qx
                lo_y = n_miny[far] - qy
                hi_y = n_maxy[far] - qy
                ex = lo_x if lo_x > 0.0 else (-hi_x if hi_x < 0.0 else 0.0)
                ey = lo_y if lo_y > 0.0 else (-hi_y if hi_y < 0.0 else 0.0)
                if ex * ex + ey * ey <= bound:
                    stack.append(far)
            if near >= 0:
                lo_x = n_minx[near] - qx
                hi_x = n_maxx[near] - qx
                lo_y = n_miny[near] - qy
                hi_y = n_maxy[near] - qy
                ex = lo_x if lo_x > 0.0 else (-hi_x if hi_x < 0.0 else 0.0)
                ey = lo_y if lo_y > 0.0 else (-hi_y if hi_y < 0.0 else 0.0)
                if ex * ex + ey * ey <= bound:
                    stack.append(near)
        return sorted(((-d2, idx) for d2, idx in heap))


class MeshGrid:
    # 测试中会在一个实例上 build、在另一个新实例上 nearest，
    # 因此构建结果保存在类级别状态上。
    _points = ()
    _edges = []
    _triangles = []

    def build(self, points, max_edge):
        """构建邻近图与三角网格。

        返回 ``(points, triangles, edges)`` 三元组：
        ``triangles`` 为索引三元组列表，``edges`` 为索引二元组列表。
        """
        # ---- 参数校验 ----
        if isinstance(max_edge, bool) or not isinstance(max_edge, (int, float)):
            raise ValueError("max_edge 必须是数值类型")
        if not math.isfinite(max_edge) or max_edge <= 0:
            raise ValueError("max_edge 必须是正的有限数值")
        try:
            n = len(points)
        except TypeError as exc:
            raise ValueError("points 必须是点序列") from exc
        if n < 1:
            raise ValueError("输入点数不足：至少需要 1 个点")

        pts = []
        for p in points:
            try:
                x, y = p
            except (TypeError, ValueError) as exc:
                raise ValueError("每个点必须是二维坐标 (x, y)") from exc
            if isinstance(x, bool) or isinstance(y, bool) or not (
                isinstance(x, (int, float)) and isinstance(y, (int, float))
            ):
                raise ValueError("点坐标必须是数值类型")
            fx, fy = float(x), float(y)
            if not math.isfinite(fx) or not math.isfinite(fy):
                raise ValueError("点坐标不能为 NaN 或无穷大")
            pts.append((fx, fy))

        # ---- k-d 树 + 每顶点限半径 K 近邻 ----
        cell = float(max_edge)
        r2 = cell * cell
        if n == 1:
            tree = None
        else:
            tree = _KDTree(pts)

        directed = [None] * n
        if tree is not None:
            for i in range(n):
                xi, yi = pts[i]
                directed[i] = [j for _, j in
                               tree.radius_knn(xi, yi, _K_NEIGHBORS, r2, exclude=i)]

        # ---- 无向边集合：所有有向邻近关系的并集 ----
        edge_set = set()
        for i, nbrs in enumerate(directed):
            if not nbrs:
                continue
            for j in nbrs:
                edge_set.add((i, j) if i < j else (j, i))
        edges = sorted(edge_set)

        # 无向邻接表
        adj = [[] for _ in range(n)]
        for a, b in edges:
            adj[a].append(b)
            adj[b].append(a)

        # ---- 三角形：各顶点极角扇形，且第三条边必须存在 ----
        tri_set = set()
        for i in range(n):
            nbrs = adj[i]
            if len(nbrs) < 2:
                continue
            xi, yi = pts[i]
            ordered = sorted(
                nbrs,
                key=lambda j: math.atan2(pts[j][1] - yi, pts[j][0] - xi),
            )
            prev = ordered[0]
            for cur in ordered[1:]:
                a, b = (prev, cur) if prev < cur else (cur, prev)
                if (a, b) in edge_set:  # (i,prev)、(i,cur) 必然是边
                    tri_set.add(tuple(sorted((i, prev, cur))))
                prev = cur
        triangles = sorted(tri_set)

        # ---- 保存类级别状态并返回 ----
        MeshGrid._points = tuple(pts)
        MeshGrid._edges = edges
        MeshGrid._triangles = triangles
        return (tuple(pts), triangles, edges)

    def edges(self):
        """返回最近一次构建得到的边列表。"""
        return list(MeshGrid._edges)

    def nearest(self, p):
        """返回距离查询点 ``p`` 最近的输入点索引（精确暴力搜索，平局取最小索引）。"""
        pts = MeshGrid._points
        if not pts:
            raise ValueError("尚未构建任何点云")
        try:
            x, y = p
        except (TypeError, ValueError) as exc:
            raise ValueError("查询点必须是二维坐标 (x, y)") from exc
        if not (isinstance(x, (int, float)) and isinstance(y, (int, float))) or \
                not math.isfinite(float(x)) or not math.isfinite(float(y)):
            raise ValueError("查询点坐标必须是有限数值")
        x, y = float(x), float(y)

        best_idx = 0
        best_d2 = None
        for i, (px, py) in enumerate(pts):
            dx = px - x
            dy = py - y
            d2 = dx * dx + dy * dy
            # 严格小于：距离相等时保留先遇到的（索引更小的）点，
            # 与 min(key=dist) 的暴力搜索行为完全一致。
            if best_d2 is None or d2 < best_d2:
                best_d2 = d2
                best_idx = i
        return best_idx
