"""备纸裁纸单：按两处授权看卡成数估计走法用量，并只下一刀。

叙事数据：街口与店里各 40 人看卡，街口 10 人点卡、店里 30 人点卡；
明天两份走法分别是街口 32/店里 8 与街口 8/店里 32，纸行只接 16 或 28 一刀。
"""
import threading
import time

from runtime.dispatch import invoke
from runtime.errors import BusinessError
from runtime.storage import connect
from tests.setup_case import Scenario

OFFER = 'CARD-R'
DAY = '2026-12-12'
STREET = 'street-corner'
SHOP = 'in-store'
BATCHES = [16, 28]


class PaperCuttingTests(Scenario):
    def setUp(self):
        super().setUp()
        self._seed_views()
        self._register_plans()

    def _seed_views(self):
        # 每处 40 笔已授权看卡：街口 10 次点卡，店里 30 次点卡；全部已过成熟时限。
        code = 0
        for surface, clicks in ((STREET, 10), (SHOP, 30)):
            for index in range(40):
                code += 1
                clicked = 605 if index < clicks else 0
                self.call('register-offer-view', {
                    'code': f'PV-{code:03d}',
                    'offer': OFFER,
                    'anon': f'G-{surface}-{index:02d}',
                    'seen_at': 600,
                    'clicked_at': clicked,
                    'consented': 1,
                    'surface': surface,
                    'batch_key': f'paper-batch-{code:03d}',
                })

    def _plan(self, code, plan, surface, views):
        return self.call('register-paper-plan', {
            'code': code,
            'offer': OFFER,
            'day': DAY,
            'plan': plan,
            'surface': surface,
            'expected_views': views,
        })

    def _register_plans(self):
        # 走法 A：街口 32、店里 8；走法 B：街口 8、店里 32。
        self.plan_a_street = self._plan('PP-A-STREET', 'route-a', STREET, 32)
        self.plan_a_shop = self._plan('PP-A-SHOP', 'route-a', SHOP, 8)
        self.plan_b_street = self._plan('PP-B-STREET', 'route-b', STREET, 8)
        self.plan_b_shop = self._plan('PP-B-SHOP', 'route-b', SHOP, 32)

    def _create_order(self, key='paper-order-key'):
        return invoke('create-paper-cutting-order', {
            'code': 'PCO-1',
            'offer': OFFER,
            'day': DAY,
            'allowed_batches': BATCHES,
        }, 'operator', self.path, key)

    def test_rates_match_authorized_view_records(self):
        self.assertAlmostEqual(self.plan_a_street['rate'], 0.25)
        self.assertEqual(self.plan_a_street['evidence_views'], 40)
        self.assertEqual(self.plan_a_street['evidence_clicks'], 10)
        self.assertAlmostEqual(self.plan_a_shop['rate'], 0.75)
        self.assertEqual(self.plan_a_shop['evidence_views'], 40)
        self.assertEqual(self.plan_a_shop['evidence_clicks'], 30)

    def test_each_route_uses_record_based_sheet_counts(self):
        # 走法 A：32*0.25 + 8*0.75 = 8 + 6 = 14 张。
        self.assertEqual(self.plan_a_street['needed_sheets'], 8)
        self.assertEqual(self.plan_a_shop['needed_sheets'], 6)
        # 走法 B：8*0.25 + 32*0.75 = 2 + 24 = 26 张。
        self.assertEqual(self.plan_b_street['needed_sheets'], 2)
        self.assertEqual(self.plan_b_shop['needed_sheets'], 24)

    def test_order_picks_28_sheets_and_exposes_shortage_and_surplus(self):
        order = self._create_order()
        self.assertEqual(order['selected_batch'], 28)
        self.assertEqual(order['feasible_batches'], [28])
        # 推荐里的五成口径只会备 20 张，和按成数算出的 14/26 并列展示。
        self.assertEqual(order['baseline_half_rate_sheets'], 20)
        evaluation = {item['batch']: item for item in order['batch_evaluation']}
        self.assertFalse(evaluation[16]['feasible'])
        self.assertTrue(evaluation[28]['feasible'])
        plan_rows = {row['plan']: row for row in evaluation[16]['plans']}
        self.assertEqual(plan_rows['route-a']['shortage'], 0)
        self.assertEqual(plan_rows['route-a']['surplus'], 2)
        self.assertEqual(plan_rows['route-b']['shortage'], 10)
        self.assertEqual(plan_rows['route-b']['surplus'], 0)
        plan_rows = {row['plan']: row for row in evaluation[28]['plans']}
        self.assertEqual(plan_rows['route-a']['surplus'], 14)
        self.assertEqual(plan_rows['route-b']['surplus'], 2)
        self.assertTrue(all(row['shortage'] == 0 for row in plan_rows.values()))

    def test_no_feasible_batch_is_rejected_without_cutting(self):
        # 只接 16 一刀时，走法 B 会缺 10 张，拒绝开单而不是让后到的人领不到。
        with self.assertRaises(BusinessError) as raised:
            invoke('create-paper-cutting-order', {
                'code': 'PCO-SMALL',
                'offer': OFFER,
                'day': DAY,
                'allowed_batches': [16],
            }, 'operator', self.path)
        self.assertEqual(raised.exception.code, 'no_feasible_batch')
        with self.assertRaises(BusinessError):
            self.call('get-paper-cutting-order', {'offer': OFFER, 'day': DAY}, 'viewer')

    def test_query_by_card_and_day_shows_booking_and_per_plan_gap(self):
        self._create_order()
        order = self.call('get-paper-cutting-order', {'offer': OFFER, 'day': DAY}, 'viewer')
        self.assertEqual(order['selected_batch'], 28)
        self.assertIsNone(order['chosen_plan'])
        totals = {item['plan']: item['needed_sheets'] for item in order['plans']}
        self.assertEqual(totals, {'route-a': 14, 'route-b': 26})

    def test_late_leader_message_registers_final_route_without_recutting(self):
        self._create_order()
        finalized = invoke('finalize-paper-cutting-order', {
            'code': 'PCO-1',
            'plan': 'route-b',
        }, 'operator', self.path, 'finalize-key')
        self.assertEqual(finalized['selected_batch'], 28)
        self.assertEqual(finalized['chosen_plan'], 'route-b')
        self.assertEqual(finalized['final_outcome']['needed_sheets'], 26)
        self.assertEqual(finalized['final_outcome']['shortage'], 0)
        self.assertEqual(finalized['final_outcome']['surplus'], 2)
        viewed = self.call('get-paper-cutting-order', {'offer': OFFER, 'day': DAY}, 'viewer')
        self.assertEqual(viewed['chosen_plan'], 'route-b')
        self.assertEqual(viewed['final_outcome']['surplus'], 2)
        with connect(self.path) as conn:
            stored = conn.execute('SELECT selected_batch FROM paper_cutting_orders WHERE code=?', ('PCO-1',)).fetchone()
        self.assertEqual(stored['selected_batch'], 28)

    def test_switching_finalized_route_is_rejected(self):
        self._create_order()
        invoke('finalize-paper-cutting-order', {'code': 'PCO-1', 'plan': 'route-a'},
               'operator', self.path, 'finalize-key')
        with self.assertRaises(BusinessError) as raised:
            self.call('finalize-paper-cutting-order', {'code': 'PCO-1', 'plan': 'route-b'}, 'operator')
        self.assertEqual(raised.exception.code, 'finalized')

    def test_retry_with_same_key_does_not_duplicate_or_recut(self):
        first = self._create_order('stable-key')
        second = self._create_order('stable-key')
        self.assertEqual(first, second)
        with connect(self.path) as conn:
            count = conn.execute('SELECT count(*) FROM paper_cutting_orders').fetchone()[0]
            replies = conn.execute(
                "SELECT count(*) FROM service_replies WHERE operation='create-paper-cutting-order'"
            ).fetchone()[0]
        self.assertEqual(count, 1)
        self.assertEqual(replies, 1)

    def test_same_key_with_different_body_is_rejected(self):
        self._create_order('stable-key')
        with self.assertRaises(BusinessError) as raised:
            invoke('create-paper-cutting-order', {
                'code': 'PCO-1',
                'offer': OFFER,
                'day': DAY,
                'allowed_batches': [16],
            }, 'operator', self.path, 'stable-key')
        self.assertEqual(raised.exception.status, 409)

    def test_two_operators_submitting_together_result_in_one_order(self):
        barrier = threading.Barrier(2)
        outcomes = []

        def submit(result, key):
            barrier.wait()
            try:
                result.append(invoke('create-paper-cutting-order', {
                    'code': 'PCO-1',
                    'offer': OFFER,
                    'day': DAY,
                    'allowed_batches': BATCHES,
                }, 'operator', self.path, key))
            except BusinessError as error:
                result.append(error.payload())

        first, second = [], []
        threads = [
            threading.Thread(target=submit, args=(first, 'operator-one')),
            threading.Thread(target=submit, args=(second, 'operator-two')),
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        with connect(self.path) as conn:
            count = conn.execute('SELECT count(*) FROM paper_cutting_orders').fetchone()[0]
        self.assertEqual(count, 1)
        # 纸行只接一刀：一个请求成功，另一个被单卡单日唯一约束挡下。
        statuses = [payload.get('selected_batch') or payload.get('error') for payload in (first + second)]
        self.assertIn(28, statuses)
        self.assertIn('single_order', statuses)

    def test_forty_reads_complete_quickly_with_full_estimates(self):
        self._create_order()
        within_budget = 0
        for _ in range(40):
            start = time.perf_counter()
            order = self.call('get-paper-cutting-order', {'offer': OFFER, 'day': DAY}, 'viewer')
            elapsed_ms = (time.perf_counter() - start) * 1000
            self.assertEqual(len(order['batch_evaluation']), 2)
            self.assertEqual(order['selected_batch'], 28)
            if elapsed_ms <= 8:
                within_budget += 1
        self.assertGreaterEqual(within_budget, 38)

    def test_viewer_cannot_register_plans_or_orders(self):
        self.rejected('register-paper-plan', {
            'code': 'PP-X', 'offer': OFFER, 'day': DAY,
            'plan': 'route-a', 'surface': STREET, 'expected_views': 10,
        }, 'forbidden', 'viewer')
        self.rejected('create-paper-cutting-order', {
            'code': 'PCO-X', 'offer': OFFER, 'day': DAY, 'allowed_batches': BATCHES,
        }, 'forbidden', 'viewer')

    def test_plan_without_authorized_evidence_is_rejected(self):
        with self.assertRaises(BusinessError) as raised:
            self.call('register-paper-plan', {
                'code': 'PP-UNKNOWN', 'offer': OFFER, 'day': DAY,
                'plan': 'route-c', 'surface': 'rooftop', 'expected_views': 10,
            })
        self.assertEqual(raised.exception.code, 'missing_evidence')

    def test_browse_plans_lists_both_routes(self):
        listing = self.call('browse-paper-plan', {'offer': OFFER, 'day': DAY, 'limit': 10}, 'viewer')
        self.assertEqual(len(listing['items']), 4)
        self.assertEqual({item['plan'] for item in listing['items']}, {'route-a', 'route-b'})
