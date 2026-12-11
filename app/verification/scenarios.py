"""题目里的两种交单方式，都基于同一批树和同一组实地核验片号。"""

from .domain import (
    CURRENT,
    TRIAL,
    Garden,
    Sheet,
    ground_truth_frame_id,
)


def truth_sheet(sheet_id, garden, start, end, trees):
    """按实地真值造一张验片单：每株记的片号就是实地核过的片号。"""
    checked = {}
    for number in range(start, end + 1):
        checked[number] = ground_truth_frame_id(trees[(garden.value, number)])
    return Sheet(sheet_id, garden, start, end, checked)


def two_garden_sheets(trees):
    """场景一：北园、南园各交一张（北园 1–80 一张，南园 1–4 一张）。"""
    return [
        truth_sheet("S-NORTH-ALL", Garden.NORTH, 1, 80, trees),
        truth_sheet("S-SOUTH-ALL", Garden.SOUTH, 1, 4, trees),
    ]


def per_tree_sheets(trees):
    """场景二：北园一树一张（80 张），南园合交一张，共 81 张。"""
    sheets = [
        truth_sheet(f"S-N-{number:03d}", Garden.NORTH, number, number, trees)
        for number in range(1, 81)
    ]
    sheets.append(truth_sheet("S-SOUTH-ALL", Garden.SOUTH, 1, 4, trees))
    return sheets


def expected_headline():
    """题面给定的同一次预演结果（按株去重后的验对树数）。"""
    return {
        "现用验对树数": 4,
        "试行验对树数": 80,
        "reviewed_tree_count": 84,
        "columns": {
            CURRENT: {"verified_tree_count": 4, "reviewed_tree_count": 84},
            TRIAL: {"verified_tree_count": 80, "reviewed_tree_count": 84},
        },
    }
