"""instancebatch 核心 API（初始未实现，仅标准库）。"""


class InstanceBatch:
    def __init__(self, max_batch):
        """构造"""
        raise NotImplementedError

    def bounds(self, instances):
        """批包围球"""
        raise NotImplementedError

    def cull(self, instances, plane):
        """批剔除"""
        raise NotImplementedError
