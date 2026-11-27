# softparticle

## 题面（可直接粘贴）

软粒子深度淡出。约束：粒子与场景深度差小于淡出距离时透明度线性下降（≤1e-12）；差为 0 时完全透明、超过淡出距离时完全不透明；两侧深度都必须用 min 判定避免穿插；淡出曲线可配（线性/平方）；100 万像素不超过 500 ms；非法淡出距离可区分报错。 工作目录为仓库内的 softparticle/。 验收：cd softparticle && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd softparticle && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：图形渲染
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
