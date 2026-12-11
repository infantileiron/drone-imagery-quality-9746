"""开班验片预演：现用选片规则与试行选片规则并排核对。

业务术语对照：
- 园（garden）：北园 north（80 株行道树）、南园 south（4 株留种母树）。
- 影像带（strip）：每株树有两条候选影像带，带上各有一帧候选片（frame）。
- 首片（first frame）：一套选片规则从两条带里为该株选出的那张片。
- 验片单（sheet）：记园名、起止树号和实地核过的片号；选片与单上相符才算验对。
"""

from .domain import (
    CURRENT,
    TRIAL,
    Frame,
    Garden,
    Rule,
    Sheet,
    Tree,
    build_tree,
    build_trees,
)
from .service import RehearsalService, StaleReceipt
from .advisory import OpeningAdvice, advise

__all__ = [
    "CURRENT",
    "TRIAL",
    "Frame",
    "Garden",
    "OpeningAdvice",
    "RehearsalService",
    "Rule",
    "Sheet",
    "StaleReceipt",
    "Tree",
    "advise",
    "build_tree",
    "build_trees",
]
