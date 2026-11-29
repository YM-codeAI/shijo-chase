# 検証済みプールを作る（courses.py の全候補 → pool.json → 模擬プレイ → pool_v3.json）
# 使い方:
#   python sim/make_pool.py ids  sim/pool_all.json sim/pool.json            # 髙島屋を除き P00〜 の id を振る
#   python sim/make_pool.py keep sim/pool.json results/v3_pool.json sim/pool_v3.json   # クリア率 20〜85% だけ残す
import json, sys
mode = sys.argv[1]
if mode == "ids":
    a = [c for c in json.load(open(sys.argv[2], encoding="utf-8")) if c["goal"] != "髙島屋"]
    for i, c in enumerate(a): c["id"] = f"P{i:02d}"
    json.dump(a, open(sys.argv[3], "w", encoding="utf-8"), ensure_ascii=False)
elif mode == "keep":
    pool = json.load(open(sys.argv[2], encoding="utf-8")); res = {r["id"]: r for r in json.load(open(sys.argv[3], encoding="utf-8"))}
    keep = [c for c in pool if 0.2 <= res[c["id"]]["clear"] <= 0.85]
    json.dump(keep, open(sys.argv[4], "w", encoding="utf-8"), ensure_ascii=False)
print("ok")
