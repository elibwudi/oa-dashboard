from datetime import date
from backend.metrics import dashboard


def test_cross_period_parallel_approval_and_pending():
    # 一条跨期办结，一条期间发起，另一条在次日零点发起。
    flows = [
        ('2026-12-01', '2026-12-03', 48, '甲', '用印', '0'),
        ('2026-12-03', None, None, '甲', '请假', '1'),
        ('2026-12-04', None, None, '乙', '请假', '0'),
    ]
    work = [
        ('2026-12-03', 2, '甲', '乙', 'P1', '用印', '会签'),
        ('2026-12-03', 6, '甲', '乙', 'P2', '用印', '会签'),
        (None, 15, '甲', '乙', 'P1', '请假', '审核'),
        (None, 24, '甲', '乙', 'P2', '请假', '审核'),
    ]
    day = date(2026, 12, 3)
    stats = dashboard(flows, work, day, day, '')
    assert stats['totals'] == dict(started=1, completed=1, hours=48, pending=2, handled=2, pending_flows=1, work_hours=4)
    assert stats['daily'] == [dict(day='2026-12-03', started=1, completed=1)]
    assert stats['handling'][0]['hours'] == 4
    assert stats['handling'][0]['name'] == '乙'
    assert len(stats['people']) == 2
    assert stats['nodes'][0]['longest'] == 24
    selected = dashboard(flows, work, day, day, '甲')
    assert selected['totals']['pending'] == 2
    assert selected['people'] == []
    assert selected['handling'] == []


def test_empty_or_invalid_duration():
    day = date(2026, 12, 3)
    stats = dashboard([('2026-12-03', '2026-12-03', -2, '甲', '用印', '0')], [], day, day, '')
    assert stats['totals']['hours'] is None
    assert stats['totals']['completed'] == 1
    assert stats['daily'][0]['started'] == 1
    assert dashboard([], [], day, day, '')['totals']['started'] == 0
