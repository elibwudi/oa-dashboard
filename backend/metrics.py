from collections import defaultdict
from datetime import timedelta


def bucket():
    return dict(started=0, completed=0, pending=0, handled=0, samples=0, duration=0, longest=None)


def add_duration(row, hours):
    if hours is not None and hours >= 0:
        row['duration'] += hours
        row['samples'] += 1


def summarize(groups, sort):
    rows = []
    for name, row in groups.items():
        duration = row.pop('duration')
        row['hours'] = round(duration / row['samples'], 1) if row['samples'] else None
        rows.append(dict(name=name, **row))
    return sorted(rows, key=lambda r: tuple(-r[k] for k in sort) + (r['name'],))


def dashboard(flows, work, start, end, department):
    daily = {}
    for offset in range((end - start).days + 1):
        day = (start + timedelta(days=offset)).isoformat()
        daily[day] = dict(day=day, started=0, completed=0)
    origins, templates, nodes, handling, people = [defaultdict(bucket) for _ in range(5)]
    total, handled = bucket(), bucket()
    pending_flows = 0
    for created, finished, hours, origin, template, pending in flows:
        if department and origin != department:
            continue
        pending_flows += int(pending)
        if created in daily:
            daily[created]['started'] += 1
            for row in (total, origins[origin], templates[template]):
                row['started'] += 1
        if finished in daily:
            daily[finished]['completed'] += 1
            for row in (total, origins[origin], templates[template]):
                row['completed'] += 1
                add_duration(row, hours)

    for finished, hours, origin, owner, person, template, node in work:
        if finished is not None and finished not in daily:
            continue
        # 总览和流程按发起部门筛选，办理量和人员按办理部门筛选。
        if not department or department == origin:
            stage = nodes[template, node]
            if finished is None:
                for row in (total, origins[origin], templates[template], stage):
                    row['pending'] += 1
                if hours is not None and hours >= 0:
                    stage['longest'] = max(stage['longest'] or 0, hours)
            else:
                stage['handled'] += 1
                add_duration(stage, hours)
        if department and department != owner:
            continue
        if finished is None:
            handling[owner]['pending'] += 1
            if person:
                people[person, owner]['pending'] += 1
        else:
            total['handled'] += 1
            add_duration(handled, hours)
            for row in (handling[owner], people[person, owner]):
                row['handled'] += 1
                add_duration(row, hours)

    node_rows = summarize(nodes, ['pending', 'handled'])
    for row in node_rows:
        row['template'], row['name'] = row['name']
    person_rows = summarize(people, ['handled', 'pending'])
    for row in person_rows:
        row['name'], row['department'] = row['name']
    counts = {key: total[key] for key in ('started', 'completed', 'pending', 'handled')}
    counts['pending_flows'] = pending_flows
    counts['work_hours'] = round(handled['duration'] / handled['samples'], 1) if handled['samples'] else None
    counts['hours'] = round(total['duration'] / total['samples'], 1) if total['samples'] else None
    return dict(totals=counts, daily=list(daily.values()),
                origins=summarize(origins, ['started', 'completed', 'pending']),
                templates=summarize(templates, ['started', 'pending', 'completed']),
                nodes=node_rows, handling=summarize(handling, ['handled', 'pending']),
                people=person_rows)
