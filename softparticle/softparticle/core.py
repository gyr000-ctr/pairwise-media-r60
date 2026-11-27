"""softparticle 核心 API（初始未实现，仅标准库）。"""


class SoftParticle:
    def __init__(self, fade, curve):
        """构造"""
        raise NotImplementedError

    def alpha(self, particle_z, scene_z):
        """透明度"""
        raise NotImplementedError

    def apply(self, depth, particle_z):
        """整图"""
        raise NotImplementedError
