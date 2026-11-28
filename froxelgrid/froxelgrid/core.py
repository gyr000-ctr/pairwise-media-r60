"""froxelgrid：雾体积分块（froxel）索引（仅标准库）。

坐标约定
--------
``x``、``y``、``z`` 均为归一化坐标：

* ``x``、``y`` 在 ``[0, 1]`` 上线性映射到屏幕分块；
* ``z`` 为归一化线性深度（0 = 近平面，1 = 远平面），切片边界
  按几何级数分布，即在对数空间等距；
* 非法（NaN/Inf）坐标与越界坐标会被区分处理：非有限值报错，
  有限越界值夹取到边界。

双射
----
``index(x, y, z)`` 把连续坐标映射为 ``[0, w*h*slices)`` 内的整数；
``unindex(i)`` 返回该 froxel 的中心坐标。两者严格互逆：

``index(*unindex(i)) == i`` 对所有合法 ``i`` 成立（浮点往返误差
处于 1e-12 以内），且 ``unindex`` 输出的坐标全部位于 ``[0, 1)``，
可再次安全地送入 ``index``。

错误类型
--------
非法分辨率、非法切片数、非法灯上限分别抛出不同的
:class:`ValueError` 子类，调用方既可按类型也可按消息区分。
"""

import math

__all__ = [
    "FroxelGrid",
    "FroxelError",
    "InvalidResolution",
    "InvalidSliceCount",
    "InvalidLightBudget",
    "InvalidCoordinate",
    "InvalidFroxelIndex",
    "InvalidLightList",
    "InvalidDepthRatio",
]

# 深度比 far/near 的默认值：切片边界在 (1 + z*(R-1)) 上呈几何级数。
_DEFAULT_DEPTH_RATIO = 1000.0


# ---------------------------------------------------------------------------
# 错误类型：均派生自 ValueError，便于 `pytest.raises(ValueError)`；
# 同时类型互不相同，便于区分具体错误。
# ---------------------------------------------------------------------------
class FroxelError(ValueError):
    """froxelgrid 的基类错误。"""

    kind = "froxel"


class InvalidResolution(FroxelError):
    """非法分辨率（宽或高不是正整数）。"""

    kind = "resolution"


class InvalidSliceCount(FroxelError):
    """非法深度切片数（不是正整数）。"""

    kind = "slices"


class InvalidLightBudget(FroxelError):
    """非法每 froxel 灯列表上限（不是正整数）。"""

    kind = "max_lights"


class InvalidCoordinate(FroxelError):
    """非法坐标（NaN 或 ±Inf）。"""

    kind = "coordinate"


class InvalidFroxelIndex(FroxelError):
    """非法 froxel 索引（类型错误或越界）。"""

    kind = "index"


class InvalidLightList(FroxelError):
    """非法灯候选列表。"""

    kind = "lights"


class InvalidDepthRatio(FroxelError):
    """非法深度比（必须为大于 1 的有限数）。"""

    kind = "depth_ratio"


# ---------------------------------------------------------------------------
# 内部校验工具
# ---------------------------------------------------------------------------
def _is_int(value):
    """严格判断正整数：排除 bool，因为 bool 是 int 的子类。"""
    return isinstance(value, int) and not isinstance(value, bool)


def _require_positive_int(value, exc_type, label):
    if not _is_int(value) or value <= 0:
        raise exc_type(
            "invalid %s: %r (must be a positive integer)" % (label, value)
        )
    return value


def _require_index(value, total):
    if not _is_int(value) or value < 0 or value >= total:
        raise InvalidFroxelIndex(
            "invalid froxel index: %r (must be an integer in [0, %d))"
            % (value, total)
        )
    return value


def _require_finite(value, name):
    """接受 int/float（排除 bool 的奇怪语义），拒绝 NaN/Inf。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InvalidCoordinate(
            "invalid coordinate %s: %r (must be a finite number)" % (name, value)
        )
    try:
        ok = math.isfinite(value)
    except (TypeError, OverflowError):  # pragma: no cover - 防御性
        ok = False
    if not ok:
        raise InvalidCoordinate(
            "invalid coordinate %s: %r (must be finite)" % (name, value)
        )
    return float(value)


def _clamp01(value):
    if value <= 0.0:
        return 0.0
    if value >= 1.0:
        return 1.0
    return value


# ---------------------------------------------------------------------------
# 主类
# ---------------------------------------------------------------------------
class FroxelGrid:
    """屏幕分块 + 对数深度切片的 froxel 索引。"""

    def __init__(self, w, h, slices, max_lights, depth_ratio=_DEFAULT_DEPTH_RATIO):
        self.w = _require_positive_int(w, InvalidResolution, "width")
        self.h = _require_positive_int(h, InvalidResolution, "height")
        self.slices = _require_positive_int(slices, InvalidSliceCount, "slice count")
        self.max_lights = _require_positive_int(
            max_lights, InvalidLightBudget, "max_lights"
        )

        if (
            isinstance(depth_ratio, bool)
            or not isinstance(depth_ratio, (int, float))
            or not math.isfinite(depth_ratio)
            or depth_ratio <= 1.0
        ):
            raise InvalidDepthRatio(
                "invalid depth ratio: %r (must be a finite number > 1)"
                % (depth_ratio,)
            )
        self.depth_ratio = float(depth_ratio)
        self._log_ratio = math.log(self.depth_ratio)
        self._ratio_span = self.depth_ratio - 1.0

        self._total = self.w * self.h * self.slices

        # 预先计算切片边界（k / slices 处），保证端点精确为 0 和 1。
        self._bounds = tuple(
            self._norm_depth(k / self.slices) for k in range(self.slices + 1)
        )

    # -- 基本属性 ---------------------------------------------------------
    @property
    def total(self):
        """froxel 总数。"""
        return self._total

    @property
    def num_froxels(self):
        return self._total

    @property
    def shape(self):
        return (self.w, self.h, self.slices)

    def __len__(self):
        return self._total

    def __repr__(self):  # pragma: no cover - 便于调试
        return "FroxelGrid(w=%d, h=%d, slices=%d, max_lights=%d)" % (
            self.w,
            self.h,
            self.slices,
            self.max_lights,
        )

    # -- 深度映射 ---------------------------------------------------------
    def _norm_depth(self, t):
        """切片参数 t∈[0,1] → 归一化线性深度 z∈[0,1]（指数映射）。"""
        if t <= 0.0:
            return 0.0
        if t >= 1.0:
            return 1.0
        return math.expm1(t * self._log_ratio) / self._ratio_span

    def _slice_param(self, z):
        """归一化线性深度 z → 连续切片参数 t∈[0, slices]。"""
        if z <= 0.0:
            return 0.0
        if z >= 1.0:
            return float(self.slices)
        return math.log1p(z * self._ratio_span) / self._log_ratio * self.slices

    def slice_bounds(self):
        """返回 ``slices + 1`` 个归一化深度边界，严格单调递增。

        边界在对数空间等距：``z_k = (R^(k/slices) - 1) / (R - 1)``，
        其中 R 为深度比（默认 1000），因此近处切片薄、远处切片厚。
        """
        return list(self._bounds)

    def depth_bounds(self):
        """``slice_bounds`` 的别名。"""
        return list(self._bounds)

    def slice_of_depth(self, z):
        """把归一化深度映射为切片序号（``[0, slices)`` 内的整数）。

        单调非降；NaN/Inf 报错；有限越界值夹取到边界。
        """
        z = _require_finite(z, "z")
        k = int(self._slice_param(z))
        if k >= self.slices:
            k = self.slices - 1
        elif k < 0:
            k = 0
        return k

    def depth_of_slice(self, k):
        """返回切片 ``k`` 的中心归一化深度（``index`` 可精确逆映射回来）。"""
        k = _require_index(k, self.slices)
        return self._norm_depth((k + 0.5) / self.slices)

    # -- 索引 / 逆映射 ----------------------------------------------------
    def index(self, x, y, z):
        """连续归一化坐标 → 整数 froxel 索引（确定性、双射）。"""
        x = _clamp01(_require_finite(x, "x"))
        y = _clamp01(_require_finite(y, "y"))
        z = _require_finite(z, "z")

        ix = int(x * self.w)
        if ix >= self.w:
            ix = self.w - 1
        iy = int(y * self.h)
        if iy >= self.h:
            iy = self.h - 1

        if z <= 0.0:
            iz = 0
        elif z >= 1.0:
            iz = self.slices - 1
        else:
            iz = int(
                math.log1p(z * self._ratio_span) / self._log_ratio * self.slices
            )
            if iz >= self.slices:
                iz = self.slices - 1
            elif iz < 0:  # pragma: no cover - 理论上已被 z <= 0 覆盖
                iz = 0

        return (iz * self.h + iy) * self.w + ix

    def unindex(self, i):
        """整数 froxel 索引 → 所在 froxel 的中心归一化坐标 ``(x, y, z)``。"""
        i = _require_index(i, self._total)
        ix = i % self.w
        rem = i // self.w
        iy = rem % self.h
        iz = rem // self.h
        return (
            (ix + 0.5) / self.w,
            (iy + 0.5) / self.h,
            self._norm_depth((iz + 0.5) / self.slices),
        )

    def cell(self, i):
        """整数索引 → 整数分块坐标 ``(ix, iy, iz)``。"""
        i = _require_index(i, self._total)
        ix = i % self.w
        rem = i // self.w
        iy = rem % self.h
        iz = rem // self.h
        return (ix, iy, iz)

    def cell_index(self, ix, iy, iz):
        """整数分块坐标 → 整数 froxel 索引（``cell`` 的逆映射）。"""
        ix = _require_index(ix, self.w)
        iy = _require_index(iy, self.h)
        iz = _require_index(iz, self.slices)
        return (iz * self.h + iy) * self.w + ix

    # -- 灯列表 -----------------------------------------------------------
    @staticmethod
    def _iter_candidates(cands):
        if isinstance(cands, dict):
            for order, (lid, pri) in enumerate(cands.items()):
                yield lid, pri, order
            return

        try:
            iterator = iter(cands)
        except TypeError:
            raise InvalidLightList(
                "invalid light candidates: %r (must be an iterable)" % (cands,)
            )

        for order, item in enumerate(iterator):
            if isinstance(item, dict):
                if "id" in item:
                    lid = item["id"]
                elif "light_id" in item:
                    lid = item["light_id"]
                elif "light" in item:
                    lid = item["light"]
                else:
                    raise InvalidLightList(
                        "invalid light candidate %r: missing 'id'" % (item,)
                    )
                pri = item.get("priority", item.get("weight", 0.0))
            elif isinstance(item, (tuple, list)):
                if len(item) < 2:
                    raise InvalidLightList(
                        "invalid light candidate %r: expected (id, priority)"
                        % (item,)
                    )
                lid, pri = item[0], item[1]
            else:
                lid, pri = item, 0.0

            try:
                pri = float(pri)
            except (TypeError, ValueError):
                raise InvalidLightList(
                    "invalid priority for light %r: %r" % (lid, pri)
                )
            if not math.isfinite(pri):
                raise InvalidLightList(
                    "invalid priority for light %r: %r (must be finite)"
                    % (lid, pri)
                )
            yield lid, pri, order

    def _select(self, cands):
        """单次遍历候选，去重并排序，返回 ``(保留列表, 丢弃数)``。

        去重：重复灯 id 只保留优先级最高（同优先级下最早出现）的一次；
        不可哈希的灯 id 按出现位置区分，不做跨项去重。
        排序：优先级降序，优先级相同按候选顺序升序（稳定）。
        """
        best = {}
        for lid, pri, order in self._iter_candidates(cands):
            try:
                hash(lid)
                key = ("id", lid)
            except TypeError:
                key = ("order", order)
            old = best.get(key)
            if old is None or pri > old[1] or (pri == old[1] and order < old[2]):
                best[key] = (lid, pri, order)

        ordered = sorted(best.values(), key=lambda ent: (-ent[1], ent[2]))
        limit = self.max_lights
        selected = [ent[0] for ent in ordered[:limit]]
        return selected, len(ordered) - len(selected)

    def lights(self, i, cands):
        """返回 froxel ``i`` 的灯列表（灯 id），按优先级从高到低。

        * 每 froxel 最多保留 ``max_lights`` 个；
        * 溢出时保留优先级最高者，优先级相同时按候选顺序稳定打破平局；
        * 重复灯 id 只保留优先级最高的一次；
        * 不修改传入的 ``cands``（单次遍历，生成器也可）。
        """
        _require_index(i, self._total)
        return self._select(cands)[0]

    def lights_with_overflow(self, i, cands):
        """返回 ``(灯列表, 丢弃数)``，便于调用方统计溢出。"""
        _require_index(i, self._total)
        return self._select(cands)

    def overflow_count(self, i, cands):
        """``lights_with_overflow`` 的丢弃数部分。"""
        return self.lights_with_overflow(i, cands)[1]
