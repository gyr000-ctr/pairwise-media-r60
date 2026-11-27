"""planarreflect 核心 API（初始未实现，仅标准库）。"""


class PlanarReflect:
    def matrix(self, point, normal):
        """反射矩阵"""
        raise NotImplementedError

    def oblique(self, near, plane):
        """斜裁剪"""
        raise NotImplementedError

    def is_involutive(self):
        """对合校验"""
        raise NotImplementedError
