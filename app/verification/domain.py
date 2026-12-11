"""验片领域模型与两套选片规则。

每条影像带有一个读数（reading）。帧的片号把带号和读数拼在一起，因此质检更正
某条带的读数后，由该带选出的首片片号随之改变，旧预演回执自然对不上新首片。
"""

from dataclasses import dataclass
from enum import Enum


class Garden(str, Enum):
    NORTH = "north"
    SOUTH = "south"


class Frame(str, Enum):
    """一条影像带在候选序列中的位置。"""

    PRIMARY = "primary"
    BACKUP = "backup"


# 规则标识，同时作为预演结果里两栏的键。
CURRENT = "current"
TRIAL = "trial"


@dataclass(frozen=True)
class Tree:
    garden: Garden
    number: int
    # 每条带的读数；键是 Frame，值是实地核过的读数。
    readings: dict

    @property
    def key(self):
        return (self.garden.value, self.number)

    def frame_id(self, frame):
        """该影像带上候选片的片号（带号 + 读数）。"""
        reading = self.readings[frame]
        return f"{self.garden.value[0].upper()}-{self.number:03d}-{frame.value[0]}-r{reading}"


@dataclass(frozen=True)
class Rule:
    code: str
    label: str
    # 北园行道树从哪条带取首片，南园留种母树从哪条带取首片。
    north_frame: Frame
    south_frame: Frame

    def pick(self, tree):
        frame = self.north_frame if tree.garden is Garden.NORTH else self.south_frame
        return frame, tree.frame_id(frame)


# 现用规则：南园 4 株全部给对、北园 80 株一株没对。
# 北园真值在 primary，故现用取 backup；南园真值在 backup，故现用取 backup。
CURRENT_RULE = Rule(CURRENT, "现用规则", Frame.BACKUP, Frame.BACKUP)
# 试行规则：北园 80 株全部给对、南园 4 株一株没对。
# 北园取 primary 命中真值；南园取 primary，与 backup 上的真值相反。
TRIAL_RULE = Rule(TRIAL, "试行规则", Frame.PRIMARY, Frame.PRIMARY)
RULES = (CURRENT_RULE, TRIAL_RULE)


@dataclass(frozen=True)
class Sheet:
    """一张验片单：园名、起止树号，以及每株实地核过的片号。"""

    sheet_id: str
    garden: Garden
    start: int
    end: int
    checked_frames: dict

    def tree_numbers(self):
        return range(self.start, self.end + 1)

    def covers(self, tree):
        return tree.garden is self.garden and self.start <= tree.number <= self.end


def build_tree(garden, number, primary_reading, backup_reading):
    return Tree(garden, number, {Frame.PRIMARY: primary_reading,
                                 Frame.BACKUP: backup_reading})


def build_trees(north_count=80, south_count=4):
    """构造今天的两园树点及两条候选影像带的读数。

    读数按园和树号确定，保证可复算。真值片所在带由 ground_truth_frame 决定：
    北园在 primary、南园在 backup；两套规则各取相反带，于是两栏验对结果互补。
    """
    trees = {}
    for number in range(1, north_count + 1):
        tree = build_tree(Garden.NORTH, number,
                          primary_reading=100 + number, backup_reading=200 + number)
        trees[tree.key] = tree
    for number in range(1, south_count + 1):
        tree = build_tree(Garden.SOUTH, number,
                          primary_reading=300 + number, backup_reading=400 + number)
        trees[tree.key] = tree
    return trees


def ground_truth_frame(tree):
    """实地核验确认的片所在带：北园落在 primary，南园落在 backup。

    现用规则北园取 backup、南园取 primary，因此南园全对、北园全错；
    试行规则北园取 primary、南园取 backup，因此北园全对、南园全错。
    """
    return Frame.PRIMARY if tree.garden is Garden.NORTH else Frame.BACKUP


def ground_truth_frame_id(tree):
    """实地核验确认的片号。"""
    return tree.frame_id(ground_truth_frame(tree))
