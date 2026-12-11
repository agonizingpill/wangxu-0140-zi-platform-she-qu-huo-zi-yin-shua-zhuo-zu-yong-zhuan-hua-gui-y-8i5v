"""按既有确认和桌档检查导流卡还能接收多少预约。"""
import json
import math
from runtime.errors import BusinessError
from runtime.records import active, expect, pick, read, require, rows, terms


FIELDS = ('table_code', 'channel', 'starts', 'duration', 'stock', 'placement')
TABLE = 'desk_offers'


def values_for(conn, body):
    values = {
        'table_code': read(body, 'table_code', 'code'),
        'channel': read(body, 'channel', 'choice:public:members'),
        'starts': read(body, 'starts', 'int:0:10000000'),
        'duration': read(body, 'duration', 'int:1:360'),
        'stock': read(body, 'stock', 'int:1:20'),
        'placement': read(body, 'placement', 'text'),
    }
    require(conn, 'press_tables', values['table_code'], live=True)

    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM desk_offers_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO desk_offers_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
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
        'INSERT INTO desk_offers(code, table_code, channel, starts, duration, stock, placement) VALUES (?, ?, ?, ?, ?, ?, ?)',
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
        'UPDATE desk_offers SET table_code=?, channel=?, starts=?, duration=?, stock=?, placement=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE desk_offers SET withdrawn=1, revision=revision+1 WHERE code=?',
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
    matches = rows(conn, f'SELECT * FROM desk_offers WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'table_code': 'code', 'channel': 'choice:public:members', 'starts': 'int:0:10000000', 'duration': 'int:1:360', 'stock': 'int:1:20', 'placement': 'text'}
    return read(body, column, policies[column])


def evaluate(conn, body, role):
    from domain.press_tables import evaluate as table_window
    offer = require(conn,TABLE,read(body,'code','code'))
    when = read(body,'at','int:0:10000000')
    window = table_window(conn,{'code':offer['table_code'],'starts':offer['starts'],'duration':offer['duration']},role)
    available = window['status']=='open' and when<offer['starts'] and not offer['withdrawn']
    if not available:
        return {'status':'unavailable','remaining':0,'reason':window['status'] if window['status']!='open' else 'offer_closed'}
    used = conn.execute("""SELECT count(*) FROM table_bookings b JOIN desk_offers o ON o.code=b.offer
        WHERE o.table_code=? AND b.withdrawn=0 AND b.state IN ('confirmed','completed')
        AND o.starts<? AND o.starts+o.duration>?""",(offer['table_code'],window['ends'],offer['starts'])).fetchone()[0]
    remaining = max(0,min(offer['stock'],window['stations'])-used)
    return {'status':'bookable' if remaining else 'sold_out','remaining':remaining,
            'table_revision':window['table_revision'],'offer_revision':offer['revision']}
