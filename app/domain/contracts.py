PROFILE = {"title": "叶尺园务·树点普查影像选带", "summary": "叶尺园务 5 名普查编辑为城市公园树点更新树冠标记。数据仓陆续切换 GSD 和云影特征的单位，旧格式读反会推荐糊片；新版本缺测时只允许带审阅说明交付。",
           "direction": "在线影像质量特征版次适配与降级", "object": "公园树点资料库待标注航拍影像条带及质量向量",
           "outcome": "每段覆盖、特征可信度与重查原因齐全的树冠标注取片单",
           "workflow": ["08:00 从素材交接单导入北区影像带。", "08:25 查北步道的高质量树冠记录。",
                        "08:40 旧格式归一到新质量计量；挂失值改按人工审阅。", "09:10 排除过期或覆盖不全影像。",
                        "09:35 QA 隔离误标为清晰的 SG-41 特征。", "09:40 重新选带并查降级原因。"]}
BASE = {"kind": "strip", "state": "active", "site": "north", "title": "North park canopy strip", "first_tree": 20,
        "last_tree": 56, "captured": 50, "revision": 1}
RECORDS = [
    {**BASE, "id": "SG-41"}, {**BASE, "id": "SG-52", "last_tree": 60, "captured": 48},
    {**BASE, "id": "SG-63", "first_tree": 25, "last_tree": 42, "captured": 45},
    {**BASE, "id": "SG-81", "first_tree": 8, "last_tree": 24, "captured": 60},
    {"id": "FT-41", "kind": "feature", "strip": "SG-41", "strip_rev": 1, "revision": 2, "version": "v2",
     "status": "available", "measured": 55, "metrics": {"gsd_cm": 3, "sharpness": 0.93, "shade": 0.02}},
    {"id": "FT-52", "kind": "feature", "strip": "SG-52", "strip_rev": 1, "revision": 1, "version": "v1",
     "status": "available", "measured": 54, "metrics": {"gsd_mm": 35, "focus_pct": 83, "shadow_pct": 12}},
    {"id": "FT-63", "kind": "feature", "strip": "SG-63", "strip_rev": 1, "revision": 1, "version": "v3",
     "status": "available", "measured": 54, "metrics": {"clarity": 0.99}},
]
POLICY = {"day": 60, "feature_age": 18, "clip_age": 30, "sites": ["north", "south"], "min_overlap": 0.65,
          "max_gsd": 10.0, "min_focus": 0.5, "max_shade": 0.45}
OTHER_POLICY = {**POLICY, "feature_age": 24}
MAIN = {"text": "canopy", "site": "north", "start_tree": 27, "end_tree": 40, "day": 60}
DEMOS = [(MAIN, "SG-41"), ({**MAIN, "start_tree": 57, "end_tree": 59}, "SG-52"),
         ({**MAIN, "day": 90}, None), ({**MAIN, "site": "south"}, None),
         ({**MAIN, "start_tree": 10, "end_tree": 21, "allow_review": True}, "SG-81")]
COMMANDS = {"isolate_quality_vector": "隔离不可信质量向量并注明检测凭据，触发审阅降级。",
            "restore_quality_vector": "按最新向量版次提交替代读数，核对单位和时序后重启自动选带。"}
PUBLISHER_COMMANDS = set(COMMANDS)
