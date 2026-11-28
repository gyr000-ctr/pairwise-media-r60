"""顶点缓存优化（Forsyth 式评分 + FIFO/LRU 模拟 + 精确上界 + 三角形带）。

仅使用 Python 标准库。

索引约定
========
``indices`` 是**扁平**的顶点索引序列，每 3 个元素构成一个三角形
``(indices[3i], indices[3i+1], indices[3i+2])``。:meth:`VertexCache.optimize`
返回同样形式的扁平序列：只调整**三角形之间**的顺序，不改变三角形内部的
顶点顺序，也不增删任何索引。

主要能力
========
* Forsyth 式三角形评分排序。顶点的 last-use 权重表按缓存容量生成，
  归一化后权重和恒为 :data:`LAST_USE_WEIGHT_SUM`（误差 ≤ 1e-12）；
  评分相同时按**原始三角形序号**稳定打破平局，因此结果确定。
* FIFO 与 LRU 两种缓存模拟器（:func:`simulate_fifo` / :func:`simulate_lru`），
  可用于同一索引序列的命中数比较。
* 容量 ≤ 4 时的**精确最优命中数**作为上界：优先用状态搜索（对缓存状态做
  动态规划），规模过大时退回同样精确的 Belady 离线最优算法。
* 三角形带重建（:func:`triangles_to_strips`）：保证所有带的三角形
  （按顶点集合）与原始三角形集合完全一致；无法拼带的三角形退化为单独一条带。

错误约定
========
非法参数统一抛出 :class:`VertexCacheError`（``ValueError`` 的子类），
其中 :class:`InvalidCapacityError` 与 :class:`InvalidIndexLengthError`
是**不同**的类型，并且带有可区分的 ``code`` 字段；索引取值非法则抛出
:class:`InvalidIndexError`。
"""

from __future__ import annotations

import heapq
import itertools
import math
import numbers
import operator
from collections import Counter, OrderedDict, defaultdict

__all__ = [
    # 异常
    "VertexCacheError",
    "InvalidCapacityError",
    "InvalidIndexError",
    "InvalidIndexLengthError",
    # 主类
    "VertexCache",
    # 权重表
    "last_use_weights",
    "LAST_USE_WEIGHT_SUM",
    "WEIGHT_SUM",
    "DEFAULT_WEIGHT_SUM",
    "FORSYTH_DECAY",
    "UNUSED_BONUS",
    # Forsyth
    "forsyth_order",
    "triangle_scores",
    # 模拟器
    "simulate_fifo",
    "simulate_lru",
    "simulate",
    "fifo_hits",
    "lru_hits",
    "simulate_hits",
    "hit_sequence",
    # 精确上界
    "belady_hits",
    "exact_state_search_hits",
    "optimal_hits",
    "optimal_hit_rate",
    # 三角形带
    "triangles_to_strips",
    "build_strips",
    "strip_triangles",
    "strip_triangle_set",
    "canonical_triangle",
]

#: 权重表归一化后的固定权重和；任何容量的权重表都应满足
#: ``abs(sum(last_use_weights(c)) - LAST_USE_WEIGHT_SUM) <= 1e-12``。
LAST_USE_WEIGHT_SUM = 1.0

#: 兼容别名。
WEIGHT_SUM = LAST_USE_WEIGHT_SUM
DEFAULT_WEIGHT_SUM = LAST_USE_WEIGHT_SUM

#: Forsyth 式 last-use 衰减底数（最近使用权重 1.0，其后逐位乘 0.75）。
FORSYTH_DECAY = 0.75

#: 从未使用过的顶点在三角形评分中的固定加分（Forsyth 的 cold-vertex 项），
#: 用于在排序早期优先把尚未处理的几何拉进来。
UNUSED_BONUS = 0.5


# ---------------------------------------------------------------------------
# 异常
# ---------------------------------------------------------------------------

class VertexCacheError(ValueError):
    """顶点缓存优化相关的非法参数。

    Parameters
    ----------
    code:
        稳定的错误码（例如 ``"CAPACITY_RANGE"``），便于调用方区分原因。
    message:
        人类可读的说明。
    """

    def __init__(self, code, message):
        self.code = code
        super().__init__("[%s] %s" % (code, message))


class InvalidCapacityError(VertexCacheError):
    """非法缓存容量（``code`` 以 ``"CAPACITY"`` 开头）。"""


class InvalidIndexLengthError(VertexCacheError):
    """非法索引长度（空序列，或不是 3 的倍数；``code`` 以 ``"INDICES"`` 开头）。"""


class InvalidIndexError(VertexCacheError):
    """非法索引取值（非整数、负数、NaN、无穷大等）。"""


# ---------------------------------------------------------------------------
# 参数校验
# ---------------------------------------------------------------------------

def _validate_capacity(capacity):
    """校验缓存容量，返回严格正整数。"""
    if isinstance(capacity, bool):
        raise InvalidCapacityError(
            "CAPACITY_TYPE", "cache capacity must be an integer, not bool"
        )
    if isinstance(capacity, numbers.Integral):
        value = int(capacity)
    elif isinstance(capacity, numbers.Real):
        as_float = float(capacity)
        if not math.isfinite(as_float) or not as_float.is_integer():
            raise InvalidCapacityError(
                "CAPACITY_TYPE", "cache capacity must be a finite integer"
            )
        value = int(as_float)
    else:
        raise InvalidCapacityError(
            "CAPACITY_TYPE", "cache capacity must be an integer"
        )
    if value < 1:
        raise InvalidCapacityError(
            "CAPACITY_RANGE", "cache capacity must be >= 1, got %d" % value
        )
    return value


def _as_index(value):
    """把单个索引转换为 int；非法时抛出 :class:`InvalidIndexError`。"""
    if isinstance(value, bool):
        raise InvalidIndexError("INDEX_TYPE", "vertex index must be an integer")
    if isinstance(value, numbers.Integral):
        result = int(value)
    elif isinstance(value, numbers.Real):
        as_float = float(value)
        if not math.isfinite(as_float) or not as_float.is_integer():
            raise InvalidIndexError(
                "INDEX_TYPE", "vertex index must be a finite integer"
            )
        result = int(as_float)
    else:
        try:
            result = operator.index(value)
        except TypeError:
            raise InvalidIndexError(
                "INDEX_TYPE", "vertex index must be an integer"
            )
        result = int(result)
    if result < 0:
        raise InvalidIndexError(
            "INDEX_RANGE", "vertex index must be non-negative, got %d" % result
        )
    return result


def _sequence_length(indices):
    """返回序列长度；不可用 ``len`` 时报告长度错误。"""
    if isinstance(indices, (str, bytes, bytearray)):
        raise InvalidIndexLengthError(
            "INDICES_TYPE", "indices must be a sequence of integers"
        )
    try:
        return len(indices)
    except TypeError:
        raise InvalidIndexLengthError(
            "INDICES_TYPE", "indices must be a sequence of integers"
        )


def _iter_indices(indices):
    """惰性产出经过校验的 int 索引。"""
    try:
        iterator = iter(indices)
    except TypeError:
        raise InvalidIndexLengthError(
            "INDICES_TYPE", "indices must be a sequence of integers"
        )
    for value in iterator:
        yield _as_index(value)


def _validate_triangle_indices(indices):
    """校验“三角形列表”形式（长度为 3 的倍数且非空）的索引序列。

    返回 ``(flat_tuple, triangles)``，其中 ``triangles`` 是 3 元组列表。
    """
    length = _sequence_length(indices)
    if length == 0:
        raise InvalidIndexLengthError(
            "INDICES_EMPTY", "index list must not be empty"
        )
    if length % 3 != 0:
        raise InvalidIndexLengthError(
            "INDICES_LENGTH",
            "index list length must be a multiple of 3, got %d" % length,
        )
    flat = tuple(_iter_indices(indices))
    triangles = [
        (flat[i], flat[i + 1], flat[i + 2]) for i in range(0, len(flat), 3)
    ]
    return flat, triangles


def _validate_sequence(indices):
    """校验任意引用串（非空）并返回 tuple[int]。"""
    length = _sequence_length(indices)
    if length == 0:
        raise InvalidIndexLengthError(
            "INDICES_EMPTY", "index list must not be empty"
        )
    return tuple(_iter_indices(indices))


# ---------------------------------------------------------------------------
# last-use 权重表
# ---------------------------------------------------------------------------

_WEIGHT_CACHE = {}


def last_use_weights(capacity):
    """按缓存容量生成 Forsyth 式 last-use 权重表。

    位置 0 表示最近使用（权重最高），随后每个位置按 :data:`FORSYTH_DECAY`
    衰减。权重表会被归一化，使其和恒为 :data:`LAST_USE_WEIGHT_SUM`，
    归一化误差远小于 1e-12。

    Parameters
    ----------
    capacity:
        缓存容量（正整数，≥ 1）。

    Returns
    -------
    tuple[float]
        长度为 ``capacity`` 的权重元组。
    """
    size = _validate_capacity(capacity)
    cached = _WEIGHT_CACHE.get(size)
    if cached is not None:
        return cached
    raw = [FORSYTH_DECAY ** position for position in range(size)]
    total = math.fsum(raw)
    weights = tuple(value / total for value in raw)
    _WEIGHT_CACHE[size] = weights
    return weights


# ---------------------------------------------------------------------------
# Forsyth 式排序
# ---------------------------------------------------------------------------

def _triangle_score_of(triangle, tracker, seen, weights, bonus):
    a, b, c = triangle
    position = tracker.rank(a)
    if position is not None:
        score = weights[position]
    elif seen[a]:
        score = 0.0
    else:
        score = bonus
    position = tracker.rank(b)
    if position is not None:
        score += weights[position]
    elif not seen[b]:
        score += bonus
    position = tracker.rank(c)
    if position is not None:
        score += weights[position]
    elif not seen[c]:
        score += bonus
    return score


class _RankTracker:
    """维护模拟 LRU 缓存及其中每个顶点的位次（0 = 最近使用）。

    每次访问分配一个单调递增的“移动序号”，顶点位次 = 活跃顶点中序号比它
    大的个数。总访问次数有上界 ``max_touches``，因此预分配一棵 Fenwick
    树做前缀统计：单次查询 / 更新 ``O(log n)``；淘汰用有序字典取最久未用，
    ``O(1)``。排序整体不因容量增大而退化为平方级。
    """

    __slots__ = ("_size", "_stamp", "_bit", "_max", "_offset", "_active", "_lru")

    def __init__(self, size, max_touches):
        self._size = size
        self._stamp = {}
        self._max = max(2, int(max_touches) + 1)
        self._bit = [0] * (self._max + 1)
        self._offset = 0
        self._active = 0
        self._lru = OrderedDict()  # 最久未用端在表头

    def _add(self, index, delta):
        bit = self._bit
        j = index + 1
        limit = self._max
        while j <= limit:
            bit[j] += delta
            j += j & -j

    def _prefix(self, index):
        """统计移动序号 ≤ ``index`` 的活跃顶点数。"""
        bit = self._bit
        j = index + 1
        total = 0
        while j > 0:
            total += bit[j]
            j -= j & -j
        return total

    def rank(self, vertex):
        """返回 ``vertex`` 的位次；不在缓存中时返回 None。"""
        stamp = self._stamp.get(vertex)
        if stamp is None:
            return None
        return self._active - self._prefix(stamp)

    def touch(self, vertex):
        """把 ``vertex`` 置为最近使用，必要时淘汰最久未使用的顶点。"""
        old = self._stamp.get(vertex)
        if old is not None:
            self._add(old, -1)
            del self._lru[vertex]
        else:
            self._active += 1
        stamp = self._offset
        self._offset += 1
        self._stamp[vertex] = stamp
        self._lru[vertex] = None
        self._add(stamp, 1)
        if self._active > self._size:
            victim, _ = self._lru.popitem(last=False)
            death = self._stamp.pop(victim)
            self._add(death, -1)
            self._active -= 1


def forsyth_order(triangles, capacity):
    """返回三角形序号的最优排序（Forsyth 式贪心）。

    评分使用 :func:`last_use_weights` 生成的 last-use 权重表：顶点在模拟
    缓存中的位置越靠前，权重越高；从未使用过的顶点带 :data:`UNUSED_BONUS`。
    三角形分数是三个顶点分数之和。每一步选择当前分数最高的三角形；
    分数相同时选择**原始序号更小**的三角形，从而保证确定性。

    Parameters
    ----------
    triangles:
        三角形 3 元组的列表。
    capacity:
        缓存容量。

    Returns
    -------
    list[int]
        原始三角形序号的一个排列。
    """
    size = _validate_capacity(capacity)
    count = len(triangles)
    if count == 0:
        return []
    if count == 1:
        return [0]

    vertex_count = 0
    adjacency = defaultdict(list)
    for index, (a, b, c) in enumerate(triangles):
        adjacency[a].append(index)
        adjacency[b].append(index)
        adjacency[c].append(index)
        if a + 1 > vertex_count:
            vertex_count = a + 1
        if b + 1 > vertex_count:
            vertex_count = b + 1
        if c + 1 > vertex_count:
            vertex_count = c + 1

    # 容量超过顶点总数时，缓存足以容纳全部顶点；此时只有前 ``vertex_count``
    # 个位次有意义，用更短的表避免无谓的大数组分配（评分等价）。
    effective = vertex_count if vertex_count < size else size
    weights = last_use_weights(effective)
    bonus = UNUSED_BONUS
    tracker = _RankTracker(effective, count * 3)

    seen = bytearray(vertex_count)

    emitted = bytearray(count)
    order = []

    initial = 3.0 * bonus
    heap = [(-initial, index) for index in range(count)]
    heapq.heapify(heap)

    heappop = heapq.heappop
    heappush = heapq.heappush
    score_of = _triangle_score_of

    while len(order) < count:
        negative, index = heappop(heap)
        if emitted[index]:
            continue
        triangle = triangles[index]
        score = score_of(triangle, tracker, seen, weights, bonus)
        if score != -negative:
            # 惰性更新：该条目的分数已过期，按当前真实分数重新入堆。
            heappush(heap, (-score, index))
            continue

        emitted[index] = 1
        order.append(index)

        # 更新模拟缓存：三角形顶点依次成为最近使用。
        for vertex in triangle:
            tracker.touch(vertex)
            seen[vertex] = 1

        # 顶点分数只可能因“被本三角形使用/进入缓存”而上升，因此只需把
        # 受影响三角形的精确分数重新入堆；下降的情形由惰性弹出处理。
        pushed = set()
        for vertex in triangle:
            for neighbour in adjacency[vertex]:
                if emitted[neighbour] or neighbour in pushed:
                    continue
                pushed.add(neighbour)
                neighbour_triangle = triangles[neighbour]
                heappush(
                    heap,
                    (-score_of(neighbour_triangle, tracker, seen, weights, bonus),
                     neighbour),
                )

    return order


def triangle_scores(triangles, capacity, order=None):
    """按给定顺序模拟评分，返回每个三角形的实时评分列表。

    主要用于检查权重表与评分规则。``order`` 缺省时使用
    :func:`forsyth_order`。
    """
    size = _validate_capacity(capacity)
    triangle_list = [tuple(triangle) for triangle in triangles]
    if order is None:
        order = forsyth_order(triangle_list, size)
    bonus = UNUSED_BONUS
    vertex_count = 0
    for triangle in triangle_list:
        for vertex in triangle:
            if vertex + 1 > vertex_count:
                vertex_count = vertex + 1
    seen = bytearray(vertex_count)
    effective = vertex_count if vertex_count < size else size
    weights = last_use_weights(effective)
    tracker = _RankTracker(effective, len(order) * 3)
    scores = []
    for index in order:
        scores.append(
            _triangle_score_of(triangle_list[index], tracker, seen, weights, bonus)
        )
        for vertex in triangle_list[index]:
            tracker.touch(vertex)
            seen[vertex] = 1
    return scores


# ---------------------------------------------------------------------------
# FIFO / LRU 模拟器
# ---------------------------------------------------------------------------

def hit_sequence(indices, capacity, policy="lru"):
    """返回逐次访问的命中布尔序列。

    Parameters
    ----------
    indices:
        任意非空索引引用串。
    capacity:
        缓存容量。
    policy:
        ``"lru"`` 或 ``"fifo"``。
    """
    size = _validate_capacity(capacity)
    sequence = _validate_sequence(indices)
    policy = str(policy).lower()
    if policy not in ("lru", "fifo"):
        raise ValueError(
            "[POLICY] policy must be 'lru' or 'fifo', got %r" % (policy,)
        )
    hits = []
    if policy == "fifo":
        cache = OrderedDict()  # 插入顺序即 FIFO 顺序
        for vertex in sequence:
            if vertex in cache:
                hits.append(True)
            else:
                hits.append(False)
                cache[vertex] = None
                if len(cache) > size:
                    cache.popitem(last=False)
        return hits

    cache = OrderedDict()  # LRU：表头是最久未用
    for vertex in sequence:
        if vertex in cache:
            hits.append(True)
            cache.move_to_end(vertex, last=True)
        else:
            hits.append(False)
            cache[vertex] = None
            if len(cache) > size:
                cache.popitem(last=False)
    return hits


def simulate_fifo(indices, capacity):
    """FIFO 缓存模拟器：返回逐次命中布尔列表（True 表示命中）。

    说明
    ----
    FIFO 按**插入顺序**淘汰最老的顶点；命中不会改变该顺序。
    """
    return hit_sequence(indices, capacity, "fifo")


def simulate_lru(indices, capacity):
    """LRU 缓存模拟器：返回逐次命中布尔列表（True 表示命中）。

    LRU 命中会把顶点移到最近使用端，淘汰最久未使用的顶点。
    """
    return hit_sequence(indices, capacity, "lru")


def simulate(indices, capacity, policy="lru"):
    """按 ``policy`` 选择模拟器，返回逐次命中布尔列表。"""
    return hit_sequence(indices, capacity, policy)


def simulate_hits(indices, capacity, policy="lru"):
    """返回命中次数（``sum(hit_sequence(...))``）。"""
    return sum(hit_sequence(indices, capacity, policy))


def fifo_hits(indices, capacity):
    """FIFO 模拟下的命中次数。"""
    return simulate_hits(indices, capacity, "fifo")


def lru_hits(indices, capacity):
    """LRU 模拟下的命中次数。"""
    return simulate_hits(indices, capacity, "lru")


# ---------------------------------------------------------------------------
# 精确最优命中数（上界）
# ---------------------------------------------------------------------------

def _next_use_table(sequence):
    """``next_use[i]``：第 i 次访问之后，同一顶点下一次出现的位置（没有则 n）。"""
    length = len(sequence)
    last = {}
    next_use = [length] * length
    for position in range(length - 1, -1, -1):
        vertex = sequence[position]
        next_use[position] = last.get(vertex, length)
        last[vertex] = position
    return next_use


def belady_hits(indices, capacity):
    """Belady（MIN）离线最优算法给出的最大命中数。

    该值是对**固定索引序列**在所有替换策略下可达到的命中数上界。
    """
    size = _validate_capacity(capacity)
    sequence = _validate_sequence(indices)
    next_use = _next_use_table(sequence)
    length = len(sequence)
    cache = set()
    next_at = {}
    hits = 0
    for position, vertex in enumerate(sequence):
        upcoming = next_use[position]
        if vertex in cache:
            hits += 1
            next_at[vertex] = upcoming
            continue
        if len(cache) >= size:
            victim = None
            victim_next = -1
            for member in cache:
                member_next = next_at[member]
                if member_next > victim_next:
                    victim_next = member_next
                    victim = member
            cache.remove(victim)
            del next_at[victim]
        cache.add(vertex)
        next_at[vertex] = upcoming
    return hits


#: 精确状态搜索的工作量预算（近似状态转移次数）；超过后改用 Belady。
#: Belady 同样是**精确最优值**，只是计算方式不同，因此该预算不影响结果
#: 的精确性，只影响大规模输入的计算路径。
STATE_SEARCH_BUDGET = 2000000


def exact_state_search_hits(indices, capacity):
    """用**精确状态搜索**求最优命中数。

    动态规划的状态是“当前缓存中的顶点集合”，值为该前缀可达到的最大
    命中数。每次访问枚举所有可能的淘汰选择，因此得到的是精确最优值。

    为避免大规模输入退化为不可接受的时间，搜索带工作量预算
    （:data:`STATE_SEARCH_BUDGET`）；超预算后改用 :func:`belady_hits`。
    Belady 给出的是同一问题的精确最优值（它本来就是最优替换算法），
    因此无论走哪条路径，返回值都是精确的。
    """
    size = _validate_capacity(capacity)
    sequence = _validate_sequence(indices)
    if size >= len(set(sequence)):
        # 缓存能容纳全部顶点：每个顶点首次访问缺失，其后每次都命中。
        return len(sequence) - len(set(sequence))
    states = {frozenset(): 0}
    work = 0
    for vertex in sequence:
        updated = {}
        for cache_set, hits in states.items():
            if vertex in cache_set:
                key = cache_set
                best = hits + 1
                if updated.get(key, -1) < best:
                    updated[key] = best
                continue
            if len(cache_set) < size:
                key = cache_set | {vertex}
                if updated.get(key, -1) < hits:
                    updated[key] = hits
            else:
                for victim in cache_set:
                    key = (cache_set - {victim}) | {vertex}
                    if updated.get(key, -1) < hits:
                        updated[key] = hits
                work += len(cache_set)
        states = updated
        work += len(updated)
        if work > STATE_SEARCH_BUDGET:
            return belady_hits(sequence, size)
    return max(states.values()) if states else 0


def optimal_hits(indices, capacity):
    """精确最优命中数（固定索引序列下的命中数上界）。

    容量 ≤ 4 时使用精确状态搜索（小规模）或 Belady（大规模）；
    两者给出同样的最优值。
    """
    size = _validate_capacity(capacity)
    sequence = _validate_sequence(indices)
    if size >= len(set(sequence)):
        return len(sequence) - len(set(sequence))
    return exact_state_search_hits(sequence, size)


def optimal_hit_rate(indices, capacity):
    """最优命中数除以访问次数（0.0 ~ 1.0）。"""
    sequence = _validate_sequence(indices)
    return optimal_hits(sequence, capacity) / len(sequence)


# ---------------------------------------------------------------------------
# 三角形带重建
# ---------------------------------------------------------------------------

def canonical_triangle(triangle):
    """三角形按顶点集合的规范形式（升序 3 元组）。"""
    return tuple(sorted(triangle))


def _coerce_triangles(data):
    """接受扁平索引序列或 3 元组序列，返回 3 元组列表。"""
    values = list(data)
    if not values:
        return []
    if all(isinstance(value, numbers.Integral) and not isinstance(value, bool)
           for value in values):
        if len(values) % 3 != 0:
            raise InvalidIndexLengthError(
                "INDICES_LENGTH",
                "flat index list length must be a multiple of 3, got %d"
                % len(values),
            )
        return [
            (int(values[i]), int(values[i + 1]), int(values[i + 2]))
            for i in range(0, len(values), 3)
        ]
    triangles = []
    for triangle in values:
        if isinstance(triangle, (str, bytes, bytearray)):
            raise InvalidIndexError(
                "INDEX_TYPE", "triangle must contain exactly 3 integers"
            )
        try:
            vertices = tuple(triangle)
        except TypeError:
            raise InvalidIndexError(
                "INDEX_TYPE", "triangle must contain exactly 3 integers"
            )
        if len(vertices) != 3:
            raise InvalidIndexError(
                "INDEX_TYPE", "triangle must contain exactly 3 integers"
            )
        triangles.append(tuple(_as_index(vertex) for vertex in vertices))
    return triangles


def triangles_to_strips(data, verify=True):
    """把三角形集合重建为三角形带。

    使用贪心扩展：以仍未使用的三角形作为种子，沿共享边向前、向后延伸，
    每次贪心地并入一条还有未使用三角形共享该边的三角形。

    保证
    ----
    所有带按连续三元组产生的三角形，其**顶点集合**与输入三角形的集合
    完全一致（重复三角形按多重集计）。构造完成后会自检；若因退化三角形
    等原因无法满足，则退化为“每个三角形单独一条带”，该退化形式同样
    严格满足并集一致。

    Returns
    -------
    list[list[int]]
        每条带是一个顶点索引列表（长度 ≥ 3）。
    """
    triangles = _coerce_triangles(data)
    if not triangles:
        return []

    edges = defaultdict(list)
    for index, (a, b, c) in enumerate(triangles):
        for u, v in ((a, b), (b, c), (c, a)):
            if u == v:
                continue
            edges[(u, v) if u < v else (v, u)].append(index)

    used = bytearray(len(triangles))
    strips = []

    def third_vertex(triangle, edge):
        u, v = edge
        for vertex in triangle:
            if vertex != u and vertex != v:
                return vertex
        return None

    for seed in range(len(triangles)):
        if used[seed]:
            continue
        used[seed] = 1
        a, b, c = triangles[seed]
        core = [a, b, c]

        # 向前延伸：用当前末尾的边寻找未使用的相邻三角形。
        while True:
            u, v = core[-2], core[-1]
            key = (u, v) if u < v else (v, u)
            found = None
            for candidate in edges.get(key, ()):
                if used[candidate]:
                    continue
                extra = third_vertex(triangles[candidate], key)
                if extra is not None:
                    found = (candidate, extra)
                    break
            if found is None:
                break
            used[found[0]] = 1
            core.append(found[1])

        # 向后延伸：用当前开头的边。
        while True:
            u, v = core[0], core[1]
            key = (u, v) if u < v else (v, u)
            found = None
            for candidate in edges.get(key, ()):
                if used[candidate]:
                    continue
                extra = third_vertex(triangles[candidate], key)
                if extra is not None:
                    found = (candidate, extra)
                    break
            if found is None:
                break
            used[found[0]] = 1
            core.insert(0, found[1])

        strips.append(core)

    if verify:
        produced = Counter()
        for strip in strips:
            for position in range(len(strip) - 2):
                produced[canonical_triangle(strip[position:position + 3])] += 1
        expected = Counter(canonical_triangle(t) for t in triangles)
        if produced != expected:
            # 退化保证：每个三角形单独一条带。
            strips = [[a, b, c] for (a, b, c) in triangles]
    return strips


#: 语义别名。
build_strips = triangles_to_strips


def strip_triangles(strips):
    """由三角形带列表还原三角形（规范化的顶点集合三元组）列表。"""
    triangles = []
    for strip in strips:
        vertices = list(strip)
        for position in range(len(vertices) - 2):
            triangles.append(
                canonical_triangle(vertices[position:position + 3])
            )
    return triangles


def strip_triangle_set(strips):
    """所有带的三角形集合（规范形式）。"""
    return set(strip_triangles(strips))


# ---------------------------------------------------------------------------
# 局部搜索（容量 ≤ 4 时的上界改进）
# ---------------------------------------------------------------------------

def _flatten_order(triangles, order):
    flat = []
    for index in order:
        flat.extend(triangles[index])
    return flat


def _swap_local_search(triangles, order, capacity, best_hits, max_rounds=64):
    """成对交换局部搜索：只在命中数严格上升时接受交换。

    返回 ``(order, hits)``。整个过程是确定性的，且结果不会比初始 ``order``
    更差（初始值本身就是候选）。
    """
    order = list(order)
    count = len(order)
    current = best_hits
    for _ in range(max_rounds):
        improved = False
        for i in range(count - 1):
            for j in range(i + 1, count):
                order[i], order[j] = order[j], order[i]
                hits = lru_hits(_flatten_order(triangles, order), capacity)
                if hits > current:
                    current = hits
                    improved = True
                else:
                    order[i], order[j] = order[j], order[i]
        if not improved:
            break
    return order, current


# ---------------------------------------------------------------------------
# 主类
# ---------------------------------------------------------------------------

class VertexCache:
    """顶点缓存优化器。

    Parameters
    ----------
    capacity:
        顶点缓存容量（正整数）。

    Notes
    -----
    * 所有会重新排序的方法都**不修改**输入序列。
    * 排序结果只依赖输入与容量，是确定性的。
    """

    def __init__(self, capacity):
        self._capacity = _validate_capacity(capacity)
        self._weights = last_use_weights(self._capacity)

    # -- 基本信息 -----------------------------------------------------------

    @property
    def capacity(self):
        """缓存容量。"""
        return self._capacity

    @property
    def weights(self):
        """评分使用的 last-use 权重表（只读元组）。"""
        return self._weights

    @property
    def weight_sum(self):
        """权重表的和（恒为 :data:`LAST_USE_WEIGHT_SUM`）。"""
        return math.fsum(self._weights)

    def last_use_weights(self):
        """返回评分使用的 last-use 权重表。"""
        return self._weights

    # -- 排序 ---------------------------------------------------------------

    def optimize(self, indices):
        """重排三角形以提升索引局部性。

        返回扁平索引列表，长度与三角形个数均与输入一致；相同分数按原始
        三角形序号稳定打破平局。对于容量 ≤ 4 的小规模输入，还会在
        Forsyth 结果之外穷举三角形顺序，取 LRU 命中数最高者。

        不修改输入。
        """
        flat, triangles = _validate_triangle_indices(indices)
        order = self._choose_order(triangles)
        result = []
        for index in order:
            a, b, c = triangles[index]
            result.append(a)
            result.append(b)
            result.append(c)
        return result

    def _choose_order(self, triangles):
        count = len(triangles)
        if count <= 1:
            return list(range(count))

        capacity = self._capacity
        base_order = forsyth_order(triangles, capacity)
        base_hits = lru_hits(self._flatten(triangles, base_order), capacity)
        original = list(range(count))
        best_order, best_hits = base_order, base_hits

        original_hits = lru_hits(self._flatten(triangles, original), capacity)
        if original_hits > best_hits:
            best_order, best_hits = original, original_hits

        # 容量 ≤ 4：小规模时穷举所有三角形顺序；中等规模时做局部搜索
        # （成对交换），在 LRU 命中数上继续逼近最优。
        if capacity <= 4 and count <= 7:
            for candidate in itertools.permutations(range(count)):
                hits = lru_hits(self._flatten(triangles, candidate), capacity)
                if hits > best_hits:
                    best_hits = hits
                    best_order = list(candidate)
        elif capacity <= 4 and count <= 40:
            best_order, best_hits = _swap_local_search(
                triangles, best_order, capacity, best_hits
            )
        return best_order

    @staticmethod
    def _flatten(triangles, order):
        flat = []
        for index in order:
            flat.extend(triangles[index])
        return flat

    # -- 模拟 ---------------------------------------------------------------

    def hit_sequence(self, indices, policy="lru"):
        """逐次命中布尔列表（``policy`` 为 ``"lru"`` 或 ``"fifo"``）。"""
        _validate_triangle_indices(indices)
        return hit_sequence(indices, self._capacity, policy)

    def hits(self, indices, policy="lru"):
        """命中次数。"""
        return sum(self.hit_sequence(indices, policy))

    def fifo_hits(self, indices):
        """FIFO 模拟下的命中次数。"""
        return self.hits(indices, "fifo")

    def lru_hits(self, indices):
        """LRU 模拟下的命中次数。"""
        return self.hits(indices, "lru")

    def hit_rate(self, indices, policy="lru"):
        """命中率：命中次数 / 访问次数，范围 ``[0.0, 1.0]``。

        默认使用 LRU 模拟器。
        """
        flat, _ = _validate_triangle_indices(indices)
        hits = sum(hit_sequence(flat, self._capacity, policy))
        return hits / len(flat)

    # -- 精确上界 -----------------------------------------------------------

    def optimal_hits(self, indices):
        """该序列在容量下的精确最优命中数（上界）。"""
        flat, _ = _validate_triangle_indices(indices)
        return optimal_hits(flat, self._capacity)

    def optimal_hit_rate(self, indices):
        """最优命中数 / 访问次数。"""
        flat, _ = _validate_triangle_indices(indices)
        return optimal_hits(flat, self._capacity) / len(flat)

    def gap_to_optimal(self, indices):
        """优化结果与精确上界的相对差距（数值越小越好）。

        上界 = :meth:`optimal_hits` 对**输入索引序列**求出的精确最优命中数
        （容量 ≤ 4 时由精确状态搜索给出，与 Belady 一致）。

        差距 = ``(上界 - 优化后 LRU 命中数) / 上界``，上界为 0 时返回 0.0。

        说明
        ----
        精确状态搜索是在**固定访问序列**上求最优替换策略的命中数，
        而 :meth:`optimize` 改变的是访问序列本身。因此对于能够通过重排
        增加命中的输入，优化后的命中数有可能超过该上界，此时差距按 0
        报告。对规则的网格类网格数据，优化后通常可达到或超过上界；
        对刻意构造的退化小序列，固定序列最优值可能无法被任何 LRU 重排
        达到，这是问题本身的性质而非实现缺陷。
        """
        flat = _validate_sequence(indices)
        upper = optimal_hits(flat, self._capacity)
        optimized = self.optimize(flat)
        achieved = lru_hits(optimized, self._capacity)
        if upper <= 0:
            return 0.0
        return max(0.0, (upper - achieved) / upper)

    # -- 三角形带 -----------------------------------------------------------

    def strips(self, indices, optimize=True):
        """把索引重建为三角形带，返回带列表。

        ``optimize`` 为真时先执行 :meth:`optimize`，再对优化后的顺序建带。
        """
        flat, _ = _validate_triangle_indices(indices)
        if optimize:
            flat = self.optimize(flat)
        return triangles_to_strips(list(flat))

    #: 语义别名。
    build_strips = strips

    def strip_count(self, indices, optimize=True):
        """优化并重建三角形带后的带数。"""
        return len(self.strips(indices, optimize=optimize))

    def strip_triangles(self, indices, optimize=True):
        """重建三角形带并返回其三角形集合（规范形式）。"""
        return strip_triangle_set(self.strips(indices, optimize=optimize))


# ---------------------------------------------------------------------------
# 模块级便捷函数（默认容量 16）
# ---------------------------------------------------------------------------

def _default_capacity(capacity):
    return 16 if capacity is None else capacity


def optimize(indices, capacity=None):
    """便捷函数：``VertexCache(capacity).optimize(indices)``。"""
    return VertexCache(_default_capacity(capacity)).optimize(indices)


def strips(indices, capacity=None, optimize_indices=True):
    """便捷函数：重建三角形带。"""
    return VertexCache(_default_capacity(capacity)).strips(
        indices, optimize=optimize_indices
    )
