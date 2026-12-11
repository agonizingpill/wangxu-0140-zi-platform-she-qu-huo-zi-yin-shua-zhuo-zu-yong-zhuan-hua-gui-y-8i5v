"""对每张真实确认租票使用最近的合格同桌点击；跨桌卡片不抢走归因。"""
import json
import math
from runtime.errors import BusinessError
from runtime.records import active, expect, pick, read, require, rows, terms


FIELDS = ('offer', 'anon', 'confirmed_at', 'state', 'receipt', 'stamp')
TABLE = 'table_bookings'


def values_for(conn, body):
    values = {
        'offer': read(body, 'offer', 'code'),
        'anon': read(body, 'anon', 'code'),
        'confirmed_at': read(body, 'confirmed_at', 'int:0:10000000'),
        'state': read(body, 'state', 'choice:confirmed:completed:refunded'),
        'receipt': read(body, 'receipt', 'code'),
        'stamp': read(body, 'stamp', 'text'),
    }
    require(conn, 'desk_offers', values['offer'], live=True)

    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM table_bookings_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO table_bookings_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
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
        'INSERT INTO table_bookings(code, offer, anon, confirmed_at, state, receipt, stamp) VALUES (?, ?, ?, ?, ?, ?, ?)',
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
        'UPDATE table_bookings SET offer=?, anon=?, confirmed_at=?, state=?, receipt=?, stamp=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE table_bookings SET withdrawn=1, revision=revision+1 WHERE code=?',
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
    matches = rows(conn, f'SELECT * FROM table_bookings WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'offer': 'code', 'anon': 'code', 'confirmed_at': 'int:0:10000000', 'state': 'choice:confirmed:completed:refunded', 'receipt': 'code', 'stamp': 'text'}
    return read(body, column, policies[column])


def evaluate(conn, body, role):
    from domain import offer_views
    code = read(body,'offer','code')
    now = read(body,'at','int:0:10000000')
    horizon = read(body,'horizon','int:1:10000')
    offer = require(conn,'desk_offers',code)
    possible_offers = rows(conn,'SELECT code FROM desk_offers WHERE table_code=? AND withdrawn=0',(offer['table_code'],))
    own = offer_views.evaluate(conn, {'offer':code,'at':now,'wait':horizon}, role)
    mature_views = {row['view'] for row in own['eligible']}
    clicks = {}
    for item in possible_offers:
        other = item['code']
        for event in offer_views.consented_views(conn, other, now):
            click = offer_views.observed_click(event, now, horizon)
            if click is not None:
                clicks.setdefault(event['anon'],[]).append((click,other,event['code']))
    matched = {}
    for rental in rows(conn,"""SELECT b.* FROM table_bookings b JOIN desk_offers o ON o.code=b.offer
            WHERE o.table_code=? AND b.withdrawn=0 AND b.state IN ('confirmed','completed') AND b.confirmed_at<=?
            ORDER BY b.confirmed_at,b.code""",(offer['table_code'],now)):
        eligible = [row for row in clicks.get(rental['anon'],[]) if 0<=rental['confirmed_at']-row[0]<=horizon]
        if eligible:
            _, origin, event = max(eligible, key=lambda row:(row[0],row[2]))
            if origin==code and event in mature_views:
                matched.setdefault(event,rental['code'])
    if offer['withdrawn']:
        return {'status':'not_attributable','views':0,'clicks':0,'dirty':[],'conversions':0,'assignments':[]}
    return {'status':'attributed','views':own['views'],'clicks':own['clicks'],'dirty':own['dirty'],
            'conversions':len(matched),'assignments':[{'view':evt,'booking':rental} for evt,rental in sorted(matched.items())]}
