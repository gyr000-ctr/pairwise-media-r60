# froxelgrid

## 题面（可直接粘贴）

雾体积分块（froxel）索引。约束：屏幕分块与深度切片索引计算为双射（逆映射往返 ≤1e-12）；深度切片按对数分布且单调；每 froxel 的灯列表上限可配且溢出按优先级保留；1 万次索引查询不超过 300 ms；非法分辨率与非法切片数可区分报错。 工作目录为仓库内的 froxelgrid/。 验收：cd froxelgrid && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd froxelgrid && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：图形渲染
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
