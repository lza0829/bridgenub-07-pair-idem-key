from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.db import 连接
from app.modules import 桥纽栈, 对端幂等键

api = APIRouter()


def 行(r):
    return dict(r) if r is not None else None


@api.get("/健康")
def 健康():
    return {"ok": True, "服务": "桥纽"}


@api.get("/总览")
def 总览():
    c = 连接()
    try:
        return 桥纽栈.总览(c)
    finally:
        c.close()


@api.get("/空桩")
def 空桩列表():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 空桩 ORDER BY 名").fetchall()]
    c.close()
    return rows


@api.get("/网域袋")
def 列域():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 网域袋 ORDER BY 入册时, 域号").fetchall()]
    c.close()
    return rows


@api.get("/对端口")
def 列对():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 对端口 ORDER BY 成对时 DESC").fetchall()]
    c.close()
    return rows


@api.get("/桥盘台")
def 列桥():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 桥盘台 ORDER BY 建时 DESC").fetchall()]
    c.close()
    return rows


@api.get("/挂缆单")
def 列缆():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 挂缆单 ORDER BY 挂时 DESC").fetchall()]
    c.close()
    return rows


@api.get("/通断试")
def 列试():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 通断试 ORDER BY 记时 DESC").fetchall()]
    c.close()
    return rows


@api.get("/拆缆账")
def 列拆():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 拆缆账 ORDER BY 记时 DESC").fetchall()]
    c.close()
    return rows


@api.get("/桥纽核")
def 核():
    c = 连接()
    try:
        核 = 桥纽栈.桥纽核(c)
        try:
            核["汇对"] = 对端幂等键.核证全量(c)
        except Exception as e:  # 汇对核证不得拖垮主链核证
            核["汇对"] = {"键数": 0, "记录": [], "阻断": [], "异常": str(e)}
        return 核
    finally:
        c.close()


@api.post("/演示清台")
def 清台():
    c = 连接()
    try:
        return 桥纽栈.演示清台(c)
    finally:
        c.close()


@api.post("/演示成对")
def 成对():
    c = 连接()
    try:
        return 桥纽栈.演示成对(c)
    except 桥纽栈.桥纽异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 建桥体(BaseModel):
    域号: str = "域甲"


@api.post("/演示建桥")
def 建桥(body: 建桥体):
    c = 连接()
    try:
        return 桥纽栈.演示建桥(c, body.域号)
    except 桥纽栈.桥纽异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 挂缆体(BaseModel):
    桥号: str = ""
    口名: str = ""


@api.post("/挂缆入桥")
def 挂缆(body: 挂缆体):
    c = 连接()
    try:
        return 桥纽栈.挂缆入桥(c, body.桥号, body.口名)
    except 桥纽栈.桥纽异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 忙体(BaseModel):
    缆号: str = ""


@api.post("/占忙点")
def 占忙(body: 忙体):
    c = 连接()
    try:
        return 桥纽栈.占忙点(c, body.缆号)
    except 桥纽栈.桥纽异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 拆体(BaseModel):
    缆号: str


@api.post("/强拆挂缆")
def 强拆(body: 拆体):
    c = 连接()
    try:
        return 桥纽栈.强拆挂缆(c, body.缆号)
    except 桥纽栈.桥纽异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 试体(BaseModel):
    源口: str = ""
    目标口: str = ""


@api.post("/通断一试")
def 一试(body: 试体):
    c = 连接()
    try:
        return 桥纽栈.通断一试(c, body.源口, body.目标口)
    except 桥纽栈.桥纽异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


# ============================================================
# 07 对端幂等键：同请求键汇对恒一
# 汇对异常由 app.main 的 exception_handler 统一回 400 + 错码。
# ============================================================

class 同键成对体(BaseModel):
    请求键: str
    甲域: str = "域甲"
    乙域: str = "域乙"


@api.post("/同键成对")
def 同键成对(body: 同键成对体):
    """带请求键（如 PAIR-K1）成对：首打成一活对一封印，同键重放原样返回。

    合并键由桥纽签发（前缀「并对」），请求体不接收合并键——禁止手填。
    """
    c = 连接()
    try:
        return 对端幂等键.同键汇对(c, body.请求键, body.甲域, body.乙域)
    finally:
        c.close()


@api.get("/同键汇对")
def 列同键汇对():
    c = 连接()
    try:
        return {"记录": 对端幂等键.列封印(c), "核证": 对端幂等键.核证全量(c)}
    finally:
        c.close()


@api.get("/汇对核证")
def 汇对核证(请求键: str = "PAIR-K1"):
    """桥纽核回单键：请求键、合并键有无、同键对数、甲乙端。"""
    c = 连接()
    try:
        return 对端幂等键.核证(c, 请求键)
    finally:
        c.close()


@api.get("/并对流水")
def 并对流水(请求键: str = ""):
    """汇对流水；传 请求键=PAIR-K1 即按 PAIR-K1 过滤。"""
    c = 连接()
    try:
        return 对端幂等键.读流水(c, 请求键)
    finally:
        c.close()


class 请求键体(BaseModel):
    请求键: str


@api.post("/抽合并键")
def 抽合并键路由(body: 请求键体):
    c = 连接()
    try:
        return 对端幂等键.抽合并键(c, body.请求键)
    finally:
        c.close()


class 料袋体(BaseModel):
    袋名: str = "pair_merge_hit"


@api.post("/料袋载入")
def 料袋载入路由(body: 料袋体):
    """载入 pair_merge_hit / pair_merge_torn 料袋（料袋在 fixtures 下）。"""
    c = 连接()
    try:
        return 对端幂等键.载入料袋(c, body.袋名)
    finally:
        c.close()


@api.post("/拉起核收")
def 拉起核收路由():
    """模拟拉起：半写未提交残态立阻断墓碑，清点孤儿对与串印。"""
    c = 连接()
    try:
        return 对端幂等键.拉起核收(c)
    finally:
        c.close()
