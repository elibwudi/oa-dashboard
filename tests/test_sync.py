from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from backend import app, sync


LOGIN = dict(host='sql.example.org', port=1433, database='EKP', username='reader', password='test-only')
HEADERS = {'X-OA-Settings': '1', 'Origin': 'http://127.0.0.1'}
NOW = datetime(2026, 12, 14, 4, 0)


def export(config, target=None):
    if target:
        (target / 'flows.csv').write_text('2026-12-11,2026-12-13,48,A,T,0\n')
        (target / 'work.csv').write_text('2026-12-13,2,A,B,P1,T,N\n')
    return {'secret':'protected-data', 'as_of':'2026-12-14 03:59:59'}


@pytest.fixture
def service(tmp_path, monkeypatch):
    monkeypatch.setattr(sync, 'extract', export)
    obj = sync.Service(tmp_path, sync.Snapshot.example())
    monkeypatch.setattr(app, 'service', obj)
    return obj


def test_settings_validation_and_secret(service):
    client = TestClient(app.app, base_url='http://127.0.0.1', client=('127.0.0.1', 50123))
    url = '/api/sync/config'
    remote = TestClient(app.app, base_url='http://127.0.0.1', client=('192.0.2.1', 50123))
    assert remote.get('/api/sync', headers=HEADERS).status_code == 403
    assert client.post(url, json=LOGIN).status_code == 403
    assert client.post(url, headers={**HEADERS, 'Origin':'https://other.example'}, json=LOGIN).status_code == 403
    for fields in ({'port':65536}, {'host':'server;encrypt=false'}, {'database':''}, {'password':''}):
        r = client.post(url, headers=HEADERS, json={**LOGIN, **fields})
        assert r.status_code == 422
        assert 'test-only' not in r.text
    assert client.post('/api/sync/test', headers=HEADERS, json=LOGIN).status_code == 200
    assert not service.status()['config']
    assert client.post(url, headers=HEADERS, json=LOGIN).status_code == 200
    status = client.get('/api/sync', headers=HEADERS)
    assert status.json()['config']['host'] == LOGIN['host']
    assert 'test-only' not in status.text and 'protected-data' not in status.text
    assert b'test-only' not in service.db.read_bytes()
    for field in ['host','username','database','port']:
        new = {**LOGIN, 'password':'', field: 1444 if field=='port' else 'changed'}
        assert client.post(url, headers=HEADERS, json=new).status_code == 422
    assert client.post(url, headers=HEADERS, json={**LOGIN, 'password':''}).status_code == 200
    assert client.post('/api/sync/run', headers=HEADERS).status_code == 200
    assert client.get('/api/source').json()['mode'] == 'database'
    assert client.get('/api/dashboard?start=2026-12-13&end=2026-12-13').json()['totals']['completed'] == 1
    assert client.post('/api/sync/reset', headers=HEADERS).status_code == 200
    assert client.get('/api/source').json()['mode'] == 'demo'


def test_publish_restart_and_rollback(service, monkeypatch):
    service.configure(sync.Login(**LOGIN), save=True)
    assert service.current.mode == 'demo'
    service.run(NOW)
    previous = service.current
    assert previous.mode == 'database'
    assert previous.first_day == '2026-12-11'
    assert service.status()['history'][0]['summary']['completed'] == 1
    again = sync.Service(service.db.parent, service.backup)
    assert again.current.flows == previous.flows

    def broken(config, target):
        export(config, target)
        (target/'work.csv').write_text('broken')
        return dict(as_of='2026-12-15 04:00:00')

    monkeypatch.setattr(sync, 'extract', broken)
    with pytest.raises(sync.SyncError):
        service.run(NOW)
    assert service.current is previous
    assert service.status()['history'][0]['ok'] is False
    assert sync.Service(service.db.parent, service.backup).current.work == previous.work
    service.reset()
    assert service.current.mode == 'demo'
    assert not service.status()['config']
    assert sync.Service(service.db.parent, service.backup).current.mode == 'demo'


def test_schedule_and_retries(service, monkeypatch):
    assert not service.due(NOW)
    service.configure(sync.Login(**LOGIN, enabled=True), save=True)
    assert not service.due(NOW.replace(hour=3))
    assert service.due(NOW)
    def failed(*args):
        raise sync.SyncError('连接失败')
    monkeypatch.setattr(sync, 'extract', failed)
    for minute in (0, 15, 30):
        assert service.due(NOW.replace(minute=minute))
        with pytest.raises(sync.SyncError):
            service.run(NOW.replace(minute=minute), automatic=True)
        assert not service.due(NOW.replace(minute=minute+1))
    assert not service.due(NOW.replace(hour=5))
    assert not service.due(NOW.replace(day=15,hour=12))
    monkeypatch.setattr(sync, 'extract', export)
    service.run(NOW)
    assert not service.due(NOW.replace(hour=6))
    assert service.due(NOW.replace(day=15))
