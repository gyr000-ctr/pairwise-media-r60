"""froxelgrid 核心 API（初始未实现，仅标准库）。"""


class FroxelGrid:
    def __init__(self, w, h, slices, max_lights):
        """构造"""
        raise NotImplementedError

    def index(self, x, y, z):
        """索引"""
        raise NotImplementedError

    def unindex(self, i):
        """逆映射"""
        raise NotImplementedError

    def lights(self, i, cands):
        """灯列表"""
        raise NotImplementedError
