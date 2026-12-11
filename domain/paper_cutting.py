"""按已授权看卡记录的两处成数登记走法，并开一张只下一刀的裁纸单。

估计口径不采用推荐里固定的五成，而是从该桌卡已成熟、已授权且未撤销的
看卡记录中，按触点（surface）分别汇总看卡与点卡，得到各处自己的成数。
纸行只接收固定张数的整刀，且当天只送一刀：刀数必须让两种走法都不缺纸，
在此前提下选最小一刀以减少印了日期却隔天作废的余纸。
"""
import json
from decimal import ROUND_HALF_UP, Decimal

from runtime.errors import BusinessError
from runtime.records import expect, pick, read, require, rows

PLAN_FIELDS = ('offer', 'day', 'plan', 'surface', 'expected_views')
ROUTE_TABLE = 'paper_plan_routes'
PLAN_TABLE = 'paper_plan_surfaces'
ORDER_TABLE = 'paper_cutting_orders'
DAY_POLICY = 'text'


def _read_day(body):
    day = read(body, 'day', DAY_POLICY)
    parts = day.split('-')
    if len(parts) != 3 or not all(part.isdigit() for part in parts):
        raise BusinessError('day must use an ISO YYYY-MM-DD date', 400, code='invalid_field')
    year, month, date = (int(part) for part in parts)
    if not (1 <= month <= 12 and 1 <= date <= 31 and 1000 <= year <= 9999):
        raise BusinessError('day must use an ISO YYYY-MM-DD date', 400, code='invalid_field')
    return day


def _half_up(value):
    """按业务习惯四舍五入到整张，避免银行家舍入少备半张纸。"""
    return int(Decimal(str(value)).quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def surface_stats(connection, offer):
    """返回每个触点已授权看卡记录的看卡数、点卡数与成数。"""
    records = rows(
        connection,
        """SELECT surface,
                  COUNT(*) AS views,
                  SUM(CASE WHEN clicked_at > 0 THEN 1 ELSE 0 END) AS clicks
             FROM offer_views
            WHERE offer=? AND consented=1 AND withdrawn=0
            GROUP BY surface
            ORDER BY surface""",
        (offer,),
    )
    stats = {}
    for row in records:
        rate = row['clicks'] / row['views'] if row['views'] else 0.0
        stats[row['surface']] = {
            'surface': row['surface'],
            'views': row['views'],
            'clicks': row['clicks'],
            'rate': rate,
        }
    return stats


def _plan_estimate(connection, offer, surface, expected_views):
    stats = surface_stats(connection, offer)
    evidence = stats.get(surface)
    if evidence is None or evidence['views'] == 0:
        raise BusinessError(
            f'No authorized offer-view evidence for surface {surface}',
            409, code='missing_evidence',
        )
    rate = evidence['rate']
    needed = _half_up(expected_views * rate)
    return evidence, rate, needed


def register_plan(connection, body, role):
    """登记某一日期、某一走法在一个触点上的来客量与按成数估出的用纸量。"""
    code = read(body, 'code', 'code')
    expect(body, ('code', *PLAN_FIELDS))
    offer = read(body, 'offer', 'code')
    day = _read_day(body)
    plan = read(body, 'plan', 'code')
    surface = read(body, 'surface', 'code')
    expected_views = read(body, 'expected_views', 'int:1:1000000')
    require(connection, 'desk_offers', offer, live=True)
    if pick(connection, PLAN_TABLE, code):
        raise BusinessError('Existing paper plan code has its own history', code='duplicate_code')
    duplicate_surface = connection.execute(
        'SELECT 1 FROM paper_plan_surfaces WHERE offer=? AND day=? AND plan_code=? AND surface=?',
        (offer, day, plan, surface),
    ).fetchone()
    if duplicate_surface is not None:
        raise BusinessError('This route already carries an estimate for that surface', code='duplicate_surface')
    evidence, rate, needed = _plan_estimate(connection, offer, surface, expected_views)
    connection.execute(
        'INSERT OR IGNORE INTO paper_plan_routes(offer, day, plan_code) VALUES (?, ?, ?)',
        (offer, day, plan),
    )
    connection.execute(
        """INSERT INTO paper_plan_surfaces
               (code, offer, day, plan_code, surface, expected_views, rate, needed_sheets)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (code, offer, day, plan, surface, expected_views, rate, needed),
    )
    return {
        'code': code,
        'offer': offer,
        'day': day,
        'plan': plan,
        'surface': surface,
        'expected_views': expected_views,
        'rate': rate,
        'needed_sheets': needed,
        'evidence_views': evidence['views'],
        'evidence_clicks': evidence['clicks'],
    }


def _plans_for_day(connection, offer, day):
    return rows(
        connection,
        """SELECT * FROM paper_plan_surfaces
           WHERE offer=? AND day=?
           ORDER BY plan_code, surface""",
        (offer, day),
    )


def _plan_totals(connection, offer, day):
    plans = _plans_for_day(connection, offer, day)
    grouped = {}
    for row in plans:
        bucket = grouped.setdefault(row['plan_code'], {
            'plan': row['plan_code'],
            'surfaces': [],
            'needed_sheets': 0,
        })
        bucket['surfaces'].append({
            'surface': row['surface'],
            'expected_views': row['expected_views'],
            'rate': row['rate'],
            'needed_sheets': row['needed_sheets'],
        })
        bucket['needed_sheets'] += row['needed_sheets']
    return sorted(grouped.values(), key=lambda item: item['plan'])


def _read_batches(body):
    batches = body.get('allowed_batches')
    if not isinstance(batches, list) or not batches:
        raise BusinessError('allowed_batches must be a non-empty list', 400, code='invalid_field')
    cleaned = []
    for value in batches:
        if type(value) is not int or not 1 <= value <= 1000000:
            raise BusinessError('allowed_batches must contain positive integers', 400, code='invalid_field')
        cleaned.append(value)
    if len(set(cleaned)) != len(cleaned):
        raise BusinessError('allowed_batches must not repeat a batch', 400, code='invalid_field')
    return sorted(cleaned)


def _evaluate_batches(batches, plan_totals):
    """对每一刀给出各走法的缺/余，并判定是否能保证两种走法都不缺纸。"""
    evaluated = []
    for batch in batches:
        per_plan = []
        feasible = True
        for plan in plan_totals:
            needed = plan['needed_sheets']
            shortage = max(0, needed - batch)
            surplus = max(0, batch - needed)
            if shortage:
                feasible = False
            per_plan.append({
                'plan': plan['plan'],
                'needed_sheets': needed,
                'shortage': shortage,
                'surplus': surplus,
            })
        evaluated.append({
            'batch': batch,
            'feasible': feasible,
            'plans': per_plan,
        })
    return evaluated


def create_order(connection, body, role):
    """为某桌卡某天开裁纸单：在能保证不缺纸的刀里选最小一刀。"""
    code = read(body, 'code', 'code')
    expect(body, ('code', 'offer', 'day', 'allowed_batches'))
    offer = read(body, 'offer', 'code')
    day = _read_day(body)
    batches = _read_batches(body)
    require(connection, 'desk_offers', offer, live=True)
    # 纸行当天只接一刀：单卡单日唯一约束优先于单号自身的去重。
    existing = connection.execute(
        'SELECT code FROM paper_cutting_orders WHERE offer=? AND day=?',
        (offer, day),
    ).fetchone()
    if existing is not None:
        raise BusinessError('Only one cutting order is accepted per card and day', code='single_order')
    if pick(connection, ORDER_TABLE, code):
        raise BusinessError('Existing cutting order code has its own history', code='duplicate_code')
    plan_totals = _plan_totals(connection, offer, day)
    if not plan_totals:
        raise BusinessError('Register at least one paper plan before cutting paper', 409, code='missing_plan')
    evidence = surface_stats(connection, offer)
    evaluated = _evaluate_batches(batches, plan_totals)
    feasible_batches = [item['batch'] for item in evaluated if item['feasible']]
    if not feasible_batches:
        raise BusinessError(
            'No allowed batch covers every plan; later visitors would miss a print',
            409, code='no_feasible_batch',
        )
    selected = min(feasible_batches)
    # 推荐里固定的五成口径：每个走法来客总量相同，五成即总量的一半。
    plan_views = [sum(item['expected_views'] for item in plan['surfaces']) for plan in plan_totals]
    baseline_views = plan_views[0] if plan_views else 0
    connection.execute(
        """INSERT INTO paper_cutting_orders(code, offer, day, selected_batch, allowed_batches)
           VALUES (?, ?, ?, ?, ?)""",
        (code, offer, day, selected, json.dumps(batches)),
    )
    return {
        'code': code,
        'offer': offer,
        'day': day,
        'selected_batch': selected,
        'allowed_batches': batches,
        'feasible_batches': feasible_batches,
        'chosen_plan': None,
        'plans': plan_totals,
        'batch_evaluation': evaluated,
        'baseline_half_rate_sheets': _half_up(baseline_views * 0.5),
        'surface_rates': sorted(evidence.values(), key=lambda item: item['surface']),
    }


def finalize_order(connection, body, role):
    """领队准信晚到：在原单上登记最终走法，下刀张数保持不变。"""
    code = read(body, 'code', 'code')
    expect(body, ('code', 'plan'))
    plan = read(body, 'plan', 'code')
    order = require(connection, ORDER_TABLE, code)
    known = {row['plan_code'] for row in _plans_for_day(connection, order['offer'], order['day'])}
    if plan not in known:
        raise BusinessError('Final route was never registered for this card day', 404, code='unknown_plan')
    if order['chosen_plan'] is not None:
        if order['chosen_plan'] != plan:
            raise BusinessError('Cutting order already names a different final route', code='finalized')
        return _order_view(connection, order)
    connection.execute(
        'UPDATE paper_cutting_orders SET chosen_plan=?, finalized_at=CURRENT_TIMESTAMP WHERE code=?',
        (plan, code),
    )
    refreshed = require(connection, ORDER_TABLE, code)
    return _order_view(connection, refreshed)


def _order_view(connection, order):
    plan_totals = _plan_totals(connection, order['offer'], order['day'])
    batches = json.loads(order['allowed_batches'])
    evaluated = _evaluate_batches(batches, plan_totals)
    selected_batch = order['selected_batch']
    final = None
    if order['chosen_plan'] is not None:
        chosen = next(item for item in plan_totals if item['plan'] == order['chosen_plan'])
        final = {
            'plan': order['chosen_plan'],
            'needed_sheets': chosen['needed_sheets'],
            'shortage': max(0, chosen['needed_sheets'] - selected_batch),
            'surplus': max(0, selected_batch - chosen['needed_sheets']),
        }
    return {
        'code': order['code'],
        'offer': order['offer'],
        'day': order['day'],
        'selected_batch': selected_batch,
        'allowed_batches': batches,
        'chosen_plan': order['chosen_plan'],
        'finalized_at': order['finalized_at'],
        'plans': plan_totals,
        'batch_evaluation': evaluated,
        'final_outcome': final,
    }


def get_order(connection, body, role):
    """按日期和桌卡对应的单号查单：订了多少张，各走法缺几张或剩几张。"""
    if 'code' in body:
        expect(body, ('code',))
        order = require(connection, ORDER_TABLE, read(body, 'code', 'code'))
    else:
        expect(body, ('offer', 'day'))
        offer = read(body, 'offer', 'code')
        day = _read_day(body)
        order = connection.execute(
            'SELECT * FROM paper_cutting_orders WHERE offer=? AND day=?',
            (offer, day),
        ).fetchone()
        if order is None:
            raise BusinessError('No cutting order for this card and day', 404, code='unknown_reference')
        order = dict(order)
    return _order_view(connection, order)


def browse_plans(connection, body, role):
    expect(body, ('offer', 'day', 'limit', 'after'))
    offer = read(body, 'offer', 'code')
    day = _read_day(body)
    limit = read(body, 'limit', 'int:1:100', default=30)
    require(connection, 'desk_offers', offer)
    matches = rows(
        connection,
        """SELECT code, offer, day, plan_code AS plan, surface, expected_views, rate, needed_sheets
             FROM paper_plan_surfaces
            WHERE offer=? AND day=? AND code > ?
            ORDER BY code
            LIMIT ?""",
        (offer, day, body.get('after') or '', limit + 1),
    )
    return {'items': matches[:limit], 'next': matches[limit - 1]['code'] if len(matches) > limit else None}
