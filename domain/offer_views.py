"""只统计已成熟且有授权的曝光，并剔除倒序的脏点击。"""
import json
import math
from runtime.errors import BusinessError
from runtime.records import active, expect, pick, read, require, rows, terms


FIELDS = ('offer', 'anon', 'seen_at', 'clicked_at', 'consented', 'surface', 'batch_key')
TABLE = 'offer_views'


def values_for(conn, body):
    values = {
        'offer': read(body, 'offer', 'code'),
        'anon': read(body, 'anon', 'code'),
        'seen_at': read(body, 'seen_at', 'int:0:10000000'),
        'clicked_at': read(body, 'clicked_at', 'int:0:10000000'),
        'consented': read(body, 'consented', 'flag'),
        'surface': read(body, 'surface', 'code'),
        'batch_key': read(body, 'batch_key', 'code'),
    }
    require(conn, 'desk_offers', values['offer'], live=True)

    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM offer_views_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO offer_views_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
        (code, item['revision'], role, action, snapshot),
    )
    return item


def register(conn, body, role):
    code = read(body, 'code', 'code')
    expect(body, ('code', *FIELDS))
    if pick(conn, TABLE, code):
        raise BusinessError('Existing code has its own revision history', code='duplicate_code')
    values = values_for(conn, body)
    conn.execute(
        'INSERT INTO offer_views(code, offer, anon, seen_at, clicked_at, consented, surface, batch_key) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        (code, *(values[name] for name in FIELDS)),
    )
    return remember(conn, code, role, 'registered')


def checked_revision(conn, body):
    code = read(body, 'code', 'code')
    previous = require(conn, TABLE, code, live=True)
    expected = read(body, 'if_revision', 'int:1:1000000000')
    if expected != previous['revision']:
        raise BusinessError('Revision moved, refresh before changing this record', code='stale_revision')
    return previous


def revise(conn, body, role):
    expect(body, ('code', 'if_revision', *FIELDS))
    previous = checked_revision(conn, body)
    values = values_for(conn, {**previous, **body})
    if all(previous[name] == values[name] for name in FIELDS):
        return previous
    conn.execute(
        'UPDATE offer_views SET offer=?, anon=?, seen_at=?, clicked_at=?, consented=?, surface=?, batch_key=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE offer_views SET withdrawn=1, revision=revision+1 WHERE code=?',
        (previous['code'],),
    )
    return remember(conn, previous['code'], role, 'withdrawn')


def browse(conn, body, role):
    limit = read(body, 'limit', 'int:1:100', default=30)
    cursor = read(body, 'after', 'code', default=None)
    where = ['withdrawn=0']
    values = []
    if cursor is not None:
        where.append('code > ?')
        values.append(cursor)
    for column in FIELDS:
        if column in body:
            where.append(column + '=?')
            values.append(values_for_filter(column, body))
    expect(body, ('limit', 'after', *FIELDS))
    where_sql = ' AND '.join(where)
    matches = rows(conn, f'SELECT * FROM offer_views WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'offer': 'code', 'anon': 'code', 'seen_at': 'int:0:10000000', 'clicked_at': 'int:0:10000000', 'consented': 'flag', 'surface': 'code', 'batch_key': 'code'}
    return read(body, column, policies[column])


def consented_views(conn, offer, at):
    return rows(conn, """SELECT * FROM offer_views WHERE offer=? AND consented=1
                   AND withdrawn=0 AND seen_at<=? ORDER BY seen_at,code""", (offer, at))


def observed_click(view, at, wait):
    clicked = view['clicked_at']
    if clicked and view['seen_at'] <= clicked <= min(at, view['seen_at'] + wait):
        return clicked
    return None


def evaluate(conn, body, role):
    offer = read(body,'offer','code')
    at = read(body,'at','int:0:10000000')
    wait = read(body,'wait','int:1:10000')
    require(conn,'desk_offers',offer)
    selected,dirty = [],[]
    for view in consented_views(conn, offer, at):
        if at < view['seen_at'] + wait:
            continue
        if view['clicked_at'] and view['clicked_at']<view['seen_at']:
            dirty.append(view['code'])
            continue
        click = observed_click(view, at, wait)
        if click is not None and at < click + wait:
            continue
        selected.append({'view':view['code'],'click':click,'view_revision':view['revision']})
    return {'status':'observed','eligible':selected,'dirty':dirty,'views':len(selected),
            'clicks':sum(row['click'] is not None for row in selected)}
