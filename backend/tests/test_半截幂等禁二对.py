"""验收 07：合并键半写未提交，拉起禁第二对。

模拟崩溃残态（pair_merge_torn 料袋）：
- 半截首打：甲端（及乙端/对号）已落入 对端口，但合并键半写、请求索引记账残缺（态=半、合并键空）；
- 拉起核收把残键立为阻断墓碑（态=半截）；
- 此后同键再放当场红（错码 合并键空），对端口始终只有已落的那一活对；
- 重启再拉起仍然禁二对（持久化）；
- 半写袋与正常汇对袋分键；阻断不波及异键——异键新开允许新对号可点验。
"""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.modules import 桥纽栈, 对端幂等键 as D

夹具根 = Path(__file__).resolve().parents[2] / "fixtures"
TORN袋 = 夹具根 / "pair_merge_torn"
TORN键 = "PAIR-K1-TORN"
TORN半写键 = "并对-PAIR-K1-TORN-半写"
TORN对号 = "对-PAIRK1TORN02"
TORN甲 = "veth-pk1torn-a"
TORN乙 = "veth-pk1torn-b"


def 备库(tmp_path: Path):
    import app.db as dbmod

    dbmod.数据目录 = tmp_path
    dbmod.库路径 = tmp_path / "桥纽.db"
    c = dbmod.连接()
    桥纽栈.初始化(c)
    D.初始化汇对(c)
    桥纽栈.演示清台(c)
    return c, dbmod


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


def test_半截首打甲已落_记账残缺(tmp_path):
    c, _ = 备库(tmp_path)
    rep = D.载入料袋(c, TORN袋)
    assert rep["袋名"] == "pair_merge_torn"
    assert rep["半截半写"] == 1 and rep["完整封印"] == 0

    对 = c.execute("SELECT * FROM 对端口 WHERE 对号=?", (TORN对号,)).fetchone()
    assert 对 is not None, "半截首打：对端物化必须已落"
    assert 对["甲端"] == TORN甲 and 对["乙端"] == TORN乙
    assert 对["态"] == "活" and 对["甲域"] == "域甲" and 对["乙域"] == "域乙"

    印 = c.execute("SELECT * FROM 并对索引 WHERE 请求键=?", (TORN键,)).fetchone()
    assert 印 is not None
    assert 印["态"] == D.态_半
    assert 印["合并键"] == ""                 # 正式封印空
    assert 印["半写键"] == TORN半写键          # 半写值留证
    assert 印["对号"] == TORN对号
    c.close()


def test_拉起核收立墓碑_同键禁第二对(tmp_path):
    c, _ = 备库(tmp_path)
    D.载入料袋(c, TORN袋)
    报告 = D.拉起核收(c)
    assert any(b["请求键"] == TORN键 and b["态"] == "半" for b in 报告["阻断键"])
    assert TORN键 in 报告["半截转正"]
    印 = c.execute("SELECT 态 FROM 并对索引 WHERE 请求键=?", (TORN键,)).fetchone()
    assert 印["态"] == D.态_半截

    前对数 = c.execute("SELECT COUNT(*) FROM 对端口").fetchone()[0]
    assert 前对数 == 1
    with pytest.raises(D.汇对异常) as ei:
        D.同键汇对(c, TORN键)
    assert ei.value.错码 == D.错码_合并键空
    # 重放未记账也不许拉起/放行第二对。
    assert c.execute("SELECT COUNT(*) FROM 对端口").fetchone()[0] == 1
    assert c.execute("SELECT COUNT(*) FROM 并对索引 WHERE 请求键=?", (TORN键,)).fetchone()[0] == 1

    核 = D.核证(c, TORN键)
    assert 核["合并键有无"] is False
    assert 核["对数"] == 1 and 核["核对位"] == "红"
    流 = D.读流水(c, TORN键)
    assert any(x["事件"] == "拉起核收" and x["结果"] == "红" for x in 流)
    assert any(x["事件"] == "重放拦截" and x["结果"] == "红" for x in 流)
    c.close()


def test_重启再拉起仍禁第二对(tmp_path):
    c, dbmod = 备库(tmp_path)
    D.载入料袋(c, TORN袋)
    D.拉起核收(c)
    c.close()  # 模拟进程退出、落盘

    c2 = dbmod.连接()  # 模拟拉起：新连接读同一库
    桥纽栈.初始化(c2)
    D.初始化汇对(c2)
    报告 = D.拉起核收(c2)
    assert any(b["请求键"] == TORN键 for b in 报告["阻断键"])
    with pytest.raises(D.汇对异常) as ei:
        D.同键汇对(c2, TORN键)
    assert ei.value.错码 == "合并键空"
    assert c2.execute("SELECT COUNT(*) FROM 对端口").fetchone()[0] == 1
    c2.close()


def test_半截阻断不波异键_异键新开新对号(tmp_path):
    c, _ = 备库(tmp_path)
    D.载入料袋(c, TORN袋)
    D.拉起核收(c)
    with pytest.raises(D.汇对异常):
        D.同键汇对(c, TORN键)

    新 = D.同键汇对(c, "PAIR-K-NEW")  # 异键新开允许
    assert 新["首打"] is True
    assert 新["对号"] != TORN对号
    assert 新["合并键"].startswith("并对-")
    assert c.execute("SELECT COUNT(*) FROM 对端口").fetchone()[0] == 2

    # 半残键依旧拦红，且与新键封印互不串。
    with pytest.raises(D.汇对异常):
        D.同键汇对(c, TORN键)
    核新 = D.核证(c, "PAIR-K-NEW")
    assert 核新["一致"] is True and 核新["对数"] == 1
    assert 核新["甲端"] != TORN甲
    c.close()


def test_HTTP半截袋拉起后同键当场红(client):
    r = client.post("/料袋载入", json={"袋名": "pair_merge_torn"})
    assert r.status_code == 200, r.text
    assert r.json()["半截半写"] == 1
    assert client.post("/拉起核收").status_code == 200

    red = client.post("/同键成对", json={"请求键": TORN键})
    assert red.status_code == 400
    assert red.json()["错码"] == "合并键空"

    核 = client.get("/汇对核证", params={"请求键": TORN键}).json()
    assert 核["合并键有无"] is False and 核["对数"] == 1 and 核["核对位"] == "红"

    桥核 = client.get("/桥纽核").json()
    assert TORN键 in 桥核["汇对"]["阻断"]
    # 已落的半截对仍在对端口屏上，甲乙端可点验。
    对行 = [x for x in client.get("/对端口").json() if x["对号"] == TORN对号][0]
    assert 对行["甲端"] == TORN甲 and 对行["乙端"] == TORN乙
