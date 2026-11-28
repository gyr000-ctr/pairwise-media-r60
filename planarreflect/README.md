# planarreflect

## 题面（可直接粘贴）

平面反射与斜裁剪投影。约束：反射矩阵与手算一致（≤1e-12）且为对合（平方为单位阵，≤1e-12）；斜裁剪近平面矩阵必须使平面外几何被裁掉（裁剪后 w>0 判定可测）；反射后的绕序必须反转（法线方向校验）；10 万次变换不超过 300 ms；非法平面可区分报错。 工作目录为仓库内的 planarreflect/。 验收：cd planarreflect && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd planarreflect && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 实现说明

约定：矩阵为 4x4 行优先 `list[list[float]]`（`M[行][列]`），向量按列向量处理
（`v' = M @ (x, y, z, 1)`）；相机在原点朝 `-z`；平面为 `(a, b, c, d)`，
满足 `a*x + b*y + c*z + d = 0`，`>= 0` 一侧为“保留”侧；只给 3 元组表示过原点。

- `matrix(point, normal)`：`I - 2*n*n^T` 加平移 `2*(n·p)*n`，法线自动归一化。
  与手算矩阵逐项一致（≤1e-12），且 `M @ M == I`（≤1e-12）。
- `apply(point, normal, vector)`：闭式反射，3 元向量返回 3 元组、4 元返回 4 元。
  10 万次调用约 50 ms。
- `winding_reversed(point, normal, triangle)` / `apply_triangle(...)`：
  校验反射（行列式 -1）后三角形几何法线方向相对镜像原始法线发生翻转。
- `oblique(near, plane, far=None)`：把近裁剪面替换为 `plane` 的斜裁剪透视投影。
  平面点精确映射到 `z = -w`；保留侧 `z > -w` 且 `w > 0`；平面外 `z < -w`
  或 `w <= 0`，即被裁掉。`k` 按视锥内保留侧最深点恰好落在远裁剪面选取。
- `clip(...)` / `visible(...)`：裁剪空间坐标与内含 `w > 0` 的可见性判定。
- 非法参数统一抛 `InvalidPlaneError`（`ValueError` 子类），`code` 字段区分
  `NORMAL_DEGENERATE` / `NORMAL_NOT_FINITE` / `PLANE_SHAPE` / `PLANE_DEGENERATE` /
  `PLANE_NOT_FINITE` / `PLANE_OUTSIDE`（平面裁掉整个视锥或不与视锥相交）/
  `NEAR_RANGE` / `FAR_RANGE` 等。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：图形渲染
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
