"""instancebatch 核心 API（仅标准库）。

实例约定：``instance = (position, radius)``，

* ``position`` 为 3 元组 ``(x, y, z)``，表示实例变换后的世界空间球心；
* ``radius`` 为实例变换后的世界空间包围球半径（非负）。

平面约定：``plane = (normal, distance)``，表示平面 ``normal · p = distance``。
半径/距离均为世界空间单位，``normal`` 会被归一化。包围球整体位于
``normal · p - distance > radius`` 一侧时视为被剔除。
"""

import math

__all__ = [
    "InstanceBatch",
    "InstanceBatchError",
    "InvalidBatchSize",
    "InvalidInstance",
    "InvalidPlane",
]


class InstanceBatchError(ValueError):
    """instancebatch 的非法输入基类（继承 ValueError）。"""


class InvalidBatchSize(InstanceBatchError):
    """非法批大小（非正整数或超出允许范围）。"""


class InvalidInstance(InstanceBatchError):
    """非法实例数据。"""


class InvalidPlane(InstanceBatchError):
    """非法平面数据。"""


_REAL_TYPES = (int, float)


def _real(value, error, what):
    """把 value 校验并转换为有限 float。"""
    if isinstance(value, bool) or not isinstance(value, _REAL_TYPES):
        raise error("%s 必须是实数，收到 %r" % (what, value))
    value = float(value)
    if not math.isfinite(value):
        raise error("%s 必须是有限实数，收到 %r" % (what, value))
    return value


def _vector3(value, error, what):
    """校验 3 元向量，返回 float 三元组。"""
    if isinstance(value, (str, bytes)):
        raise error("%s 必须是长度为 3 的实数序列，收到 %r" % (what, value))
    try:
        items = list(value)
    except TypeError:
        raise error("%s 必须是长度为 3 的实数序列，收到 %r" % (what, value))
    if len(items) != 3:
        raise error("%s 必须包含 3 个分量，收到 %r" % (what, value))
    return tuple(_real(c, error, what) for c in items)


def _normalize_instances(instances):
    """校验实例序列，返回 ``[((x, y, z), r), ...]``；空序列视为非法。"""
    if instances is None or isinstance(instances, (str, bytes)):
        raise InvalidInstance("instances 必须是非空实例序列，收到 %r" % (instances,))
    try:
        raw = list(instances)
    except TypeError:
        raise InvalidInstance("instances 必须是非空实例序列，收到 %r" % (instances,))
    if not raw:
        raise InvalidInstance("instances 不能为空")

    result = []
    for index, instance in enumerate(raw):
        what = "instances[%d]" % index
        if isinstance(instance, (str, bytes)):
            raise InvalidInstance("%s 必须是 (position, radius) 二元组" % what)
        try:
            parts = list(instance)
        except TypeError:
            raise InvalidInstance("%s 必须是 (position, radius) 二元组" % what)
        if len(parts) != 2:
            raise InvalidInstance("%s 必须是 (position, radius) 二元组" % what)
        position = _vector3(parts[0], InvalidInstance, what + ".position")
        radius = _real(parts[1], InvalidInstance, what + ".radius")
        if radius < 0.0:
            raise InvalidInstance("%s.radius 不能为负数，收到 %r" % (what, parts[1]))
        result.append((position, radius))
    return result


def _normalize_plane(plane):
    """校验平面并归一化法线，返回 ``(nx, ny, nz, distance)``。"""
    if plane is None or isinstance(plane, (str, bytes)):
        raise InvalidPlane("plane 必须是 (normal, distance) 二元组，收到 %r" % (plane,))
    try:
        parts = list(plane)
    except TypeError:
        raise InvalidPlane("plane 必须是 (normal, distance) 二元组，收到 %r" % (plane,))
    if len(parts) != 2:
        raise InvalidPlane("plane 必须是 (normal, distance) 二元组，收到 %r" % (plane,))
    nx, ny, nz = _vector3(parts[0], InvalidPlane, "plane.normal")
    distance = _real(parts[1], InvalidPlane, "plane.distance")

    length = math.hypot(nx, ny, nz)
    if length == 0.0 or not math.isfinite(length):
        raise InvalidPlane("plane.normal 不能是零向量")
    return (nx / length, ny / length, nz / length, distance / length)


class InstanceBatch:
    """实例批处理：批量包围球、整批剔除与溢出拆批。"""

    def __init__(self, max_batch):
        """构造，``max_batch`` 为单批实例数上限（正整数）。"""
        if isinstance(max_batch, bool) or not isinstance(max_batch, int):
            raise InvalidBatchSize(
                "max_batch 必须是正整数，收到 %r" % (max_batch,)
            )
        if max_batch <= 0:
            raise InvalidBatchSize(
                "max_batch 必须大于 0，收到 %r" % (max_batch,)
            )
        self._max_batch = max_batch

    @property
    def max_batch(self):
        """单批实例数上限。"""
        return self._max_batch

    def bounds(self, instances):
        """返回批包围球 ``(cx, cy, cz, radius)``。

        球心取所有实例变换后球心的算术平均，半径取
        ``max(|center - p_i| + r_i)``，因此完整包含每个实例包围球。
        """
        items = _normalize_instances(instances)
        count = len(items)

        cx = math.fsum(p[0] for p, _ in items) / count
        cy = math.fsum(p[1] for p, _ in items) / count
        cz = math.fsum(p[2] for p, _ in items) / count

        radius = 0.0
        for (x, y, z), r in items:
            extent = math.hypot(x - cx, y - cy, z - cz) + r
            if extent > radius:
                radius = extent
        return (cx, cy, cz, float(radius))

    def cull(self, instances, plane):
        """整批剔除：仅当批内每个实例都完整位于平面外侧时返回 True。

        该判定与逐个实例剔除完全一致，因此返回 False（未整批剔除）时
        必然至少存在一个可见（未被剔除）的实例。
        """
        items = _normalize_instances(instances)
        nx, ny, nz, distance = _normalize_plane(plane)

        for (x, y, z), radius in items:
            if nx * x + ny * y + nz * z - distance <= radius:
                return False
        return True

    def split(self, instances):
        """按 ``max_batch`` 拆批，返回批列表（每批为实例列表）。"""
        items = _normalize_instances(instances)
        limit = self._max_batch
        return [items[i:i + limit] for i in range(0, len(items), limit)]
