# shadowblur

## 题面（可直接粘贴）

PCSS 软阴影。约束：半影宽度按遮挡距离线性估计（与解析式 ≤1e-9）；全遮挡/全受光端点精确（≤1e-12）；采样数可配且估计方差随采样数下降（单调）；深度偏移消除自阴影；1 万像素不超过 600 ms；非法参数报错。 工作目录为仓库内的 shadowblur/。 验收：cd shadowblur && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd shadowblur && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：图形渲染
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
