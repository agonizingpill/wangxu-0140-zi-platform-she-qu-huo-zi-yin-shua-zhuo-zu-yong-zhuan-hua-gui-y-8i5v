"""只有可接新租用的卡进入 CTR/CVR 推荐，观察量不足则保留基线。"""
import json
import math
from runtime.errors import BusinessError
from runtime.records import active, expect, pick, read, require, rows, terms


FIELDS = ('channel', 'prior_click', 'prior_no_click', 'prior_rent', 'prior_no_rent', 'horizon', 'minimum_views')
TABLE = 'promotion_models'


def values_for(conn, body):
    values = {
        'channel': read(body, 'channel', 'choice:public:members'),
        'prior_click': read(body, 'prior_click', 'int:1:1000'),
        'prior_no_click': read(body, 'prior_no_click', 'int:1:1000'),
        'prior_rent': read(body, 'prior_rent', 'int:1:1000'),
        'prior_no_rent': read(body, 'prior_no_rent', 'int:1:1000'),
        'horizon': read(body, 'horizon', 'int:1:10000'),
        'minimum_views': read(body, 'minimum_views', 'int:1:1000'),
    }

    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM promotion_models_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO promotion_models_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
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
        'INSERT INTO promotion_models(code, channel, prior_click, prior_no_click, prior_rent, prior_no_rent, horizon, minimum_views) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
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
        'UPDATE promotion_models SET channel=?, prior_click=?, prior_no_click=?, prior_rent=?, prior_no_rent=?, horizon=?, minimum_views=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE promotion_models SET withdrawn=1, revision=revision+1 WHERE code=?',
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
    matches = rows(conn, f'SELECT * FROM promotion_models WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'channel': 'choice:public:members', 'prior_click': 'int:1:1000', 'prior_no_click': 'int:1:1000', 'prior_rent': 'int:1:1000', 'prior_no_rent': 'int:1:1000', 'horizon': 'int:1:10000', 'minimum_views': 'int:1:1000'}
    return read(body, column, policies[column])


def evaluate(conn, body, role):
    from domain import desk_offers,table_bookings
    model = require(conn,TABLE,read(body,'code','code'),live=True)
    clock = read(body,'at','int:0:10000000')
    ranked, blocked = [],[]
    for row in rows(conn,'SELECT * FROM desk_offers WHERE channel=? AND withdrawn=0 ORDER BY code',(model['channel'],)):
        availability = desk_offers.evaluate(conn,{'code':row['code'],'at':clock},role)
        if availability['status']!='bookable':
            blocked.append(row['code'])
            continue
        stats = table_bookings.evaluate(conn,{'offer':row['code'],'at':clock,'horizon':model['horizon']},role)
        mature = stats['views']>=model['minimum_views']
        clicks, exposures, rents = (stats[key] if mature else 0 for key in ('clicks','views','conversions'))
        ctr = (model['prior_click']+clicks)/(model['prior_click']+model['prior_no_click']+exposures)
        cvr = (model['prior_rent']+rents)/(model['prior_rent']+model['prior_no_rent']+clicks)
        ranked.append({'offer':row['code'],'ctr':round(ctr,8),'cvr':round(cvr,8),'mature':mature,
                       'score':round(ctr*cvr,8),'offer_revision':availability['offer_revision'],
                       'table_revision':availability['table_revision'],'remaining':availability['remaining']})
    ranked.sort(key=lambda item:(-item['score'],item['offer']))
    return {'status':'servable' if ranked else 'no_live_offer','ranked':ranked,'blocked':blocked,
            'model_revision':model['revision'],'attribution_window':model['horizon']}
