import os, time, threading, logging
from datetime import datetime, date
from typing import Any
import pandas as pd
import akshare as ak
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

logging.basicConfig(level=logging.INFO)
app = FastAPI(title="A股短线龙头战法实盘系统", version="0.1.0")
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_credentials=False,
    allow_methods=["GET"], allow_headers=["*"]
)
app.mount("/static", StaticFiles(directory="static"), name="static")

CACHE = {}
LOCK = threading.Lock()
TTL = int(os.getenv("CACHE_TTL_SECONDS", "45"))

def clean(v):
    if pd.isna(v): return None
    if hasattr(v, "item"):
        try: return v.item()
        except Exception: pass
    if isinstance(v, (date, datetime)): return v.isoformat()
    if isinstance(v, (int, float, str, bool)): return v
    return str(v)

def records(df, limit=None):
    if df is None or df.empty: return []
    if limit: df = df.head(limit)
    return [{str(k): clean(v) for k, v in row.items()} for row in df.to_dict("records")]

def cached(key, fn):
    now = time.time()
    with LOCK:
        item = CACHE.get(key)
        if item and now - item["ts"] < TTL:
            return item["value"], True
    value = fn()
    with LOCK:
        CACHE[key] = {"ts": now, "value": value}
    return value, False

def market_fetch():
    df = ak.stock_zh_a_spot_em()
    if df is None or df.empty: raise RuntimeError("行情接口返回空数据")
    # Exclude Beijing, STAR, ChiNext, ST. Main board: Shanghai 600/601/603/605; Shenzhen 000/001/002/003
    code = df["代码"].astype(str).str.zfill(6)
    name = df["名称"].astype(str)
    keep = (
        code.str.startswith(("600","601","603","605","000","001","002","003"))
        & ~name.str.contains(r"ST|退", case=False, regex=True)
    )
    df = df.loc[keep].copy()
    df["代码"] = code[keep]
    # numeric market cap is not always included by the spot endpoint; preserve unavailable as null.
    return records(df)

def pool_fetch(which, d):
    fn = {"zt": ak.stock_zt_pool_em, "dt": ak.stock_dt_pool_em,
          "prev": ak.stock_zt_pool_previous_em}[which]
    df = fn(date=d)
    return records(df)

def board_fetch():
    # Two separate endpoints; errors are isolated so partial real data remains visible.
    out = {}
    for label, fn in [
        ("industry", ak.stock_board_industry_name_em),
        ("concept", ak.stock_board_concept_name_em)
    ]:
        try:
            df = fn()
            out[label] = records(df, 100)
        except Exception as e:
            out[label] = []
            out[label+"_error"] = str(e)[:240]
    return out

@app.get("/")
def index():
    return FileResponse("static/index.html")

@app.get("/api/health")
def health():
    return {"status":"ok","service":"ashare-leader-terminal","server_time":datetime.now().astimezone().isoformat(),
            "akshare_version":getattr(ak,"__version__","unknown")}

@app.get("/api/market")
def market():
    try:
        data, hit = cached("market", market_fetch)
        nums = []
        for x in data:
            v = x.get("涨跌幅")
            if isinstance(v, (int,float)): nums.append(v)
        up = sum(v > 0 for v in nums); down = sum(v < 0 for v in nums); flat = sum(v == 0 for v in nums)
        return {"ok":True,"source":"AKShare / 东方财富公开行情接口","data_time":"接口返回时间，非交易所认证实时流",
                "updated_at":datetime.now().astimezone().isoformat(),"cache_hit":hit,
                "count":len(data),"up":up,"down":down,"flat":flat,"stocks":data}
    except Exception as e:
        raise HTTPException(503, detail={"message":"行情数据暂不可用，未使用模拟数据","error":str(e)[:300]})

@app.get("/api/pools")
def pools():
    d = datetime.now().strftime("%Y%m%d")
    out = {}
    errors = {}
    for key in ("zt","dt","prev"):
        try:
            out[key], _ = cached(f"{key}:{d}", lambda key=key: pool_fetch(key,d))
        except Exception as e:
            out[key] = []
            errors[key] = str(e)[:240]
    return {"ok":True,"trade_date":d,"source":"AKShare / 东方财富涨跌停股池",
            "updated_at":datetime.now().astimezone().isoformat(),"data":out,"errors":errors}

@app.get("/api/boards")
def boards():
    try:
        data, hit = cached("boards", board_fetch)
        return {"ok":True,"source":"AKShare / 东方财富行业及概念板块","updated_at":datetime.now().astimezone().isoformat(),
                "cache_hit":hit,"data":data}
    except Exception as e:
        raise HTTPException(503, detail={"message":"板块数据暂不可用","error":str(e)[:300]})

@app.get("/api/overview")
def overview():
    try:
        m, _ = cached("market", market_fetch)
    except Exception as e:
        raise HTTPException(503, detail={"message":"行情数据暂不可用","error":str(e)[:300]})
    try:
        zt, _ = cached("zt:"+datetime.now().strftime("%Y%m%d"), lambda: pool_fetch("zt",datetime.now().strftime("%Y%m%d")))
    except Exception:
        zt = []
    try:
        dt, _ = cached("dt:"+datetime.now().strftime("%Y%m%d"), lambda: pool_fetch("dt",datetime.now().strftime("%Y%m%d")))
    except Exception:
        dt = []
    changes = [x.get("涨跌幅") for x in m if isinstance(x.get("涨跌幅"), (int,float))]
    up = sum(x>0 for x in changes); down=sum(x<0 for x in changes)
    zt_count=len(zt); dt_count=len(dt)
    # Conservative, transparent heuristic. It is not a definitive sentiment-cycle classifier.
    if zt_count >= 70 and dt_count <= 5 and up > down*1.3: phase="情绪偏强 / 高潮候选"
    elif zt_count <= 20 and dt_count >= 20: phase="弱势 / 退潮风险"
    elif up > down*1.5: phase="修复或普涨"
    elif down > up*1.5: phase="分歧或退潮"
    else: phase="震荡 / 混沌"
    return {"ok":True,"updated_at":datetime.now().astimezone().isoformat(),"source":"AKShare公开行情与涨跌停池",
            "market_count":len(m),"up":up,"down":down,"limit_up":zt_count,"limit_down":dt_count,
            "phase":phase,"phase_note":"仅为基于涨跌家数及涨跌停数量的透明启发式标签；未取得炸板率、晋级率等数据时不作确定性周期结论。"}

@app.get("/api/leaderboard")
def leaderboard():
    try:
        zt, _ = cached("zt:"+datetime.now().strftime("%Y%m%d"), lambda: pool_fetch("zt",datetime.now().strftime("%Y%m%d")))
        # Show fields as returned by source; do not infer unavailable consecutive-board counts.
        return {"ok":True,"source":"AKShare / 东方财富涨停股池","updated_at":datetime.now().astimezone().isoformat(),
                "count":len(zt),"items":zt}
    except Exception as e:
        raise HTTPException(503, detail={"message":"涨停梯队数据暂不可用","error":str(e)[:300]})
