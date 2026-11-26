# caustic

## 题面（可直接粘贴）

二维焦散图案。约束：按折射向量偏移 UV 并累加能量（守恒：总能量与光源强度一致 ≤1e-9）；图案随折射率单调变化；同种子可复现；越界 wrap；10 万像素不超过 700 ms；非法折射率报错。 工作目录为仓库内的 caustic/。 验收：cd caustic && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd caustic && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：图形渲染
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
