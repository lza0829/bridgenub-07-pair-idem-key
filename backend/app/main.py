from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import seed
from app.modules import 对端幂等键
from app.routers import api

app = FastAPI(title="桥纽", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(对端幂等键.汇对异常)
async def _汇对拦红(_request: Request, exc: 对端幂等键.汇对异常) -> JSONResponse:
    # 抽键/半截/空键等业务拦截：HTTP 400 + 顶层错码，供联通屏与核验脚本当场判红。
    return JSONResponse(
        status_code=400,
        content={"ok": False, "错码": exc.错码, "消息": str(exc)},
    )


@app.on_event("startup")
def _启动():
    seed.初始化库()


app.include_router(api)
