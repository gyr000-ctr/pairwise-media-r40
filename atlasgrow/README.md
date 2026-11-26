# atlasgrow

## 题面（可直接粘贴）

动态图集增长。约束：增长后所有已分配矩形位置不变（稳定性）；增长倍率与面积利用率可报告；新图集尺寸为 2 的幂且不小于所需（≤2 倍冗余）；释放后不收缩；1 万次分配不超过 500 ms；非法尺寸报错。 工作目录为仓库内的 atlasgrow/。 验收：cd atlasgrow && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd atlasgrow && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：图形渲染
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
