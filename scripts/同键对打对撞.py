#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""同键对打对撞 —— 桥纽 07「对端幂等键」真双线程对撞验收脚本。

用法（仓库根目录）：
    python3 scripts/同键对打对撞.py            # 直连模块 + 真实双线程对撞（无需起服务）
    python3 scripts/同键对打对撞.py --http http://127.0.0.1:12700   # 对在线桥纽打 HTTP 对撞

节拍（与任务验收口径一一对应）：
  1. PAIR-K1 真双线程同键对撞：只许一活对，败方空手；首打/重放对号甲乙端合并键同屏对拍。
  2. 流水按 PAIR-K1 过滤；邻键合并键禁串；连点同键不冒充异键；异键新开新对号。
  3. 抽掉合并键再放当场红（错码 合并键空，对数不增）；补回封印后同键汇对恒一绿。
  4. 正常汇对料袋 pair_merge_hit：四元组可核、抽键红、再载袋复绿。
  5. 半截半写料袋 pair_merge_torn：甲已落、拉起禁二对；半写袋与正常袋分键；异键仍可新开。

退出码：全部节拍符合预期 → 0；任一红线被破坏 → 1。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import threading
import urllib.request
import urllib.parse
from pathlib import Path

# 让脚本在任意 CWD 下都能 import 后端 app（脚本只依赖标准库 + app 纯逻辑模块）。
仓库根 = Path(__file__).resolve().parents[1]
后端目录 = 仓库根 / "backend"
if str(后端目录) not in sys.path:
    sys.path.insert(0, str(后端目录))

红灯 = "\033[31m"
绿灯 = "\033[32m"
重置 = "\033[0m"

失败: list[str] = []


def 线(ok: bool, 文案: str) -> None:
    标记 = f"{绿灯}[绿]{重置}" if ok else f"{红灯}[红]{重置}"
    print(f"{标记} {文案}")
    if not ok:
        失败.append(文案)


def 对拍表(首: dict, 重: dict) -> bool:
    栏 = [("请求键", "请求键"), ("合并键", "合并键"), ("对号", "对号"),
          ("甲端", "甲端"), ("乙端", "乙端")]
    print("    ┌──────────┬────────────────────────────┬────────────────────────────┬──────┐")
    print("    │ 栏       │ 首打                       │ 重放                       │ 对拍 │")
    全同 = True
    for 名, k in 栏:
        a, b = str(首.get(k, "")), str(重.get(k, ""))
        同 = a == b
        全同 = 全同 and 同
        print(f"    │ {名:<8} │ {a:<26.26} │ {b:<26.26} │ {'同' if 同 else '异':<4} │")
    print("    └──────────┴────────────────────────────┴────────────────────────────┴──────┘")
    return 全同


# ============================================================ 直连模块模式

def 直连模式(数据目录: Path) -> int:
    os.environ["数据目录"] = str(数据目录)
    import app.db as dbmod
    from app.modules import 桥纽栈, 对端幂等键 as D

    dbmod.数据目录 = 数据目录
    dbmod.库路径 = 数据目录 / "桥纽.db"

    c = dbmod.连接()
    桥纽栈.初始化(c)
    D.初始化汇对(c)
    桥纽栈.演示清台(c)
    D.拉起核收(c)
    c.close()
    print(f"[备库] {数据目录 / '桥纽.db'}（域甲/域乙已播种）\n")

    def 新连接():
        return dbmod.连接()

    # ---- 节拍 1：真双线程 PAIR-K1 对撞 ---------------------------------
    print("节拍1 真双线程同键对撞 PAIR-K1（Barrier 齐发，各开各的连接）")
    结果: list[tuple[str, object]] = []
    锁 = threading.Lock()
    屏障 = threading.Barrier(2)

    def 对打():
        屏障.wait(timeout=10)
        tc = 新连接()
        try:
            try:
                r = D.同键汇对(tc, "PAIR-K1")
                with 锁:
                    结果.append(("ok", r))
            except Exception as e:  # noqa: BLE001
                with 锁:
                    结果.append(("err", e))
        finally:
            tc.close()

    t1 = threading.Thread(target=对打, name="对撞-甲")
    t2 = threading.Thread(target=对打, name="对撞-乙")
    t1.start(); t2.start(); t1.join(20); t2.join(20)

    线(not t1.is_alive() and not t2.is_alive(), "两线程均在时限内收场")
    线(len(结果) == 2 and all(k == "ok" for k, _ in 结果), f"两线程均拿到汇对结果（{len(结果)} 条，无漏网异常）")
    rs = [r for k, r in 结果 if k == "ok"]
    首打 = [r for r in rs if r.get("首打") is True]
    重放 = [r for r in rs if r.get("首打") is False]
    线(len(首打) == 1 and len(重放) == 1, f"只许一个首打（首打 {len(首打)}，重放 {len(重放)}）——败方空手未物化")
    if len(首打) == 1 and len(重放) == 1:
        线(对拍表(首打[0], 重放[0]), "同键重放与首打：请求键/合并键/对号/甲端/乙端同屏对拍全同")
        线(首打[0]["合并键"].startswith("并对-"), f"合并键前缀「并对」：{首打[0]['合并键']}（桥纽签发，非手填）")

    c = 新连接()
    对数 = c.execute("SELECT COUNT(*) FROM 对端口").fetchone()[0]
    键数 = c.execute("SELECT COUNT(*) FROM 并对索引 WHERE 请求键='PAIR-K1'").fetchone()[0]
    线(对数 == 1 and 键数 == 1, f"PAIR-K1 同键下对数={对数}、索引封印={键数}（恒一；两活对四端口即红）")

    # ---- 节拍 2：流水过滤 / 邻键 / 连点 / 异键 -------------------------
    print("\n节拍2 流水按 PAIR-K1 过滤 · 邻键禁串 · 连点同键 · 异键新开")
    再放 = D.同键汇对(c, "PAIR-K1")
    线((再放["对号"], 再放["甲端"], 再放["乙端"]) == (首打[0]["对号"], 首打[0]["甲端"], 首打[0]["乙端"]),
       "连点同键 PAIR-K1 不冒充异键，仍回首打那一对")
    k2 = D.同键汇对(c, "PAIR-K2")
    线(k2["首打"] is True and k2["对号"] != 首打[0]["对号"], f"异键 PAIR-K2 新开新对号：{k2['对号']}（允许）")
    k邻 = D.同键汇对(c, "PAIR-K1-邻")
    线(k邻["合并键"] != 首打[0]["合并键"] and k邻["对号"] != 首打[0]["对号"], "邻键合并键/对号禁串")
    流K1 = D.读流水(c, "PAIR-K1")
    线(all(x["请求键"] == "PAIR-K1" for x in 流K1) and len(流K1) >= 2,
        f"流水按 PAIR-K1 过滤得 {len(流K1)} 条，全部键=PAIR-K1（含首打/重放/对撞）")
    print("    PAIR-K1 流水：")
    for x in 流K1:
        print(f"      {x['记时']}  {x['事件']:<6} {x['结果']}  {x['合并键'] or '（空）'}  {x['详情']}")
    线(c.execute("SELECT COUNT(*) FROM 对端口").fetchone()[0] == 3, "三键三对：PAIR-K1 / PAIR-K2 / PAIR-K1-邻 各一条物化")

    # ---- 节拍 3：抽键再放红 → 补封绿 -----------------------------------
    print("\n节拍3 抽掉合并键再放必须红 → 补回后同键汇对恒一绿")
    原键 = 首打[0]["合并键"]
    D.抽合并键(c, "PAIR-K1")
    抽后对数 = c.execute("SELECT COUNT(*) FROM 对端口").fetchone()[0]
    try:
        D.同键汇对(c, "PAIR-K1")
        线(False, "抽键后同键再放竟放行——应为 合并键空 拦红")
    except D.汇对异常 as e:
        线(e.错码 == D.错码_合并键空, f"抽合并键后再放当场红：错码={e.错码}（{e}）")
    线(c.execute("SELECT COUNT(*) FROM 对端口").fetchone()[0] == 抽后对数 == 3,
        f"抽键再放未生第二对（对端口总数仍 {抽后对数}）")
    核红 = D.核证(c, "PAIR-K1")
    线(核红["合并键有无"] is False and 核红["对数"] == 1 and 核红["核对位"] == "红",
        f"桥纽核证 PAIR-K1：合并键有无={核红['合并键有无']}、同键对数={核红['对数']}、核位={核红['核对位']}")
    D.补回封印(c, "PAIR-K1", 原键)
    绿 = D.同键汇对(c, "PAIR-K1")
    线((绿["合并键"], 绿["对号"], 绿["甲端"], 绿["乙端"]) == (原键, 首打[0]["对号"], 首打[0]["甲端"], 首打[0]["乙端"]),
       "补回合并键后再放绿：对号甲乙端与首打同屏对拍一致，恒一")
    c.close()

    # ---- 节拍 4：正常汇对料袋 pair_merge_hit ---------------------------
    print("\n节拍4 正常汇对料袋 pair_merge_hit（四元组可核 · 抽键红 · 再载袋绿）")
    hit目录 = 仓库根 / "fixtures" / "pair_merge_hit"
    c = 新连接()
    桥纽栈.初始化(c); D.初始化汇对(c); 桥纽栈.演示清台(c)
    rep = D.载入料袋(c, hit目录)
    线(rep["完整封印"] == 1 and rep["键"] == ["PAIR-K1"], f"载入 {rep['袋名']}：完整封印 {rep['完整封印']} 条")
    h = D.核证(c, "PAIR-K1")
    线(h["合并键"] == "并对-PAIR-K1-HIT-0001" and h["对号"] == "对-PAIRK1HIT0001"
        and h["甲端"] == "veth-pk1hit-a" and h["乙端"] == "veth-pk1hit-b" and h["对数"] == 1,
        "hit 袋核回四元组（请求键 PAIR-K1 / 合并键 / 对号 / 甲乙端）且同键对数=1")
    对拍表({"请求键": "PAIR-K1", "合并键": h["合并键"], "对号": h["对号"], "甲端": h["甲端"], "乙端": h["乙端"]},
           {"请求键": "PAIR-K1", "合并键": h["合并键"], "对号": h["对号"], "甲端": h["甲端"], "乙端": h["乙端"]})
    D.抽合并键(c, "PAIR-K1")
    try:
        D.同键汇对(c, "PAIR-K1"); 线(False, "hit 袋抽键后再放未拦")
    except D.汇对异常 as e:
        线(e.错码 == "合并键空", "hit 袋抽键再放红：错码=合并键空")
    D.载入料袋(c, hit目录)  # 再载正常袋 = 服务端封印恢复（非手填）
    h2 = D.同键汇对(c, "PAIR-K1")
    线(h2["合并键"] == h["合并键"] and h2["对号"] == h["对号"] and c.execute(
        "SELECT COUNT(*) FROM 对端口").fetchone()[0] == 1,
        "再载 pair_merge_hit 后同键汇对恒一绿，四元组与袋中首打一致，物化仅一条")
    c.close()

    # ---- 节拍 5：半截半写料袋 pair_merge_torn --------------------------
    print("\n节拍5 半截半写料袋 pair_merge_torn（甲已落 · 拉起禁二对 · 分键 · 异键可开）")
    torn目录 = 仓库根 / "fixtures" / "pair_merge_torn"
    c = 新连接()
    桥纽栈.初始化(c); D.初始化汇对(c); 桥纽栈.演示清台(c)
    rep = D.载入料袋(c, torn目录)
    线(rep["半截半写"] == 1 and rep["键"] == ["PAIR-K1-TORN"], f"载入 {rep['袋名']}：半截半写 {rep['半截半写']} 条")
    对 = c.execute("SELECT * FROM 对端口 WHERE 对号='对-PAIRK1TORN02'").fetchone()
    线(对 is not None and 对["甲端"] == "veth-pk1torn-a" and 对["乙端"] == "veth-pk1torn-b",
        "半截首打甲/乙端已落对端口（甲已落）")
    收 = D.拉起核收(c)
    线(any(b["请求键"] == "PAIR-K1-TORN" for b in 收["阻断键"]), "拉起核收：半写键立阻断墓碑（态=半截）")
    try:
        D.同键汇对(c, "PAIR-K1-TORN"); 线(False, "半截键拉起后竟开出第二对")
    except D.汇对异常 as e:
        线(e.错码 == "合并键空", "合并键半写未提交拉起禁第二对：同键再放红，错码=合并键空")
    线(c.execute("SELECT COUNT(*) FROM 对端口").fetchone()[0] == 1, "半截键下对端口始终只有已落那一活对")
    新 = D.同键汇对(c, "PAIR-K-NEW")
    线(新["首打"] is True and 新["对号"] != "对-PAIRK1TORN02", f"分键后异键 PAIR-K-NEW 允许新开新对号：{新['对号']}")
    线(c.execute("SELECT COUNT(*) FROM 对端口").fetchone()[0] == 2, "残键阻断不波异键：总两对（半截一 + 新键一）")
    c.close()

    print("\n" + "=" * 64)
    if 失败:
        print(f"{红灯}对撞验收失败 {len(失败)} 项：{重置}")
        for x in 失败:
            print(f"  - {x}")
        return 1
    print(f"{绿灯}同键对打对撞全部符合：同键汇对恒一 · 抽键再放红 · 半截禁二对 · 异键新开绿{重置}")
    return 0


# ============================================================ HTTP 模式

def _编码URL(base: str, path: str) -> str:
    # 中文路由/查询按 UTF-8 百分号编码（curl 可直发原始 UTF-8，urllib 不行）。
    return base.rstrip("/") + urllib.parse.quote(path, safe="/?=&:%")


def _http_post(base: str, path: str, body: dict) -> tuple[int, dict]:
    req = urllib.request.Request(
        _编码URL(base, path),
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:  # type: ignore[attr-defined]
        try:
            return e.code, json.loads(e.read().decode("utf-8"))
        except Exception:
            return e.code, {}


def _http_get(base: str, path: str) -> dict:
    with urllib.request.urlopen(_编码URL(base, path), timeout=15) as r:
        return json.loads(r.read().decode("utf-8"))


def http模式(base: str) -> int:
    print(f"[HTTP 对撞] 目标 {base}（真双线程打 POST /同键成对）\n")
    结果: list[tuple[str, dict]] = []
    锁 = threading.Lock()
    屏障 = threading.Barrier(2)

    def 打():
        屏障.wait(timeout=10)
        st, d = _http_post(base, "/同键成对", {"请求键": "PAIR-K1"})
        with 锁:
            结果.append((f"{st}", d))

    ts = [threading.Thread(target=打) for _ in range(2)]
    for t in ts: t.start()
    for t in ts: t.join(20)
    线(len(结果) == 2 and all(s == "200" for s, _ in 结果), f"双线程 HTTP 均 200（{[s for s, _ in 结果]}）")
    ds = [d for _, d in 结果]
    首 = [d for d in ds if d.get("首打") is True]
    重 = [d for d in ds if d.get("首打") is False]
    线(len(首) == 1 and len(重) == 1, f"只一个首打（首 {len(首)} / 重 {len(重)}）")
    if ds:
        线(对拍表(ds[0], ds[1]), "HTTP 首打/重放同屏对拍")
    核 = _http_get(base, "/汇对核证?请求键=PAIR-K1")
    线(核.get("对数") == 1 and 核.get("合并键有无") is True and 核.get("核对位") == "通过",
        f"HTTP 核证 PAIR-K1：对数={核.get('对数')} 合并键有无={核.get('合并键有无')} 核位={核.get('核对位')}")
    st, d = _http_post(base, "/抽合并键", {"请求键": "PAIR-K1"})
    线(st == 200, "HTTP 抽键完成")
    st, d = _http_post(base, "/同键成对", {"请求键": "PAIR-K1"})
    线(st == 400 and d.get("错码") == "合并键空", f"HTTP 抽键再放当场红：status={st} 错码={d.get('错码')}")
    print("\n" + ("=" * 64))
    if 失败:
        print(f"{红灯}HTTP 对撞验收失败 {len(失败)} 项{重置}")
        return 1
    print(f"{绿灯}HTTP 同键对撞验收通过{重置}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="桥纽 07 同键对打对撞")
    ap.add_argument("--http", default="", help="在线服务基址，如 http://127.0.0.1:12700；缺省走直连模块模式")
    ap.add_argument("--数据目录", default="", help="直连模式的数据目录（缺省用临时目录）")
    args = ap.parse_args()
    if args.http:
        return http模式(args.http)
    if args.数据目录:
        目录 = Path(args.数据目录)
        目录.mkdir(parents=True, exist_ok=True)
    else:
        目录 = Path(tempfile.mkdtemp(prefix="bridgenub-对撞-"))
    return 直连模式(目录)


if __name__ == "__main__":
    raise SystemExit(main())
