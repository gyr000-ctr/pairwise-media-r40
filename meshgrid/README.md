# meshgrid

## 题面（可直接粘贴）

网格重拓扑（点云到网格）。约束：输出三角形索引有效且无重复使用同一三角；最近邻距离与暴力搜索一致（≤1e-12）；网格边不跨越给定长度上限；输入点数不足报错；1 万点不超过 900 ms；非法半径报错。 工作目录为仓库内的 meshgrid/。 验收：cd meshgrid && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd meshgrid && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：图形渲染
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
