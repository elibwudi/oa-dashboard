import csv
import gzip
import io
import json
import math
import os
import sqlite3
import subprocess
import tempfile
from contextlib import closing, contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from threading import Lock

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from .metrics import dashboard


PROJECT = Path(__file__).resolve().parents[1]
OPS = PROJECT / 'ops'
CONFIG_FILE = PROJECT / 'settings.local.json'
CONFIG = json.loads(CONFIG_FILE.read_text(encoding='utf-8-sig')) if CONFIG_FILE.exists() else None
ROOT = Path(CONFIG['data_dir']) if CONFIG is not None else PROJECT / '.local'
if CONFIG is None:
    ROOT.mkdir(exist_ok=True)
CHINA = timezone(timedelta(hours=8))


def now():
    return datetime.now(CHINA).replace(tzinfo=None, microsecond=0)


class SyncError(Exception):
    pass


class Login(BaseModel):
    model_config = ConfigDict(extra='forbid')
    host: str = Field(max_length=253, pattern=r'^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$')
    port: int = Field(default=1433, ge=1, le=65535, strict=True)
    database: str = Field(min_length=1, max_length=128)
    username: str = Field(min_length=1, max_length=128)
    password: SecretStr = SecretStr('')
    enabled: bool = False

    @field_validator('database', 'username')
    @classmethod
    def clean(cls, value):
        if not value.isprintable() or value.strip() != value:
            raise ValueError('名称无效')
        return value


def extract(config, target=None):
    # Only pass credentials over stdin. Never include the command output in HTTP errors.
    command = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    payload = json.dumps(dict(config, directory=str(target) if target else ''))
    result = subprocess.run([str(command), '-NoProfile', '-NonInteractive', '-File',
                             str(OPS / 'export-snapshot.ps1'), '-Service'],
                            input=payload.encode('ascii'), capture_output=True,
                            env={**os.environ, 'PSModulePath':str(command.parent / 'Modules')},
                            timeout=720 if target else 45, creationflags=subprocess.CREATE_NO_WINDOW)
    errors = {11:'连接失败，请检查服务器、端口、账号、数据库和 TLS 证书。',
              12:'账号具备写入或管理权限，请改用专用只读账号。',
              13:'所需表、字段或读取权限不完整，请核对 OA 数据库。',
              14:'提取未完成，请检查数据库负载、超时和本机存储。',
              15:'无法解密凭据，请使用保存配置的 Windows 账号或重新输入密码。'}
    if result.returncode:
        raise SyncError(errors.get(result.returncode, '数据库连接程序运行失败。'))
    return json.loads(result.stdout)


def rows(contents, width, numeric, cutoff):
    result = []
    for row in csv.reader(io.StringIO(contents.decode('utf-8-sig')), strict=True):
        if len(row) != width or not all(row[numeric+1:]):
            raise ValueError
        for day in row[:numeric]:
            if day and (date.fromisoformat(day).isoformat() != day or day > cutoff):
                raise ValueError
        if width == 6 and row[5] not in ('0', '1'):
            raise ValueError
        if width == 7 and not (row[4].startswith('P') and row[4][1:].isdigit()):
            raise ValueError
        row[numeric] = float(row[numeric]) if row[numeric] else None
        if row[numeric] is not None and not math.isfinite(row[numeric]):
            raise ValueError
        result.append(tuple(v if v != '' else None for v in row))
    if not result:
        raise ValueError
    return result


class Snapshot:
    def __init__(self, as_of, flows, work, mode='database'):
        self.mode, self.as_of = mode, as_of
        self.flows = rows(flows, 6, 2, as_of[:10])
        self.work = rows(work, 7, 1, as_of[:10])
        self.first_day = min(r[0] for r in self.flows if r[0])
        self.departments = sorted({r[3] for r in self.flows} | {r[3] for r in self.work})
        if sum(int(r[5]) for r in self.flows) > sum(not r[0] for r in self.work):
            raise ValueError

    @classmethod
    def example(cls):
        examples = PROJECT / 'examples'
        return cls('2025-06-30 05:00:00', (examples/'flows.csv.example').read_bytes(),
                   (examples/'work.csv.example').read_bytes(), 'demo')

    @classmethod
    def backup(cls):
        if CONFIG is None:
            return cls.example()
        cutoff = datetime.strptime(CONFIG['backup_as_of'], '%Y-%m-%d %H:%M:%S')
        return cls(str(cutoff), (ROOT/'flows.csv').read_bytes(),
                   (ROOT/'work.csv').read_bytes(), 'backup')


class Service:
    def __init__(self, directory, backup):
        self.db = directory / 'sync.sqlite3'
        self.lock = Lock()
        self.current = self.backup = backup
        with closing(sqlite3.connect(self.db)) as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS settings(id INTEGER PRIMARY KEY, config TEXT, active INTEGER);
                CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY, stamp TEXT, ok INTEGER,
                    automatic INTEGER, message TEXT, summary TEXT, flows BLOB, work BLOB);
            ''')
            record = db.execute('SELECT config, active FROM settings WHERE id=1').fetchone()
            self.config = json.loads(record[0]) if record else {}
            if record and record[1]:
                summary, flows, work = db.execute(
                    'SELECT summary,flows,work FROM runs WHERE id=?', (record[1],)).fetchone()
                self.current = Snapshot(json.loads(summary)['as_of'], gzip.decompress(flows),
                                        gzip.decompress(work))

    @contextmanager
    def exclusive(self):
        if not self.lock.acquire(blocking=False):
            raise SyncError('正在测试或同步，请稍后重试。')
        try:
            yield
        finally:
            self.lock.release()

    def configure(self, login, save=False):
        with self.exclusive():
            config = login.model_dump(exclude={'password'})
            if login.password:
                config['password'] = login.password.get_secret_value()
            elif self.config and all(self.config[k] == config[k] for k in ('host','port','username','database')):
                config['secret'] = self.config['secret']
            else:
                raise SyncError('首次配置或更换连接信息时需输入密码。')
            if save and not login.enabled and 'secret' in config:
                # Allow pausing the schedule even when the server is offline.
                self.save(config)
                return
            try:
                info = extract(config)
            except subprocess.TimeoutExpired:
                raise SyncError('连接测试超时，请检查数据库和网络。') from None
            if save:
                config.pop('password', None)
                config['secret'] = info['secret']
                self.save(config)

    def save(self, config):
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute('''INSERT INTO settings(id,config) VALUES(1,?)
                          ON CONFLICT(id) DO UPDATE SET config=excluded.config''', (json.dumps(config),))
        self.config = config

    def reset(self):
        with self.exclusive():
            with closing(sqlite3.connect(self.db)) as db, db:
                db.execute('DELETE FROM settings')
            self.current = self.backup
            self.config = {}

    def due(self, stamp):
        if not self.config.get('enabled') or not 4 <= stamp.hour < 7:
            return False
        with closing(sqlite3.connect(self.db)) as db:
            count, last, success = db.execute(
                '''SELECT SUM(automatic),MAX(stamp),MAX(ok) FROM runs WHERE stamp>=?''',
                (str(stamp.date()),)).fetchone()
        return not success and (not count or (count < 3 and
                stamp - datetime.fromisoformat(last) >= timedelta(minutes=15)))

    def run(self, stamp, automatic=False):
        with self.exclusive():
            if not self.config:
                raise SyncError('请先配置只读连接。')
            if automatic and not self.due(stamp):
                return
            try:
                with tempfile.TemporaryDirectory(dir=self.db.parent) as folder:
                    target = Path(folder)
                    result = extract(self.config, target)
                    flows = (target/'flows.csv').read_bytes()
                    work = (target/'work.csv').read_bytes()
                cutoff = result['as_of']
                day = datetime.fromisoformat(cutoff).date() - timedelta(days=1)
                if cutoff < self.current.as_of:
                    raise SyncError('新快照时间早于当前快照，未发布。')
                candidate = Snapshot(cutoff, flows, work)
                totals = dashboard(candidate.flows, candidate.work, day, day, '')['totals']
                summary = dict(as_of=cutoff, day=str(day), flows=len(candidate.flows),
                               work=len(candidate.work), **totals)
                with closing(sqlite3.connect(self.db)) as db, db:
                    run = db.execute('''INSERT INTO runs(stamp,ok,automatic,message,summary,flows,work)
                                        VALUES(?,1,?,'同步成功',?,?,?)''',
                                     (str(stamp), automatic, json.dumps(summary),
                                      gzip.compress(flows, 1), gzip.compress(work, 1)))
                    db.execute('UPDATE settings SET active=? WHERE id=1', (run.lastrowid,))
                    db.execute('''UPDATE runs SET flows=NULL,work=NULL WHERE flows IS NOT NULL
                                  AND id NOT IN (SELECT id FROM runs WHERE ok=1 ORDER BY id DESC LIMIT 7)''')
                self.current = candidate
            except Exception as exc:
                message = str(exc) if isinstance(exc, SyncError) else '快照提取或校验失败，未覆盖原数据。'
                with closing(sqlite3.connect(self.db)) as db, db:
                    db.execute('INSERT INTO runs(stamp,ok,automatic,message) VALUES(?,0,?,?)',
                               (str(stamp), automatic, message))
                raise SyncError(message) from None

    def status(self):
        with closing(sqlite3.connect(self.db)) as db:
            history = [dict(stamp=stamp, ok=bool(ok), automatic=bool(auto), message=msg,
                            summary=json.loads(data) if data else None)
                       for stamp, ok, auto, msg, data in db.execute(
                           'SELECT stamp,ok,automatic,message,summary FROM runs ORDER BY id DESC LIMIT 30')]
        return dict(config={k:v for k,v in self.config.items() if k != 'secret'},
                    busy=self.lock.locked(), history=history)
