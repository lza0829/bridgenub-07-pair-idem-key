"""验收 07：抽掉合并键再放必须当场红；再同键汇对恒一绿。

料袋：
- fixtures/pair_merge_hit/  正常汇对袋（PAIR-K1 完整封印）；
- 本文件围绕「先抽键再放红 → 再载正常袋/补封 → 同键汇对恒一绿」编排。

红的判据不是 HTTP 200，而是：
1) 同键再放抛 汇对异常 且 错码 == 合并键空（HTTP 层为 400 + 顶层错码）；
2) 同键下对数仍为 1、对端口仍只有原来那一活对——绝不借重放冒第二对。
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.modules import 桥纽栈, 对端幂等键 as D

夹具根 = Path(__file__).resolve().parents[2] / "fixtures"
HIT袋 = 夹具根 / "pair_merge_hit"
TORN袋 = 夹具根 / "pair_merge_torn"

HIT键 = "并对-PAIR-K1-HIT-0001"
HIT对号 = "对-PAIRK1HIT0001"
HIT甲 = "veth-pk1hit-a"
HIT乙 = "veth-pk1hit-b"


def 备库(tmp_path: Path):
    import app.db as dbmod

    dbmod.数据目录 = tmp_path
    dbmod.库路径 = tmp_path / "桥纽.db"
    c = dbmod.连接()
    桥纽栈.初始化(c)
    D.初始化汇对(c)
    桥纽栈.演示清台(c)
    return c


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("数据目录", str(tmp_path))
    import app.db as dbmod
    from app import seed

    dbmod.数据目录 = Path(tmp_path)
    dbmod.库路径 = Path(tmp_path) / "桥纽.db"
    seed.初始化库()
    from app.main import app

    return TestClient(app)


# ---------------------------------------------------------------- 料袋

def test_正常汇对袋与半截袋分键():
    hit = json.loads((HIT袋 / "袋.json").read_text(encoding="utf-8"))
    torn = json.loads((TORN袋 / "袋.json").read_text(encoding="utf-8"))
    h, t = hit["记录"][0], torn["记录"][0]
    assert h["请求键"] == "PAIR-K1"
    assert t["请求键"] == "PAIR-K1-TORN"          # 分键：请求键不同
    assert h["合并键"] != t["半写合并键"]          # 合并键也不串
    assert h["对号"] != t["对号"]
    assert HIT袋.is_dir() and (HIT袋 / "袋.json").is_file()
    assert TORN袋.is_dir() and (TORN袋 / "袋.json").is_file()


def test_正常汇对袋首打四元组可核(tmp_path):
    c = 备库(tmp_path)
    rep = D.载入料袋(c, HIT袋)
    assert rep["袋名"] == "pair_merge_hit"
    assert rep["完整封印"] == 1 and rep["半截半写"] == 0
    核 = D.核证(c, "PAIR-K1")
    assert 核["请求键"] == "PAIR-K1"
    assert 核["合并键"] == HIT键
    assert 核["合并键有无"] is True
    assert 核["对号"] == HIT对号
    assert 核["甲端"] == HIT甲 and 核["乙端"] == HIT乙
    assert 核["对数"] == 1 and 核["一致"] is True
    对 = c.execute("SELECT * FROM 对端口 WHERE 对号=?", (HIT对号,)).fetchone()
    assert 对 is not None and 对["态"] == "活"
    c.close()


# ---------------------------------------------------------------- 抽键 → 红 → 复绿

def test_抽掉合并键再放当场红且不生第二对(tmp_path):
    c = 备库(tmp_path)
    D.载入料袋(c, HIT袋)
    assert D.核证(c, "PAIR-K1")["对数"] == 1

    抽 = D.抽合并键(c, "PAIR-K1")
    assert 抽["抽后合并键"] == "" and 抽["原合并键"] == HIT键

    with pytest.raises(D.汇对异常) as ei:
        D.同键汇对(c, "PAIR-K1")
    assert ei.value.错码 == D.错码_合并键空

    核 = D.核证(c, "PAIR-K1")
    assert 核["合并键有无"] is False
    assert 核["核对位"] == "红"
    assert "合并键空" in " ".join(核["问题"])
    # 关键：抽键再放不许冒出第二对 / 四端口。
    assert 核["对数"] == 1
    assert c.execute("SELECT COUNT(*) FROM 对端口").fetchone()[0] == 1
    assert c.execute("SELECT COUNT(*) FROM 并对索引 WHERE 请求键='PAIR-K1'").fetchone()[0] == 1
    流 = D.读流水(c, "PAIR-K1")
    assert any(x["事件"] == "抽键" and x["结果"] == "红" for x in 流)
    assert any(x["事件"] == "重放拦截" and x["结果"] == "红" for x in 流)
    c.close()


def test_再同键汇对恒一绿_对拍首打同值(tmp_path):
    c = 备库(tmp_path)
    D.载入料袋(c, HIT袋)
    首 = D.同键汇对(c, "PAIR-K1")  # 袋封印就位后的同键一放（重放语义）
    assert (首["合并键"], 首["对号"], 首["甲端"], 首["乙端"]) == (HIT键, HIT对号, HIT甲, HIT乙)

    D.抽合并键(c, "PAIR-K1")
    with pytest.raises(D.汇对异常) as ei:
        D.同键汇对(c, "PAIR-K1")
    assert ei.value.错码 == "合并键空"  # 先抽键再放红

    # 再载正常汇对袋（服务端料袋封印，非手填）→ 同键汇对恒一绿。
    rep = D.载入料袋(c, HIT袋)
    assert rep["完整封印"] == 1
    绿 = D.同键汇对(c, "PAIR-K1")
    assert 绿["命中"] == "重放"
    assert (绿["合并键"], 绿["对号"], 绿["甲端"], 绿["乙端"]) == (
        首["合并键"], 首["对号"], 首["甲端"], 首["乙端"]
    )
    核 = D.核证(c, "PAIR-K1")
    assert 核["一致"] is True and 核["核对位"] == "通过" and 核["对数"] == 1
    assert c.execute("SELECT COUNT(*) FROM 对端口").fetchone()[0] == 1
    c.close()


def test_补回原合并键后重放与首打同屏对拍(tmp_path):
    c = 备库(tmp_path)
    D.载入料袋(c, HIT袋)
    D.抽合并键(c, "PAIR-K1")
    with pytest.raises(D.汇对异常):
        D.同键汇对(c, "PAIR-K1")
    D.补回封印(c, "PAIR-K1", HIT键)  # 按首打原值补回
    r = D.同键汇对(c, "PAIR-K1")
    assert r["合并键"] == HIT键 and r["对号"] == HIT对号
    assert r["甲端"] == HIT甲 and r["乙端"] == HIT乙
    c.close()


# ---------------------------------------------------------------- HTTP 全链

def test_HTTP抽键再放红_再载袋复绿(client):
    r = client.post("/料袋载入", json={"袋名": "pair_merge_hit"})
    assert r.status_code == 200, r.text
    g = client.get("/汇对核证", params={"请求键": "PAIR-K1"}).json()
    assert g["合并键"] == HIT键 and g["对数"] == 1

    assert client.post("/抽合并键", json={"请求键": "PAIR-K1"}).status_code == 200

    red = client.post("/同键成对", json={"请求键": "PAIR-K1"})
    assert red.status_code == 400
    body = red.json()
    assert body["ok"] is False and body["错码"] == "合并键空"

    g2 = client.get("/汇对核证", params={"请求键": "PAIR-K1"}).json()
    assert g2["合并键有无"] is False and g2["对数"] == 1 and g2["核对位"] == "红"
    assert len(client.get("/对端口").json()) == 1  # 没冒第二对

    # 再载正常袋 → 当场转绿，重放四元组与袋中首打一致。
    assert client.post("/料袋载入", json={"袋名": "pair_merge_hit"}).status_code == 200
    ok = client.post("/同键成对", json={"请求键": "PAIR-K1"})
    assert ok.status_code == 200, ok.text
    d = ok.json()
    assert (d["请求键"], d["合并键"], d["对号"], d["甲端"], d["乙端"]) == (
        "PAIR-K1", HIT键, HIT对号, HIT甲, HIT乙
    )
    g3 = client.get("/汇对核证", params={"请求键": "PAIR-K1"}).json()
    assert g3["核对位"] == "通过" and g3["一致"] is True
