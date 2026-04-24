from fastapi import FastAPI
from fastapi import Query
from fastapi import Depends
import asyncio
import httpx
import certifi
from pydantic import BaseModel
from functools import wraps
# from datetime import datetime
import time
import logging

app = FastAPI()

class StatusResp(BaseModel):
    url: str | None
    status: int | None

class RootResp(BaseModel):
    res: str

logger = logging.getLogger("uvicorn.error")

def log_time(func):
    @wraps(func)
    async def wrapper(*args, **kwargs):
        logger.info(f'START {func.__name__}')
        start = time.perf_counter()
        res = await func(*args, **kwargs)
        logger.info(f'END {func.__name__} took {(time.perf_counter() - start):.6f}')
        return res
    return wrapper

class timer:
    def __init__(self, url: str):
        self.url = url

    async def __aenter__(self):
        self.start = time.perf_counter()
        logger.info(f"START URL = {self.url}")
        return self
    
    async def __aexit__(self, exc_type, exc, tb):
        if exc_type is None:
            logger.info(f"END URL = {self.url}. SUCCESS. took {time.perf_counter() - self.start}")
        else:
            logger.error(f"END URL = {self.url}. ERROR {exc}. took {time.perf_counter() - self.start}")


@app.on_event("startup")
async def startup():
    app.state.sem = asyncio.Semaphore(5)
    app.state.client = httpx.AsyncClient(timeout=3, verify=certifi.where(), follow_redirects=True)

def get_client() -> httpx.AsyncClient:
    return app.state.client

def get_sem() -> asyncio.Semaphore:
    return app.state.sem

@app.on_event("shutdown")
async def shutdown():
    await get_client().aclose()

@app.get("/", response_model=RootResp)
@log_time
async def root() -> RootResp:
    return RootResp(res="hello world")

async def get_status(url: str, client: httpx.AsyncClient, sem: asyncio.Semaphore) -> StatusResp:
    async with sem:
        async with timer(url):
            try:
                resp = await client.get(url)
                return StatusResp(url=url, status=resp.status_code)
            except httpx.RequestError:
                # print(e, end="\n")
                return StatusResp(url=url, status=None)

@app.get("/check", response_model=list[StatusResp])
@log_time
async def check_status(url: list[str] = Query(...), 
                       client: httpx.AsyncClient = Depends(get_client),
                       sem: asyncio.Semaphore = Depends(get_sem)) -> list[StatusResp]:
    tasks = [get_status(u, client, sem) for u in url]
    resp: list[StatusResp] = await asyncio.gather(*tasks)
    return resp
