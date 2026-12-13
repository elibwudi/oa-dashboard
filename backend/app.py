import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .metrics import dashboard
from .sync import ROOT, Login, Service, Snapshot, SyncError, now


service = Service(ROOT, Snapshot.backup())


async def schedule():
    while True:
        try:
            stamp = now()
            if service.due(stamp):
                await asyncio.to_thread(service.run, stamp, automatic=True)
        except SyncError:
            pass  # The result is recorded by Service.run.
        except Exception:
            logging.error('同步调度异常，请检查本机存储。')
        await asyncio.sleep(30)


@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(schedule())
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


@app.middleware('http')
async def local_settings(request: Request, call_next):
    if request.url.path.startswith('/api/sync'):
        if (not request.client or request.client.host not in ('127.0.0.1', '::1')
                or request.headers.get('x-oa-settings') != '1'
                or request.headers.get('origin', '') not in ('', f'http://{request.headers["host"]}')):
            return JSONResponse({'detail':'仅限本机看板访问。'}, 403)
    response = await call_next(request)
    response.headers['X-Frame-Options'] = 'DENY'
    if request.url.path.startswith('/api/') or request.url.path == '/':
        response.headers['Cache-Control'] = 'no-store'
    return response


app.add_middleware(TrustedHostMiddleware, allowed_hosts=['127.0.0.1', 'localhost'])


@app.exception_handler(RequestValidationError)
async def invalid_input(request, exc):
    # The default validation response may include submitted credentials.
    return JSONResponse({'detail':'参数无效，请检查服务器、端口、数据库、账号和日期。'}, 422)


@app.exception_handler(SyncError)
async def sync_error(request, exc):
    return JSONResponse({'detail':str(exc)}, 422)


@app.get('/api/sync')
def sync_status():
    return service.status()


@app.post('/api/sync/test')
def test_connection(login: Login):
    service.configure(login)
    return {'message':'连接成功，已核对读取权限和所需字段。'}


@app.post('/api/sync/config')
def configure(login: Login):
    service.configure(login, save=True)
    return {'message':'配置已保存。同步成功前，当前数据保持不变。'}


@app.post('/api/sync/run')
def run_sync():
    service.run(now())
    return {'message':'新快照已校验并发布。'}


@app.post('/api/sync/reset')
def reset():
    service.reset()
    return {'message':'已清除连接配置并恢复初始快照。'}


@app.get('/api/source')
def source():
    data = service.current
    status = service.status()
    last = next(iter(status['history']), None)
    warning = ''
    if status['config'] and last and not last['ok']:
        warning = '最近同步失败，仍显示上次可用数据。'
    elif status['config'].get('enabled') and now().hour >= 7 and (
            not last or last['stamp'][:10] != str(now().date())):
        warning = '今日尚未更新，请检查同步记录。'
    return dict(as_of=data.as_of, mode=data.mode, warning=warning,
                label={'demo':'演示数据', 'backup':'本地备份', 'database':'数据库快照'}[data.mode],
                first_day=data.first_day, departments=data.departments, notes=[
        f'本次数据截至 {data.as_of}，最后一天仅覆盖至该时刻。',
        '统计范围为未删除、非子流程的正常流转、退回及办结实例。草稿、废弃、挂起与异常状态不计。',
        '发起以首次完成起草的日期为准，缺失时取统计表最早启动日期。按结束日期统计正常办结，含跨期流程。',
        '办结耗时按自然小时计算，排除无效时间。暂无有效样本时显示“—”。',
        '当前待办按快照时点的 reviewWorkitem 统计，包含公文分派。一次会签可以有多个工作项，最长等待时间不代表已超时。',
        '发起部门取申请单部门，缺失时用发起人所在部门。办理部门按快照时的组织关系归属，缺失时标为未归属。',
        '已办按实际处理人，待办按预计处理人，均使用本地匿名编号。节点平均历时按已完成工作项计算，不等同于节点整体耗时。'
    ])


@app.get('/api/dashboard')
def report(start: date, end: date, department: str = ''):
    data = service.current
    if end < start or end.isoformat() > data.as_of[:10] or start.isoformat() < data.first_day:
        raise HTTPException(422, '请选择快照范围内的有效日期区间')
    if department and department not in data.departments:
        raise HTTPException(422, '部门不存在')
    return dict(as_of=data.as_of, **dashboard(data.flows, data.work, start, end, department))


app.mount('/', StaticFiles(directory=Path(__file__).resolve().parents[1] / 'frontend/dist', html=True))
