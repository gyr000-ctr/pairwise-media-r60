"""vertexcache 核心 API（初始未实现，仅标准库）。"""


class VertexCache:
    def __init__(self, capacity):
        """构造"""
        raise NotImplementedError

    def optimize(self, indices):
        """重排"""
        raise NotImplementedError

    def hit_rate(self, indices):
        """命中率"""
        raise NotImplementedError
