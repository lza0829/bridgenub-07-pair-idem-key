"""验收 07：同请求键汇对恒一。

覆盖：
- 首打成功核到合并键四元组（请求键/合并键/对号/甲端/乙端），合并键前缀「并对」、桥纽签发；
- 同键重放与首打对号/甲乙端/合并键完全一致，同键对数恒一；
- 连点同键不冒充异键；异键新开才许新对号；邻键合并键禁串；
- 合并键号禁止手填（客户端塞 合并键 一律以桥纽签发为准）；
- 真双线程同键对撞只许一活对，败方空手（不物化新对）；
- 流水按 PAIR-K1 过滤；联通屏同源核证（/汇对核证、/桥纽核、/总览 同一张对端口账）。
"""
from __future__ import annotations

import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.modules import 桥纽栈, 对端幂等键 as D


def 备库(tmp_path: Path):
    """在临时目录开一套干净库并完成基础播种，返回连接。"""
    import app.db as dbmod

    dbmod.数据目录 = tmp_path
    dbmod.库路径 = tmp_path / "桥纽.db"
    c = dbmod.连接()
    桥纽栈.初始化(c)
    D.初始化汇对(c)
    桥纽栈.演示清台(c)  # 播种 域甲/域乙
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


# ---------------------------------------------------------------- 首打/重放

def test_首打核到合并键四元组(tmp_path):
    c = 备库(tmp_path)
    r = D.同键汇对(c, "PAIR-K1")
    assert r["首打"] is True
    assert r["命中"] == "首成"
    assert r["请求键"] == "PAIR-K1"
    assert r["合并键"].startswith("并对-")
    assert len(r["合并键"]) > len("并对-")
    assert r["对号"].startswith("对-")
    assert r["甲端"] and r["乙端"] and r["甲端"] != r["乙端"]
    # 索引侧封印一行，对端口物化一行——不是两份对。
    assert c.execute("SELECT COUNT(*) FROM 并对索引 WHERE 请求键='PAIR-K1'").fetchone()[0] == 1
    assert c.execute("SELECT COUNT(*) FROM 对端口").fetchone()[0] == 1
    印 = c.execute("SELECT * FROM 并对索引 WHERE 请求键='PAIR-K1'").fetchone()
    assert 印["合并键"] == r["合并键"]
    assert 印["对号"] == r["对号"]
    assert 印["甲端"] == r["甲端"] and 印["乙端"] == r["乙端"]
    c.close()


def test_同键重放与首打同值且恒一(tmp_path):
    c = 备库(tmp_path)
    首 = D.同键汇对(c, "PAIR-K1")
    for _ in range(3):  # 连打两发以上
        重 = D.同键汇对(c, "PAIR-K1")
        assert 重["首打"] is False
        assert 重["命中"] == "重放"
        assert (重["请求键"], 重["合并键"], 重["对号"], 重["甲端"], 重["乙端"]) == (
            首["请求键"], 首["合并键"], 首["对号"], 首["甲端"], 首["乙端"]
        )
    assert c.execute("SELECT COUNT(*) FROM 并对索引 WHERE 请求键='PAIR-K1'").fetchone()[0] == 1
    assert c.execute("SELECT COUNT(*) FROM 对端口").fetchone()[0] == 1
    核 = D.核证(c, "PAIR-K1")
    assert 核["合并键有无"] is True
    assert 核["对数"] == 1
    assert 核["一致"] is True and 核["核对位"] == "通过"
    c.close()


def test_连点同键不冒充异键_异键新开新对号(tmp_path):
    c = 备库(tmp_path)
    k1a = D.同键汇对(c, "PAIR-K1")
    k1b = D.同键汇对(c, "PAIR-K1")  # 连点同键
    assert k1b["对号"] == k1a["对号"]
    k2 = D.同键汇对(c, "PAIR-K2")  # 异键新开
    assert k2["首打"] is True
    assert k2["对号"] != k1a["对号"]
    assert k2["合并键"] != k1a["合并键"]
    assert k2["甲端"] != k1a["甲端"] and k2["乙端"] != k1a["乙端"]
    assert c.execute("SELECT COUNT(*) FROM 对端口").fetchone()[0] == 2
    # 再回 PAIR-K1 仍是首打那一对。
    k1c = D.同键汇对(c, "PAIR-K1")
    assert k1c["对号"] == k1a["对号"]
    assert c.execute("SELECT COUNT(*) FROM 对端口").fetchone()[0] == 2
    c.close()


def test_邻键合并键禁串(tmp_path):
    c = 备库(tmp_path)
    a = D.同键汇对(c, "PAIR-K1")
    b = D.同键汇对(c, "PAIR-K1-邻")
    核a = D.核证(c, "PAIR-K1")
    核b = D.核证(c, "PAIR-K1-邻")
    assert 核a["合并键"] == a["合并键"] and 核a["对号"] == a["对号"]
    assert 核b["合并键"] == b["合并键"] and 核b["对号"] == b["对号"]
    assert 核a["合并键"] != 核b["合并键"]
    assert 核a["甲端"] == a["甲端"] and 核b["甲端"] == b["甲端"]
    # 用 K1 的键去对 K2 的对号空间，绝不能读到邻键甲乙端。
    assert 核a["甲端"] != 核b["甲端"]
    c.close()


def test_合并键号禁止手填_HTTP(client):
    r = client.post(
        "/同键成对",
        json={"请求键": "PAIR-K1", "合并键": "并对-手填假货-999", "合并键号": "手填"},
    )
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["请求键"] == "PAIR-K1"
    assert d["合并键"].startswith("并对-")
    assert d["合并键"] != "并对-手填假货-999"
    # 库里封印以桥纽签发值为准。
    列 = client.get("/同键汇对").json()["记录"]
    行 = [x for x in 列 if x["请求键"] == "PAIR-K1"][0]
    assert 行["合并键"] == d["合并键"]
    assert 行["合并键"] != "并对-手填假货-999"
    # 空请求键拦红，错码可机读。
    bad = client.post("/同键成对", json={"请求键": "   "})
    assert bad.status_code == 400
    assert bad.json()["错码"] == "请求键空"


# ---------------------------------------------------------------- 真双线程对撞

def test_真双线程同键对撞败方空手(tmp_path):
    c = 备库(tmp_path)
    import app.db as dbmod

    结果: list[tuple[str, object]] = []
    锁 = threading.Lock()
    屏障 = threading.Barrier(2)

    def 对打():
        屏障.wait(timeout=10)  # 两线程同时开打
        tc = dbmod.连接()
        try:
            try:
                r = D.同键汇对(tc, "PAIR-K1")
                with 锁:
                    结果.append(("ok", r))
            except Exception as e:  # 对撞下也不应有漏网异常
                with 锁:
                    结果.append(("err", e))
        finally:
            tc.close()

    t1 = threading.Thread(target=对打, name="对打-甲")
    t2 = threading.Thread(target=对打, name="对打-乙")
    t1.start(); t2.start(); t1.join(15); t2.join(15)
    assert not t1.is_alive() and not t2.is_alive()
    assert len(结果) == 2
    assert all(k == "ok" for k, _ in 结果), [repr(x) for x in 结果]
    rs = [r for k, r in 结果 if k == "ok"]
    首 = [r for r in rs if r["首打"] is True]
    重 = [r for r in rs if r["首打"] is False]
    assert len(首) == 1 and len(重) == 1  # 只许一个首打
    甲, 乙 = 首[0], 重[0]
    # 败方拿到的是同一封印的重放，自己没有物化任何新对。
    assert 乙["命中"] == "重放"
    assert (乙["合并键"], 乙["对号"], 乙["甲端"], 乙["乙端"]) == (
        甲["合并键"], 甲["对号"], 甲["甲端"], 甲["乙端"]
    )
    assert c.execute("SELECT COUNT(*) FROM 并对索引 WHERE 请求键='PAIR-K1'").fetchone()[0] == 1
    assert c.execute("SELECT COUNT(*) FROM 对端口").fetchone()[0] == 1  # 两活对四端口？不许
    c.close()


# ---------------------------------------------------------------- 流水与同源核证

def test_流水按PAIRK1过滤(tmp_path):
    c = 备库(tmp_path)
    D.同键汇对(c, "PAIR-K1")
    D.同键汇对(c, "PAIR-K1")
    D.同键汇对(c, "PAIR-K2")
    流 = D.读流水(c, "PAIR-K1")
    assert len(流) >= 2
    assert all(x["请求键"] == "PAIR-K1" for x in 流)
    事件 = [x["事件"] for x in 流]
    assert "首打" in 事件 and "重放" in 事件
    全 = D.读流水(c)
    assert any(x["请求键"] == "PAIR-K2" for x in 全)
    assert not any(x["请求键"] == "PAIR-K2" for x in 流)
    c.close()


def test_联通屏对数与核证同源_HTTP(client):
    r1 = client.post("/同键成对", json={"请求键": "PAIR-K1"})
    assert r1.status_code == 200, r1.text
    r2 = client.post("/同键成对", json={"请求键": "PAIR-K1"})
    assert r2.status_code == 200
    d1, d2 = r1.json(), r2.json()
    assert (d1["对号"], d1["甲端"], d1["乙端"]) == (d2["对号"], d2["甲端"], d2["乙端"])

    核 = client.get("/汇对核证", params={"请求键": "PAIR-K1"}).json()
    assert 核["请求键"] == "PAIR-K1"
    assert 核["合并键有无"] is True
    assert 核["对数"] == 1  # 同键下对数大于一即红
    assert 核["对号"] == d1["对号"]
    assert 核["甲端"] == d1["甲端"] and 核["乙端"] == d1["乙端"]

    # 联通屏顶部格的「对数」与桥纽核/汇对核证同一张 对端口 账，禁止前端本地加减。
    总览 = client.get("/总览").json()
    assert 总览["对数"] == client.get("/对端口").json().__len__() == 1
    桥核 = client.get("/桥纽核").json()
    assert 桥核["总览"]["对数"] == 总览["对数"]
    assert 桥核["汇对"]["键数"] == 1
    assert 桥核["汇对"]["记录"][0]["请求键"] == "PAIR-K1"
    assert 桥核["汇对"]["记录"][0]["合并键"] == d1["合并键"]

    流 = client.get("/并对流水", params={"请求键": "PAIR-K1"}).json()
    assert all(x["请求键"] == "PAIR-K1" for x in 流)
    assert {x["事件"] for x in 流} >= {"首打", "重放"}
