# instancebatch

## 题面（可直接粘贴）

实例化批处理与包围体剔除。约束：批量包围球按实例变换后半径更新（≤1e-9）；整批剔除判定与逐个实例剔除一致（保守：批剔除为假时必有实例可见，可测）；批大小受上限约束且溢出拆批；1 万实例不超过 400 ms；非法批大小可区分报错。 工作目录为仓库内的 instancebatch/。 验收：cd instancebatch && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd instancebatch && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：图形渲染
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
