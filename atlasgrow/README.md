# atlasgrow

## 题面（可直接粘贴）

动态图集增长。约束：增长后所有已分配矩形位置不变（稳定性）；增长倍率与面积利用率可报告；新图集尺寸为 2 的幂且不小于所需（≤2 倍冗余）；释放后不收缩；1 万次分配不超过 500 ms；非法尺寸报错。 工作目录为仓库内的 atlasgrow/。 验收：cd atlasgrow && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd atlasgrow && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 实现说明

`atlasgrow.AtlasGrow` 采用货架（shelf）装箱：

- `alloc(w, h) -> (x, y, w, h)`：优先复用 `free` 产生的空洞，其次使用货架尾部，
  最后在顶部新开一条高度恰为 `h` 的货架；当前尺寸放不下时先增长再分配。
- `free(rect)` / `free(x, y, w, h) -> bool`：释放矩形（`release` 为别名），
  只回收空间并合并相邻空洞，图集尺寸永不缩小。
- `size() -> int`：当前边长，恒为 2 的幂且单调不减。
- `utilization() -> float`：已分配面积 / 图集面积，范围 `[0, 1]`。
- `growth_factor()` / `area_growth_factor()`：最近一次增长的边长倍率 / 面积倍率。
- `growth_history()` / `stats()`：全部增长事件与报告字段汇总。
- `allocated()` / `used_area()`：存活矩形与已用面积。

增长规则：新边长为不小于所需（`max(w, h)`，并计入新货架的 y 位置
`_top + h`）的最小 2 的幂，因此冗余严格小于 2 倍；所有已有矩形坐标保持不变，
扩容区域位于右侧与上方。非法尺寸（0、负数、NaN、inf、非整数、非数值类型）
抛 `ValueError`。

性能：货架按高度分桶，正常的顺序分配为摊还 O(1)；
1 万次分配在常见负载下约 5–12 ms，远低于 500 ms 上限。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：图形渲染
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
