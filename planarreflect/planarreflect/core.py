"""planarreflect：平面反射与斜裁剪投影（仅使用 Python 标准库）。

约定
----
* 所有矩阵为 4x4、**行优先**的 ``list[list[float]]``，即 ``M[行][列]``；
* 向量按**列向量**处理：``v' = M @ (x, y, z, 1)``；
* 视图空间相机位于原点、朝 ``-z`` 方向观察；
* 平面使用 ``(a, b, c, d)``，满足 ``a*x + b*y + c*z + d = 0``，
  半空间 ``a*x + b*y + c*z + d >= 0`` 为“保留”一侧；
  只给 3 元组时等价于过原点的平面（``d = 0``）。

非法参数统一抛出 :class:`InvalidPlaneError`（``ValueError`` 子类），
其 ``code`` 字段可区分“形状错误 / 非有限值 / 退化平面 / 参数越界”等原因。
"""

import math
import numbers

__all__ = ["InvalidPlaneError", "PlanarReflect"]

#: 对合校验（M @ M == I）使用的默认容差。
DEFAULT_TOL = 1e-12

#: 未显式给出远平面时，``far = near * DEFAULT_FAR_SCALE``。
DEFAULT_FAR_SCALE = 10000.0


class InvalidPlaneError(ValueError):
    """非法平面或非法变换参数。

    Parameters
    ----------
    code:
        稳定的错误码（例如 ``"PLANE_DEGENERATE"``），便于调用方区分原因。
    message:
        人类可读的说明。
    """

    def __init__(self, code, message):
        self.code = code
        super().__init__("[%s] %s" % (code, message))


# ---------------------------------------------------------------------------
# 参数校验
# ---------------------------------------------------------------------------

def _as_float(value, base, what):
    """把 ``value`` 转成有限浮点数，否则抛出带错误码的异常。

    ``base`` 是参数名（如 ``"NORMAL"``）；非实数报告 ``base + "_SHAPE"``，
    非有限值报告 ``base + "_NOT_FINITE"``。热路径走 ``type is float``
    分支：``x - x == 0.0`` 对 NaN 与 ±inf 均为假，比 ``math.isfinite``
    的 C 调用快得多。
    """
    suffix = base + "_NOT_FINITE"
    if type(value) is float:
        if value - value == 0.0:
            return value
        raise InvalidPlaneError(suffix, "%s must be finite" % what)
    if type(value) is int:
        try:
            return float(value)
        except OverflowError:
            raise InvalidPlaneError(suffix, "%s must be finite" % what)
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise InvalidPlaneError(base + "_SHAPE", "%s must be a real number" % what)
    result = float(value)
    if not math.isfinite(result):
        raise InvalidPlaneError(suffix, "%s must be finite" % what)
    return result


def _vec3(value, base, what):
    """校验并返回 3 元组浮点向量。"""
    suffix = base + "_NOT_FINITE"
    if type(value) is tuple and len(value) == 3:
        x, y, z = value
        if type(x) is float and type(y) is float and type(z) is float:
            if (x - x == 0.0) and (y - y == 0.0) and (z - z == 0.0):
                return value
            raise InvalidPlaneError(suffix, "%s must be finite" % what)
    if isinstance(value, (str, bytes)):
        raise InvalidPlaneError(
            base + "_SHAPE", "%s must be a sequence of 3 numbers" % what
        )
    try:
        if len(value) != 3:
            raise InvalidPlaneError(
                base + "_SHAPE", "%s must have exactly 3 components" % what
            )
    except TypeError:
        raise InvalidPlaneError(
            base + "_SHAPE", "%s must be a sequence of 3 numbers" % what
        )
    return tuple(_as_float(v, base, what) for v in value)


def _unit_normal(normal):
    """校验平面法线并返回单位法线 ``(nx, ny, nz)``。"""
    nx, ny, nz = _vec3(normal, "NORMAL", "plane normal")
    length = math.sqrt(nx * nx + ny * ny + nz * nz)
    if length == 0.0:
        raise InvalidPlaneError(
            "NORMAL_DEGENERATE", "plane normal must be non-zero"
        )
    if not math.isfinite(length):  # 理论上已被有限性检查拦截
        raise InvalidPlaneError("NORMAL_NOT_FINITE", "plane normal is not finite")
    inv = 1.0 / length
    return nx * inv, ny * inv, nz * inv


def _positive(value, base, what):
    """校验严格为正的有限标量。"""
    result = _as_float(value, base, what)
    if result <= 0.0:
        raise InvalidPlaneError(base + "_RANGE", "%s must be > 0" % what)
    return result


def _plane_coefficients(plane):
    """把平面解析为单位法线的 ``(a, b, c, d)``。

    接受 3 元组（过原点的法线）或 4 元组（``ax+by+cz+d=0``）。
    返回值的法线部分已归一化，``d`` 同比缩放，保持平面不变。
    """
    if isinstance(plane, (str, bytes)):
        raise InvalidPlaneError(
            "PLANE_SHAPE", "plane must be a sequence of 3 or 4 numbers"
        )
    try:
        size = len(plane)
    except TypeError:
        raise InvalidPlaneError(
            "PLANE_SHAPE", "plane must be a sequence of 3 or 4 numbers"
        )
    if size not in (3, 4):
        raise InvalidPlaneError(
            "PLANE_SHAPE", "plane must have 3 or 4 components, got %d" % size
        )
    values = [
        _as_float(v, "PLANE", "plane coefficient") for v in plane
    ]
    if size == 3:
        a, b, c = values
        d = 0.0
    else:
        a, b, c, d = values
    length = math.sqrt(a * a + b * b + c * c)
    if length == 0.0:
        raise InvalidPlaneError(
            "PLANE_DEGENERATE", "plane normal must be non-zero"
        )
    inv = 1.0 / length
    return a * inv, b * inv, c * inv, d * inv


def _vector(value):
    """校验待变换向量，返回 ``(x, y, z, w, homogeneous)``。"""
    if type(value) is tuple and len(value) == 3:
        x, y, z = value
        if type(x) is float and type(y) is float and type(z) is float:
            if (x - x == 0.0) and (y - y == 0.0) and (z - z == 0.0):
                return x, y, z, 1.0, False
        # 非 float 或含 NaN/±inf：走下方通用校验以得到准确错误码。
    elif type(value) is tuple and len(value) == 4:
        x, y, z, w = value
        return (
            _as_float(x, "VECTOR", "vector component"),
            _as_float(y, "VECTOR", "vector component"),
            _as_float(z, "VECTOR", "vector component"),
            _as_float(w, "VECTOR", "vector w"),
            True,
        )
    if isinstance(value, (str, bytes)):
        raise InvalidPlaneError(
            "VECTOR_SHAPE", "vector must be a sequence of 3 or 4 numbers"
        )
    try:
        size = len(value)
    except TypeError:
        raise InvalidPlaneError(
            "VECTOR_SHAPE", "vector must be a sequence of 3 or 4 numbers"
        )
    if size == 3:
        x, y, z = value
        w = 1.0
        homogeneous = False
    elif size == 4:
        x, y, z, w = value
        w = _as_float(w, "VECTOR", "vector w")
        homogeneous = True
    else:
        raise InvalidPlaneError(
            "VECTOR_SHAPE", "vector must have 3 or 4 components, got %d" % size
        )
    x = _as_float(x, "VECTOR", "vector component")
    y = _as_float(y, "VECTOR", "vector component")
    z = _as_float(z, "VECTOR", "vector component")
    return x, y, z, w, homogeneous


# ---------------------------------------------------------------------------
# 公开 API
# ---------------------------------------------------------------------------

class PlanarReflect:
    """平面反射矩阵与斜裁剪投影矩阵。"""

    # -- 反射 ---------------------------------------------------------------

    def matrix(self, point, normal):
        """返回过 ``point``、法线为 ``normal`` 的平面的 4x4 反射矩阵。

        矩阵为 ``I - 2*n*n^T``（线性部分）加上平移 ``2*(n·p)*n``，
        对单位法线满足 ``M @ M == I``（对合）。
        """
        px, py, pz = _vec3(point, "POINT", "point")
        nx, ny, nz = _unit_normal(normal)

        dot = nx * px + ny * py + nz * pz
        t = 2.0 * dot
        nx2 = 2.0 * nx
        ny2 = 2.0 * ny
        nz2 = 2.0 * nz

        return [
            [1.0 - nx2 * nx, -nx2 * ny, -nx2 * nz, t * nx],
            [-ny2 * nx, 1.0 - ny2 * ny, -ny2 * nz, t * ny],
            [-nz2 * nx, -nz2 * ny, 1.0 - nz2 * nz, t * nz],
            [0.0, 0.0, 0.0, 1.0],
        ]

    def apply(self, point, normal, vector):
        """把 ``vector`` 关于平面做反射（闭式实现，适合批量调用）。

        3 元向量返回 3 元组；4 元齐次向量返回 4 元组。
        """
        px, py, pz = _vec3(point, "POINT", "point")
        nx, ny, nz = _unit_normal(normal)
        vx, vy, vz, w, homogeneous = _vector(vector)

        # v' = v - 2*(n·(v-p))*n = v + 2*(n·(p-v))*n
        s = nx * (px - vx) + ny * (py - vy) + nz * (pz - vz)
        s *= 2.0
        rx = vx + s * nx
        ry = vy + s * ny
        rz = vz + s * nz
        if homogeneous:
            return (rx, ry, rz, w)
        return (rx, ry, rz)

    def apply_normal(self, point, normal, vector):
        """反射方向向量（法线），不含平移。"""
        nx, ny, nz = _unit_normal(normal)
        vx, vy, vz = _vec3(vector, "VECTOR", "vector")
        s = 2.0 * (nx * vx + ny * vy + nz * vz)
        return (vx - s * nx, vy - s * ny, vz - s * nz)

    def apply_triangle(self, point, normal, triangle):
        """对三角形三个顶点做反射，返回 3 个 3 元组。"""
        try:
            a, b, c = triangle
        except (TypeError, ValueError):
            raise InvalidPlaneError(
                "TRIANGLE_SHAPE", "triangle must contain exactly 3 points"
            )
        return (
            self.apply(point, normal, a),
            self.apply(point, normal, b),
            self.apply(point, normal, c),
        )

    def winding_reversed(self, point, normal, triangle, tol=DEFAULT_TOL):
        """校验反射是否反转了三角形绕序（几何法线方向）。

        反射的行列式为 ``-1``，因此定向面积/法线方向必然翻转。
        返回 ``True`` 表示翻转量超过 ``tol``。
        """
        try:
            a, b, c = triangle
        except (TypeError, ValueError):
            raise InvalidPlaneError(
                "TRIANGLE_SHAPE", "triangle must contain exactly 3 points"
            )
        va = _vec3(a, "POINT", "triangle vertex")
        vb = _vec3(b, "POINT", "triangle vertex")
        vc = _vec3(c, "POINT", "triangle vertex")
        source = _cross(_sub(vb, va), _sub(vc, va))
        ta = self.apply(point, normal, va)
        tb = self.apply(point, normal, vb)
        tc = self.apply(point, normal, vc)
        reflected = _cross(_sub(tb, ta), _sub(tc, ta))
        # 原始法线经反射后的方向；绕序反转时两者应反向。
        expected = self.apply_normal(point, normal, source)
        return _dot(reflected, expected) < -tol

    def is_involutive(self, point, normal, tol=DEFAULT_TOL):
        """校验 ``M @ M`` 是否在 ``tol`` 内等于单位阵。"""
        matrix = self.matrix(point, normal)
        for i in range(4):
            row_i = matrix[i]
            for j in range(4):
                value = (
                    row_i[0] * matrix[0][j]
                    + row_i[1] * matrix[1][j]
                    + row_i[2] * matrix[2][j]
                    + row_i[3] * matrix[3][j]
                )
                expected = 1.0 if i == j else 0.0
                if abs(value - expected) > tol:
                    return False
        return True

    # -- 斜裁剪 -------------------------------------------------------------

    def oblique(self, near, plane, far=None):
        """返回把近平面替换为 ``plane`` 的 4x4 斜裁剪投影矩阵。

        ``near`` 必须为正；``far`` 省略时取 ``near * 10000``。
        返回矩阵是 90° 视场、1:1 宽高比的透视投影，其第三行被倾斜，
        使 ``plane`` 恰好映射到近裁剪面（NDC ``z = -1``）：

        * 平面内点：``z_clip = -w_clip``；
        * 保留侧 ``a*x+b*y+c*z+d > 0``：``z_clip > -w_clip``，不被近裁剪；
        * 平面外：``z_clip < -w_clip``（或 ``w <= 0``），被裁掉。

        裁剪判定：``w > 0 且 |x| <= w 且 |y| <= w 且 -w <= z <= w``。
        """
        near_value = _positive(near, "NEAR", "near")
        if far is None:
            far_value = near_value * DEFAULT_FAR_SCALE
            if not math.isfinite(far_value):
                raise InvalidPlaneError(
                    "NEAR_RANGE", "near is too large to derive a finite far"
                )
        else:
            far_value = _positive(far, "FAR", "far")
        if far_value <= near_value:
            raise InvalidPlaneError(
                "FAR_RANGE", "far must be greater than near"
            )

        a, b, c, d = _plane_coefficients(plane)

        # 视锥 8 个角点：近平面 z=-near、远平面 z=-far，x/y 取 +-|z|（90° 视场）。
        # 对给定 z 层，s = a*x+b*y+c*z+d 在 x/y 上的极值为
        #   max = d + |z|*(g - c),  min = d - |z|*(g + c),  g = |a| + |b|
        g = abs(a) + abs(b)
        near_hi = near_value * (g - c)
        far_hi = far_value * (g - c)
        s_max = d + max(near_hi, far_hi)
        s_min = d - max(near_value * (g + c), far_value * (g + c))
        if not (math.isfinite(s_max) and math.isfinite(s_min)):
            raise InvalidPlaneError(
                "PLANE_OUTSIDE", "plane produces a non-finite projection"
            )
        if s_max <= 0.0:
            raise InvalidPlaneError(
                "PLANE_OUTSIDE",
                "plane clips away the entire view frustum",
            )
        if s_min >= 0.0:
            raise InvalidPlaneError(
                "PLANE_OUTSIDE",
                "plane does not cut the view frustum (clips nothing)",
            )

        # 选 k 使保留侧的所有视锥点既不误触近裁剪也不误触远裁剪。
        # 对 |z| = t 层的任意点，裁剪空间 z_clip = k*s + z，w = -z = t：
        #   近裁剪  z_clip >= -w  <=>  s >= 0（与 k 无关，平面映射精确）；
        #   远裁剪  z_clip <=  w  <=>  k*s <= 2*t。
        # 该层 s 的最大值即 s_hi(t) = t*(g-c)+d，取出最紧的 s_hi(t)/(2t)，
        # 以 k = 1/R 取等号（保留侧最深点恰好落在远裁剪面上）。
        near_ratio = near_hi + d
        far_ratio = far_hi + d
        ratios = []
        if near_ratio > 0.0:
            ratios.append(near_ratio / (2.0 * near_value))
        if far_ratio > 0.0:
            ratios.append(far_ratio / (2.0 * far_value))
        if not ratios:
            raise InvalidPlaneError(
                "PLANE_OUTSIDE", "plane produces an empty visible region"
            )
        k = 1.0 / max(ratios)
        return [
            [1.0, 0.0, 0.0, 0.0],
            [0.0, 1.0, 0.0, 0.0],
            [k * a, k * b, 1.0 + k * c, k * d],
            [0.0, 0.0, -1.0, 0.0],
        ]

    def clip(self, near, plane, point, far=None):
        """把点变换到斜裁剪投影的裁剪空间，返回 ``(x, y, z, w)``。"""
        matrix = self.oblique(near, plane, far=far)
        x, y, z = _vec3(point, "POINT", "point")
        return tuple(
            row[0] * x + row[1] * y + row[2] * z + row[3] for row in matrix
        )

    def visible(self, near, plane, point, far=None):
        """判断点是否位于斜裁剪后的可见视锥内（含 ``w > 0`` 判定）。"""
        x, y, z, w = self.clip(near, plane, point, far=far)
        return (
            w > 0.0
            and -w <= x <= w
            and -w <= y <= w
            and -w <= z <= w
        )

    # 语义明确的别名
    project = clip
    is_visible = visible
    reflect = apply


# ---------------------------------------------------------------------------
# 小型向量工具（避免依赖第三方库）
# ---------------------------------------------------------------------------

def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
