# 架构、接口与开发验证

[项目首页](../README.md) · [部署说明](operations.md) · [数据口径](metrics.md)

## 数据如何到达浏览器

```mermaid
flowchart LR
    A[SQL Server 只读端点] -->|手动或定时提取| B[PowerShell 与固定 SQL]
    B --> C[临时 CSV 与字段校验]
    C -->|校验通过| D[(本地 SQLite)]
    D -->|发布或重启恢复| E[内存快照]
    F[合成样例或本地备份] -->|初始加载或恢复| E
    E --> G[FastAPI 指标聚合]
    G --> H[Vue 3 与 ECharts]
```

前端构建产物由 FastAPI 同源提供。切换日期、筛选部门和翻页均不发起 SQL Server 连接。启动时加载初始数据及可用的活动版本。同步在后台线程中执行，期间请求继续使用旧快照。发布成功后替换内存中的完整对象。

| 模块 | 职责 |
| --- | --- |
| [backend/app.py](../backend/app.py) | FastAPI 生命周期、定时检查、回环访问限制、路由与静态文件 |
| [backend/sync.py](../backend/sync.py) | 连接参数、提取子进程、快照校验、SQLite 事务、重试判定 |
| [backend/metrics.py](../backend/metrics.py) | 日期与部门过滤、统计粒度、异常耗时处理 |
| [frontend/src/App.vue](../frontend/src/App.vue) | 导航、筛选状态、指标卡、图表与自动刷新 |
| [frontend/src/SyncSettings.vue](../frontend/src/SyncSettings.vue) | 测试、保存、执行、清除配置及同步历史 |
| [ops/export-snapshot.ps1](../ops/export-snapshot.ps1) | 本机离线导出、服务端 SQL 连接、凭据保护与 CSV 输出 |

## HTTP 接口

默认基址为 `http://127.0.0.1:8000`。查询成功返回 JSON。服务不提供 Swagger 页面。同步管理接口限本机，需带请求头 `X-OA-Settings: 1`。浏览器请求还应来自相同源。此请求头不提供用户身份认证。

| 方法 | 路径 | 参数与结果 |
| --- | --- | --- |
| GET | `/api/source` | 当前 `mode`、`label`、`as_of`、`first_day`、`departments`、`warning` 和 `notes` |
| GET | `/api/dashboard` | 必填日期 `start`、`end`，可选 `department`。返回 `as_of`、`totals`、`daily`、`origins`、`templates`、`nodes`、`handling`、`people` |
| GET | `/api/sync` | 已保存的非密码配置、忙碌状态、最近 30 次同步记录 |
| POST | `/api/sync/test` | 用连接对象检查权限与字段，不保存 |
| POST | `/api/sync/config` | 保存已验证的连接对象。相同账号可以不重新输入密码来暂停自动同步 |
| POST | `/api/sync/run` | 使用已保存配置立即执行，完成后返回结果。并发操作会被拒绝 |
| POST | `/api/sync/reset` | 清除配置并恢复初始数据，保留历史记录 |

连接对象由 `host`、`port`、`database`、`username`、`password`、`enabled` 组成。端口为 1 到 65535 的整数，默认 1433。服务器填写地址，不填写连接串。不要把密码放进 URL、源码、截图或命令历史。

### 验证演示接口

```powershell
$base = 'http://127.0.0.1:8000'
Invoke-RestMethod "$base/api/source" | Select-Object mode, first_day, as_of
(Invoke-RestMethod "$base/api/dashboard?start=2025-06-01&end=2025-06-30").totals
Invoke-RestMethod "$base/api/sync" -Headers @{ 'X-OA-Settings' = '1' }
```

示例数据的 `totals` 应为以下 JSON。数值按原单位返回，前端负责千分位显示。

```json
{
  "started": 11,
  "completed": 9,
  "hours": 29.0,
  "pending": 4,
  "pending_flows": 3,
  "handled": 9,
  "work_hours": 9.8
}
```

无有效耗时样本时返回 `null`。日期或部门无效、同步校验失败和任务冲突返回 422。管理接口来源校验失败返回 403。主机名不在允许列表时返回 400。错误提示从 `detail` 读取。

## 开发与测试

先完成 [README 中的安装](../README.md#快速启动)。后端在导入时挂载 `frontend/dist`，首次测试前必须构建前端。修改 Vue 后重新构建并刷新页面。修改 Python 后重启服务。

```powershell
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe -m pytest -q
```

| 测试 | 覆盖范围 |
| --- | --- |
| [test_metrics.py](../tests/test_metrics.py) | 会签、跨期、空数据、负耗时和部门视角 |
| [test_dashboard.py](../tests/test_dashboard.py) | 合成样例、汇总一致性、越界日期、非法部门及静态文件边界 |
| [test_sync.py](../tests/test_sync.py) | 本机访问、凭据不回显、模拟发布、重启恢复、失败回退和调度重试 |

自动化测试用临时 SQLite 和模拟提取函数，不需要访问正式数据库。测试通过不能代替目标 SQL Server 的证书、权限、字段兼容性和性能验证。

## 提交前检查

1. 用合成样例复现修改。在桌面和窄屏分别检查总览、日期选择、部门切换、搜索、分页以及同步失败提示。
2. 检查 `git status --short`、`git diff --cached --stat` 和 `git diff --cached --check`。确认依赖锁文件与前端包定义一致。
3. 只提交手工构造的样例和截图。不要提交真实 CSV、原始数据库、应用部署包、连接配置、业务计数、历史快照或密钥。
4. 更新涉及的接口、字段与口径文档。使用干净目录重复上述构建和测试，检查相对链接与图片。
