# planarreflect

## 题面（可直接粘贴）

平面反射与斜裁剪投影。约束：反射矩阵与手算一致（≤1e-12）且为对合（平方为单位阵，≤1e-12）；斜裁剪近平面矩阵必须使平面外几何被裁掉（裁剪后 w>0 判定可测）；反射后的绕序必须反转（法线方向校验）；10 万次变换不超过 300 ms；非法平面可区分报错。 工作目录为仓库内的 planarreflect/。 验收：cd planarreflect && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd planarreflect && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：图形渲染
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
