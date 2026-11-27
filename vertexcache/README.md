# vertexcache

## 题面（可直接粘贴）

顶点缓存优化（Forsyth 排序 + 双策略模拟 + 精确上界）。约束：必须实现 Forsyth 式三角形评分排序，评分用的 last-use 权重表按缓存容量生成且权重和为常数（≤1e-12）；必须同时实现 FIFO 与 LRU 两种模拟器，同一索引序列下 LRU 命中数不少于 FIFO（可测）；容量不超过 4 时必须用精确状态搜索求出最优命中数作为上界，优化结果与该上界的差距 ≤10%；必须把优化后的索引重建为三角形带并输出带数，全部带的三角形并集与原始三角形集合完全一致（≤1e-12）；评分相同时按原始三角形序号稳定打破平局（确定性）；1 万三角形不超过 700 ms；非法容量与非法索引长度可区分报错。 工作目录为仓库内的 vertexcache/。 验收：cd vertexcache && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd vertexcache && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：图形渲染
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
