"""softparticle 核心 API（仅标准库）。

软粒子深度淡出：根据粒子深度 ``particle_z`` 与场景深度 ``scene_z`` 的深度差
调节粒子透明度。深度差为 0 时完全透明（alpha=0），深度差达到或超过淡出距离
``fade`` 时完全不透明（alpha=1），中间按 ``curve`` 指定的曲线过渡：

* ``curve=1`` 线性：``alpha = t``
* ``curve=2`` 平方：``alpha = t * t``

其中 ``t`` 是把带符号深度差 ``scene_z - particle_z`` 两侧都用 ``min`` 夹紧到
``[0, fade]`` 后归一化得到的。上界直接 ``min(fade, x)``，下界借助取反写成
``-min(0.0, -x)``——两侧判定都只使用 ``min``。粒子穿插到场景几何内部时深度差
为负，下界 min 将其压到 0，保证穿插处完全透明、不出现硬边/穿帮。
"""

import math

__all__ = [
    "SoftParticle",
    "SoftParticleError",
    "InvalidFadeDistance",
    "InvalidCurve",
    "InvalidDepth",
]


class SoftParticleError(ValueError):
    """软粒子参数/数据非法的基类异常（同时是 ``ValueError``）。"""


class InvalidFadeDistance(SoftParticleError):
    """淡出距离非法（非有限值或 <= 0），可与其它非法参数区分。"""


class InvalidCurve(SoftParticleError):
    """淡出曲线非法（仅支持 1 线性 / 2 平方），可与其它非法参数区分。"""


class InvalidDepth(SoftParticleError):
    """深度图或深度值非法（空图、行空或出现 NaN）。"""


class SoftParticle:
    """深度淡出计算器。

    Parameters
    ----------
    fade:
        淡出距离，必须为正的有限数。深度差达到该值时粒子完全不透明。
    curve:
        淡出曲线，``1.0`` 线性、``2.0`` 平方。
    """

    def __init__(self, fade, curve):
        if not (isinstance(fade, (int, float))
                and not isinstance(fade, bool)
                and math.isfinite(fade)
                and fade > 0):
            raise InvalidFadeDistance(
                "fade distance must be a positive finite number, got %r"
                % (fade,)
            )
        # 用 == 判定：1 / 1.0、2 / 2.0 均可，其余（含 NaN）一律拒绝。
        if curve != 1 and curve != 2:
            raise InvalidCurve(
                "curve must be 1 (linear) or 2 (square), got %r" % (curve,)
            )

        self.fade = float(fade)
        self.curve = int(curve)
        # 预转换一次倒数，热循环里用乘法代替除法。
        self._inv_fade = 1.0 / self.fade
        self._square = self.curve == 2

    def alpha(self, particle_z, scene_z):
        """返回单个像素的粒子透明度（``float``，取值 ``[0.0, 1.0]``）。

        深度差为 0 时返回 0.0（完全透明）；深度差 >= 淡出距离时返回 1.0
        （完全不透明）；两侧都用 ``min`` 夹紧，穿插到场景内部（负深度差）
        同样按 0 处理。
        """
        if not isinstance(particle_z, (int, float)) \
                or isinstance(particle_z, bool) \
                or math.isnan(particle_z):
            raise InvalidDepth(
                "particle_z must be a real number, got %r" % (particle_z,)
            )
        if not isinstance(scene_z, (int, float)) \
                or isinstance(scene_z, bool) \
                or math.isnan(scene_z):
            raise InvalidDepth(
                "scene_z must be a real number, got %r" % (scene_z,)
            )

        # 带符号深度差：>0 粒子在场景前面（可见），<0 已穿插进场景。
        diff = scene_z - particle_z
        # 两侧都用 min 夹紧到 [0, fade]：
        #   上界 min(fade, diff)：diff >= fade 时取 fade（完全不透明）；
        #   下界 -min(0.0, -clamped)：diff <= 0（含穿插）时取 0（完全透明）。
        clamped = min(self.fade, diff)
        clamped = -min(0.0, -clamped)
        t = clamped * self._inv_fade
        if self._square:
            return t * t
        return t

    def apply(self, depth, particle_z):
        """对整张场景深度图 ``depth``（行序列的序列）计算 alpha 图。

        返回与输入同形状的新 ``list``（元素为 ``list[float]``），不修改
        输入。``particle_z`` 为该粒子（或粒子贴片）的深度。
        """
        if not isinstance(depth, list) or len(depth) == 0:
            raise InvalidDepth("depth image must be a non-empty list of rows")
        for row in depth:
            if not isinstance(row, (list, tuple)) or len(row) == 0:
                raise InvalidDepth(
                    "each depth row must be a non-empty list/tuple of depths"
                )

        inv_fade = self._inv_fade
        fade = self.fade
        pz = particle_z

        if self._square:
            # 海象运算符绑定 t，避免重复计算与函数调用开销；
            # 两侧 min 夹紧与 alpha() 完全一致（下界用 -min(0.0, -x)）。
            result = [
                [
                    (t := (-min(0.0, -min(fade, sz - pz))) * inv_fade) * t
                    for sz in row
                ]
                for row in depth
            ]
        else:
            result = [
                [
                    (-min(0.0, -min(fade, sz - pz))) * inv_fade
                    for sz in row
                ]
                for row in depth
            ]
        return result
