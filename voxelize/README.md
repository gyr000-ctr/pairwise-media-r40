# voxelize

## 题面（可直接粘贴）

三角形体素化。约束：体素化后与三角形—体素相交测试一致（≤1e-12）；坐标系与包围盒对齐；同一三角形重复写入幂等；空网格返回空；体素尺寸非法报错；1 万三角形不超过 800 ms。 工作目录为仓库内的 voxelize/。 验收：cd voxelize && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd voxelize && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：图形渲染
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
