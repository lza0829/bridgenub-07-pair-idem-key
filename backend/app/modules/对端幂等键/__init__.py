"""对端幂等键（bridgenub 07 · pair-idem-key）。

同请求键汇对恒一契约
====================
客户端带着请求键（如 ``PAIR-K1``）连打成对：

* 同一请求键在网域袋上**只许汇成一活对、一对甲乙端**——
  ``对端口`` 物化且仅物化一行，请求索引侧封印表 ``并对索引`` 至多一行。
* 首打成功必须能核到合并键四元组：``请求键 / 合并键 / 对号 / 甲端 / 乙端``。
* 合并键由桥纽生成，键前缀 ``并对``，**禁止客户端手填**。
* 同键重放原样返回首打的对号与甲乙端；没合并键却冒第二对即错。
* 同键真双线程对撞只许一活对，败方空手（不物化任何新对）。
* 半截首打「甲已落、合并键半写未提交」的残态，拉起核收后同键再放一律拦红，
  错码 ``合并键空``，禁生第二对。
* 抽掉合并键再放当场红（错码 ``合并键空``）；补回正常汇对袋封印后同键汇对恒一绿。
* 邻键合并键禁串；异键新开才许新对号。

合并键封印只落在**请求索引侧**（``并对索引``），``对端口`` 只存唯一物化对；
索引是封印账、不是第二份对，杜绝「索引和对端口各长一对」。

料袋
----
* ``fixtures/pair_merge_hit/袋.json``：正常汇对袋（完整封印，键 ``PAIR-K1``）。
* ``fixtures/pair_merge_torn/袋.json``：半截半写袋（甲已落、记账未提交，
  键 ``PAIR-K1-TORN``，与正常袋分键）。
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import uuid
from pathlib import Path
from typing import Any

from app.modules import 桥纽栈

#: 合并键统一前缀（键前缀「并对」）。
合并键前缀 = "并对"
#: 拦红错码：合并键空（半写 / 抽离 / 残缺）。
错码_合并键空 = "合并键空"
#: 拦红错码：封印与对端口不一致（邻键串印）。
错码_串封印 = "邻键串封印"
#: 拦红错码：请求键为空。
错码_请求键空 = "请求键空"

态_成 = "成"        # 封印完整已提交
态_半 = "半"        # 合并键半写未提交（料袋注入的崩溃残态）
态_半截 = "半截"    # 拉起核收后认定的阻断态
态_抽 = "抽"        # 合并键被抽离（抽键再放演练）

#: 进程内关键区串行锁：同进程真双线程对撞时，一方走完提交另一方才进；
#: 跨进程/跨连接仍由 并对索引 请求键 PRIMARY KEY 与 SQLite IMMEDIATE 兜底。
_键锁 = threading.Lock()


class 汇对异常(桥纽栈.桥纽异常):
    """同键汇对业务拦截；``错码`` 供桥纽核/HTTP 与脚本红判读。"""

    def __init__(self, 消息: str, 错码: str = ""):
        super().__init__(消息)
        self.错码 = 错码 or 消息


# ----------------------------------------------------------------  schema

def 初始化汇对(c: sqlite3.Connection) -> None:
    """建请求索引侧封印表与流水表（幂等；含旧库补列迁移）。"""
    c.executescript(
        """
CREATE TABLE IF NOT EXISTS 并对索引 (
  请求键 TEXT PRIMARY KEY,
  合并键 TEXT NOT NULL DEFAULT '',
  半写键 TEXT NOT NULL DEFAULT '',
  对号 TEXT NOT NULL DEFAULT '',
  甲端 TEXT NOT NULL DEFAULT '',
  乙端 TEXT NOT NULL DEFAULT '',
  甲域 TEXT NOT NULL DEFAULT '域甲',
  乙域 TEXT NOT NULL DEFAULT '域乙',
  态 TEXT NOT NULL DEFAULT '成',
  来源袋 TEXT NOT NULL DEFAULT '',
  记时 TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS 索引_合并键唯
  ON 并对索引(合并键) WHERE 合并键 <> '';
CREATE TABLE IF NOT EXISTS 并对流水 (
  流水号 TEXT PRIMARY KEY,
  请求键 TEXT NOT NULL,
  合并键 TEXT NOT NULL DEFAULT '',
  对号 TEXT NOT NULL DEFAULT '',
  事件 TEXT NOT NULL,
  结果 TEXT NOT NULL,
  详情 TEXT NOT NULL DEFAULT '',
  记时 TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS 流水_请求键 ON 并对流水(请求键);
"""
    )
    # 旧库补列（ scaffolding 早期库可能没有 半写键 ）。
    列 = {r["name"] for r in c.execute("PRAGMA table_info(并对索引)").fetchall()}
    if "半写键" not in 列:
        c.execute("ALTER TABLE 并对索引 ADD COLUMN 半写键 TEXT NOT NULL DEFAULT ''")
    c.commit()


def 记流水(
    c: sqlite3.Connection,
    请求键: str,
    合并键: str,
    对号: str,
    事件: str,
    结果: str,
    详情: str = "",
) -> None:
    """写一条同键流水（调用方持有事务，不自行 commit）。"""
    c.execute(
        "INSERT INTO 并对流水(流水号,请求键,合并键,对号,事件,结果,详情,记时)"
        " VALUES(?,?,?,?,?,?,?,?)",
        (
            f"流-{uuid.uuid4().hex[:12]}",
            请求键,
            合并键 or "",
            对号 or "",
            事件,
            结果,
            详情,
            桥纽栈.现在(),
        ),
    )


# ----------------------------------------------------------------  键与袋

def 新合并键() -> str:
    """桥纽签发合并键：前缀 ``并对`` + 随机段；禁止手填。"""
    return f"{合并键前缀}-{uuid.uuid4().hex[:16]}"


def 料袋根目录() -> Path:
    """料袋根：``料袋目录`` 环境变量 > ``预置目录`` > 仓库 fixtures。"""
    p = os.environ.get("料袋目录") or os.environ.get("预置目录")
    if p:
        return Path(p)
    try:
        from app.db import 预置目录 as 默认预置

        return Path(默认预置)
    except Exception:  # pragma: no cover - 脱离 app 包直跑脚本时兜底
        return Path(__file__).resolve().parents[4] / "fixtures"


def 解析袋目录(袋名或路径: str) -> Path:
    """把袋名（``pair_merge_hit``）或显式目录路径解析成料袋目录。"""
    s = str(袋名或路径 or "pair_merge_hit").strip()
    直 = Path(s)
    if 直.is_dir():
        return 直.resolve()
    根 = 料袋根目录()
    袋目录 = 根 / s
    if 袋目录.is_dir():
        return 袋目录.resolve()
    # 允许传袋.json 全路径或其上级。
    if 直.is_file() and 直.name.endswith(".json"):
        return 直.parent.resolve()
    raise 汇对异常(f"料袋不存在:{s}", "料袋缺失")


def 载入料袋(c: sqlite3.Connection, 袋名或路径: str = "pair_merge_hit") -> dict[str, Any]:
    """载入 pair_merge_hit / pair_merge_torn 料袋。

    正常袋记录 → 完整封印（态=成）+ 唯一对端口物化；
    半截袋记录 → 只落已物化的对端口（甲已落），索引留空合并键、态=半，
    半写键原样保存在 ``半写键`` 列作证。整袋一个事务。
    """
    袋目录 = 解析袋目录(袋名或路径)
    袋文件 = 袋目录 / "袋.json"
    if not 袋文件.is_file():
        raise 汇对异常(f"料袋缺袋.json:{袋目录}", "料袋缺失")
    料 = json.loads(袋文件.read_text(encoding="utf-8"))
    记录 = 料.get("记录") or []
    报告: dict[str, Any] = {
        "袋名": 料.get("袋名", 袋目录.name),
        "路径": str(袋目录),
        "载入": len(记录),
        "完整封印": 0,
        "半截半写": 0,
        "键": [],
    }
    with _键锁:
        c.execute("BEGIN IMMEDIATE")
        try:
            初始化汇对(c)
            for r in 记录:
                请求键 = str(r.get("请求键", "")).strip()
                if not 请求键:
                    raise 汇对异常("料袋记录缺请求键", "料袋残缺")
                甲域 = str(r.get("甲域", "域甲"))
                乙域 = str(r.get("乙域", "域乙"))
                # 对端口、网域袋同改：域袋缺失则同事务补活域。
                for 域号, 域名 in (
                    (甲域, r.get("甲域名", f"业务域{甲域}")),
                    (乙域, r.get("乙域名", f"旁路域{乙域}")),
                ):
                    c.execute(
                        "INSERT OR IGNORE INTO 网域袋(域号,名,态,入册时) VALUES(?,?,?,?)",
                        (域号, 域名, "活", 桥纽栈.现在()),
                    )
                对号 = str(r.get("对号", "")).strip() or 桥纽栈.新号("对")
                甲端 = str(r.get("甲端", "")).strip()
                乙端 = str(r.get("乙端", "")).strip()
                ts = 桥纽栈.现在()
                半写 = bool(r.get("半写")) or (r.get("记账已提交") is False and not r.get("封印完整", False))
                c.execute(
                    "INSERT INTO 对端口(对号,甲端,乙端,甲域,乙域,态,成对时)"
                    " VALUES(?,?,?,?,?,?,?) "
                    "ON CONFLICT(对号) DO UPDATE SET 甲端=excluded.甲端,"
                    "乙端=excluded.乙端,甲域=excluded.甲域,乙域=excluded.乙域,"
                    "态='活',成对时=excluded.成对时",
                    (对号, 甲端, 乙端, 甲域, 乙域, "活", ts),
                )
                if 半写:
                    半写键 = str(r.get("半写合并键", r.get("合并键", "")))
                    c.execute(
                        "INSERT INTO 并对索引(请求键,合并键,半写键,对号,甲端,乙端,甲域,乙域,态,来源袋,记时)"
                        " VALUES(?,?,?,?,?,?,?,?,?,?,?) "
                        "ON CONFLICT(请求键) DO UPDATE SET 合并键='',半写键=excluded.半写键,"
                        "对号=excluded.对号,甲端=excluded.甲端,乙端=excluded.乙端,"
                        "甲域=excluded.甲域,乙域=excluded.乙域,态='半',来源袋=excluded.来源袋,记时=excluded.记时",
                        (请求键, "", 半写键, 对号, 甲端, 乙端, 甲域, 乙域, 态_半, 报告["袋名"], ts),
                    )
                    记流水(c, 请求键, "", 对号, "料袋半载", "红", "合并键半写未提交，甲端已落对端口")
                    报告["半截半写"] += 1
                else:
                    合并键 = str(r.get("合并键", "")).strip() or 新合并键()
                    if not 合并键.startswith(合并键前缀):
                        # 料袋里的正规封印也必须带「并对」前缀。
                        合并键 = f"{合并键前缀}-{合并键}"
                    c.execute(
                        "INSERT INTO 并对索引(请求键,合并键,半写键,对号,甲端,乙端,甲域,乙域,态,来源袋,记时)"
                        " VALUES(?,?,?,?,?,?,?,?,?,?,?) "
                        "ON CONFLICT(请求键) DO UPDATE SET 合并键=excluded.合并键,半写键='',"
                        "对号=excluded.对号,甲端=excluded.甲端,乙端=excluded.乙端,"
                        "甲域=excluded.甲域,乙域=excluded.乙域,态='成',来源袋=excluded.来源袋,记时=excluded.记时",
                        (请求键, 合并键, "", 对号, 甲端, 乙端, 甲域, 乙域, 态_成, 报告["袋名"], ts),
                    )
                    记流水(c, 请求键, 合并键, 对号, "料袋载入", "绿", "正常汇对袋完整封印")
                    报告["完整封印"] += 1
                报告["键"].append(请求键)
            c.commit()
        except Exception:
            c.rollback()
            raise
    return 报告


# ----------------------------------------------------------------  拉起核收

def _空封印阻断(行: sqlite3.Row) -> bool:
    return 行["态"] in (态_半, 态_半截, 态_抽) or not (行["合并键"] or "")


def 拉起核收(c: sqlite3.Connection) -> dict[str, Any]:
    """启动/拉起核收：认定半写残态为阻断墓碑，清点孤儿对与串印。

    半写未提交的键被置为 ``半截``；此后同键 ``同键汇对`` 一律抛
    ``合并键空``，绝不允许补出第二对。重复拉起幂等。
    """
    初始化汇对(c)
    报告: dict[str, Any] = {"阻断键": [], "半截转正": [], "孤儿对": [], "串印问题": []}
    with _键锁:
        c.execute("BEGIN IMMEDIATE")
        try:
            for 行 in c.execute("SELECT * FROM 并对索引").fetchall():
                if _空封印阻断(行):
                    报告["阻断键"].append(
                        {"请求键": 行["请求键"], "态": 行["态"], "对号": 行["对号"],
                         "半写键": 行["半写键"] or ""}
                    )
                    if 行["态"] == 态_半:
                        c.execute("UPDATE 并对索引 SET 态=? WHERE 请求键=?", (态_半截, 行["请求键"]))
                        报告["半截转正"].append(行["请求键"])
                        记流水(
                            c, 行["请求键"], 行["合并键"] or 行["半写键"], 行["对号"],
                            "拉起核收", "红", "合并键半写未提交：立阻断墓碑，同键禁第二对",
                        )
                elif 行["态"] == 态_成:
                    对 = c.execute(
                        "SELECT * FROM 对端口 WHERE 对号=?", (行["对号"],)
                    ).fetchone()
                    if (
                        not 对
                        or 对["甲端"] != 行["甲端"]
                        or 对["乙端"] != 行["乙端"]
                        or 对["态"] != "活"
                    ):
                        问题 = f"键{行['请求键']}封印{行['合并键']}与对端口{行['对号']}不一致"
                        报告["串印问题"].append(问题)
                        记流水(c, 行["请求键"], 行["合并键"], 行["对号"], "拉起串印", "红", 问题)
            for 对 in c.execute(
                "SELECT p.* FROM 对端口 p LEFT JOIN 并对索引 i ON i.对号=p.对号 "
                "WHERE i.对号 IS NULL"
            ).fetchall():
                报告["孤儿对"].append({"对号": 对["对号"], "甲端": 对["甲端"], "乙端": 对["乙端"]})
            c.commit()
        except Exception:
            c.rollback()
            raise
    return 报告


# ----------------------------------------------------------------  汇对主链

def _响应(
    请求键: str, 合并键: str, 对号: str, 甲端: str, 乙端: str, 首打: bool, 命中: str,
    c: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    d = {
        "请求键": 请求键,
        "合并键": 合并键,
        "对号": 对号,
        "甲端": 甲端,
        "乙端": 乙端,
        "首打": 首打,
        "命中": 命中,
    }
    if c is not None:
        d["总览"] = 桥纽栈.总览(c)
    return d


def _命中旧印(c: sqlite3.Connection, 行: sqlite3.Row, 请求键: str) -> dict[str, Any]:
    """同键已有索引行：要么原样重放，要么拦红（绝不新物化）。"""
    if _空封印阻断(行):
        详情 = "合并键空（半写未提交或已抽离），禁第二对"
        try:
            记流水(
                c, 请求键, 行["合并键"] or 行["半写键"], 行["对号"],
                "重放拦截", "红", 详情,
            )
            c.commit()
        except Exception:
            c.rollback()
        raise 汇对异常(f"请求键 {请求键}：{详情}", 错码_合并键空)

    对 = c.execute("SELECT * FROM 对端口 WHERE 对号=?", (行["对号"],)).fetchone()
    if (
        not 对
        or 对["甲端"] != 行["甲端"]
        or 对["乙端"] != 行["乙端"]
        or 对["态"] != "活"
    ):
        详情 = "合并键封印与对端口甲乙端不一致，疑邻键串印"
        try:
            记流水(c, 请求键, 行["合并键"], 行["对号"], "重放串印", "红", 详情)
            c.commit()
        except Exception:
            c.rollback()
        raise 汇对异常(f"请求键 {请求键}：{详情}", 错码_串封印)

    记流水(c, 请求键, 行["合并键"], 行["对号"], "重放", "绿", "同键重放：对号甲乙端与首打一致")
    c.commit()
    return _响应(
        请求键, 行["合并键"], 行["对号"], 行["甲端"], 行["乙端"],
        False, "重放", c,
    )


def 同键汇对(
    c: sqlite3.Connection,
    请求键: str,
    甲域: str = "域甲",
    乙域: str = "域乙",
) -> dict[str, Any]:
    """同请求键汇对：首打成一活对一封印；重放原样返回；残态/抽键拦红。

    这是 HTTP ``POST /同键成对`` 与 ``scripts/同键对打对撞.py`` 共用的主链。
    """
    请求键 = str(请求键 or "").strip()
    if not 请求键:
        raise 汇对异常("请求键为空，不许汇对", 错码_请求键空)
    甲域 = str(甲域 or "域甲").strip()
    乙域 = str(乙域 or "域乙").strip()

    with _键锁:
        c.execute("BEGIN IMMEDIATE")
        try:
            行 = c.execute(
                "SELECT * FROM 并对索引 WHERE 请求键=?", (请求键,)
            ).fetchone()
            if 行 is not None:
                return _命中旧印(c, 行, 请求键)

            for 域号 in (甲域, 乙域):
                域 = c.execute("SELECT * FROM 网域袋 WHERE 域号=?", (域号,)).fetchone()
                if not 域:
                    raise 汇对异常(f"网域袋无此域:{域号}", "网域缺袋")
                if 域["态"] != "活":
                    raise 汇对异常(f"网域非活不可成对:{域号}", "网域冻")

            合并键 = 新合并键()  # 桥纽签发；调用方无法手填
            对号 = 桥纽栈.新号("对")
            甲端 = f"veth-{对号[-6:]}-a"
            乙端 = f"veth-{对号[-6:]}-b"
            ts = 桥纽栈.现在()

            # 先落请求索引侧封印（请求键 PK、合并键唯一），再物化唯一对端口行；
            # 同一事务提交，不会出现「甲已落、账未记」的真半写。
            c.execute(
                "INSERT INTO 并对索引(请求键,合并键,半写键,对号,甲端,乙端,甲域,乙域,态,来源袋,记时)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (请求键, 合并键, "", 对号, 甲端, 乙端, 甲域, 乙域, 态_成, "", ts),
            )
            c.execute(
                "INSERT INTO 对端口(对号,甲端,乙端,甲域,乙域,态,成对时)"
                " VALUES(?,?,?,?,?,?,?)",
                (对号, 甲端, 乙端, 甲域, 乙域, "活", ts),
            )
            记流水(c, 请求键, 合并键, 对号, "首打", "绿", "首打成功：合并键四元组落封印")
            c.commit()
            return _响应(请求键, 合并键, 对号, 甲端, 乙端, True, "首成", c)
        except sqlite3.IntegrityError:
            # 跨进程/跨连接同键对撞：唯一约束落败，转去读已提交的首打封印。
            c.rollback()
            行 = c.execute(
                "SELECT * FROM 并对索引 WHERE 请求键=?", (请求键,)
            ).fetchone()
            if 行 is not None:
                return _命中旧印(c, 行, 请求键)
            raise
        except 汇对异常:
            c.rollback()
            raise
        except Exception:
            c.rollback()
            raise


# ----------------------------------------------------------------  抽键 / 补封

def 抽合并键(c: sqlite3.Connection, 请求键: str) -> dict[str, Any]:
    """抽掉某请求键的合并键封印（演练「抽键再放」）；对端口物化保留。"""
    请求键 = str(请求键 or "").strip()
    with _键锁:
        c.execute("BEGIN IMMEDIATE")
        try:
            行 = c.execute("SELECT * FROM 并对索引 WHERE 请求键=?", (请求键,)).fetchone()
            if 行 is None:
                raise 汇对异常(f"无请求键封印:{请求键}", "无索引")
            原键 = 行["合并键"] or ""
            c.execute(
                "UPDATE 并对索引 SET 合并键='', 态=? WHERE 请求键=?",
                (态_抽, 请求键),
            )
            记流水(c, 请求键, 原键, 行["对号"], "抽键", "红", "合并键已抽离，再放应拦红")
            c.commit()
            return {"请求键": 请求键, "抽后合并键": "", "原合并键": 原键, "对号": 行["对号"], "态": 态_抽}
        except Exception:
            c.rollback()
            raise


def 补回封印(c: sqlite3.Connection, 请求键: str, 合并键: str = "") -> dict[str, Any]:
    """把抽离的合并键按首打原值补回（测试/演练修复，非客户端手填入口）。"""
    请求键 = str(请求键 or "").strip()
    with _键锁:
        c.execute("BEGIN IMMEDIATE")
        try:
            行 = c.execute("SELECT * FROM 并对索引 WHERE 请求键=?", (请求键,)).fetchone()
            if 行 is None:
                raise 汇对异常(f"无请求键封印:{请求键}", "无索引")
            键 = str(合并键 or 行["半写键"] or 新合并键()).strip()
            if not 键.startswith(合并键前缀):
                键 = f"{合并键前缀}-{键}"
            c.execute(
                "UPDATE 并对索引 SET 合并键=?, 态=? WHERE 请求键=?",
                (键, 态_成, 请求键),
            )
            记流水(c, 请求键, 键, 行["对号"], "补封", "绿", "合并键补回，同键汇对恒一")
            c.commit()
            return {"请求键": 请求键, "合并键": 键, "对号": 行["对号"], "态": 态_成}
        except Exception:
            c.rollback()
            raise


# ----------------------------------------------------------------  核证 / 流水

def 核证(c: sqlite3.Connection, 请求键: str) -> dict[str, Any]:
    """桥纽核回单键：请求键、合并键有无、同键对数、甲乙端、一致性。"""
    请求键 = str(请求键 or "").strip()
    空 = {
        "请求键": 请求键, "合并键": "", "合并键有无": False, "对数": 0,
        "总对数": _总对数(c), "对号": "", "甲端": "", "乙端": "",
        "态": "无", "一致": False, "核对位": "红", "问题": ["无此请求键封印"],
    }
    try:
        行 = c.execute("SELECT * FROM 并对索引 WHERE 请求键=?", (请求键,)).fetchone()
    except sqlite3.OperationalError:
        return 空
    if 行 is None:
        return 空
    对数 = c.execute(
        "SELECT COUNT(*) FROM 对端口 WHERE 对号=?", (行["对号"],)
    ).fetchone()[0]
    对 = c.execute("SELECT * FROM 对端口 WHERE 对号=?", (行["对号"],)).fetchone()
    合并键有无 = bool(行["合并键"]) and 行["态"] == 态_成
    问题: list[str] = []
    if not 合并键有无:
        问题.append(f"合并键空（态={行['态']}）")
    if 对数 != 1:
        问题.append(f"同键下对数={对数}，恒一应=1")
    if not 对:
        问题.append("对端口缺该对号")
    elif 对["甲端"] != 行["甲端"] or 对["乙端"] != 行["乙端"]:
        问题.append("对端口甲乙端与封印不符")
    elif 对["态"] != "活":
        问题.append(f"对态={对['态']}非活")
    一致 = not 问题
    return {
        "请求键": 请求键,
        "合并键": 行["合并键"] or "",
        "合并键有无": 合并键有无,
        "对数": 对数,
        "总对数": _总对数(c),
        "对号": 行["对号"],
        "甲端": 行["甲端"],
        "乙端": 行["乙端"],
        "态": 行["态"],
        "一致": 一致,
        "核对位": "通过" if 一致 else "红",
        "问题": 问题,
    }


def _总对数(c: sqlite3.Connection) -> int:
    try:
        return c.execute("SELECT COUNT(*) FROM 对端口").fetchone()[0]
    except sqlite3.OperationalError:
        return 0


def 核证全量(c: sqlite3.Connection) -> dict[str, Any]:
    """桥纽核用：全部请求键的核证结果 + 阻断清单。"""
    try:
        键行 = c.execute("SELECT 请求键 FROM 并对索引 ORDER BY rowid").fetchall()
    except sqlite3.OperationalError:
        return {"键数": 0, "记录": [], "阻断": [], "总对数": _总对数(c)}
    记录 = [核证(c, r["请求键"]) for r in 键行]
    return {
        "键数": len(记录),
        "记录": 记录,
        "阻断": [r["请求键"] for r in 记录 if not r["一致"]],
        "总对数": _总对数(c),
    }


def 列封印(c: sqlite3.Connection) -> list[dict[str, Any]]:
    try:
        rows = c.execute("SELECT * FROM 并对索引 ORDER BY rowid").fetchall()
    except sqlite3.OperationalError:
        return []
    return [dict(r) for r in rows]


def 读流水(c: sqlite3.Connection, 请求键: str = "") -> list[dict[str, Any]]:
    """读并对流水；给了请求键就按键过滤（流水按 PAIR-K1 过滤）。"""
    try:
        if str(请求键 or "").strip():
            rows = c.execute(
                "SELECT * FROM 并对流水 WHERE 请求键=? ORDER BY rowid ASC",
                (str(请求键).strip(),),
            ).fetchall()
        else:
            rows = c.execute("SELECT * FROM 并对流水 ORDER BY rowid ASC LIMIT 500").fetchall()
    except sqlite3.OperationalError:
        return []
    return [dict(r) for r in rows]
