"""预约窗导流卡的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class DeskOffersTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-desk-offer', {'code': 'CARD-R', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-desk-offer', {'code': 'CARD-R'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'CARD-R', 'table_code': 'TABLE-R', 'channel': 'public', 'starts': 930, 'duration': 40, 'stock': 2, 'placement': '东窗口 1 时段'}
        payload['code'] = ' bad / internal '
        self.rejected('register-desk-offer', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-desk-offer')['items']), 1)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-desk-offer', {'code': 'CARD-R', 'table_code': 'TABLE-R', 'channel': 'public', 'starts': 930, 'duration': 40, 'stock': 2, 'placement': '东窗口 1 时段'}, 'duplicate_code')
        history = self.call('revisions-desk-offer', {'code': 'CARD-R'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'CARD-R')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-desk-offer', {'code': 'CARD-R', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-desk-offer', {'code': 'CARD-R'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-desk-offer', {'code': 'CARD-R', 'if_revision': 1})
        self.assertNotIn('CARD-R', [row['code'] for row in self.call('browse-desk-offer')['items']])
        changes = self.call('revisions-desk-offer', {'code': 'CARD-R'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-desk-offer', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-desk-offer', {'table_code': 'TABLE-R'}, 'viewer')['items']
        self.assertTrue(any(row['code'] == 'CARD-R' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-desk-offer', {'code': 'CARD-R', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-desk-offer', {'code': 'CARD-R'}, 'viewer')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-desk-offer', {'code': 'CARD-R', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-desk-offer', {'code': 'CARD-R'})['revisions']), 1)

    def test_confirmed_seat_consumes_visible_offer(self):
        result = self.call('desk-offer-capacity', {'code': 'CARD-R', 'at': 800})
        self.assertEqual(result['status'], 'bookable')
        self.assertEqual(result['remaining'], 1)

    def test_past_card_no_longer_shown(self):
        result = self.call('desk-offer-capacity', {'code': 'CARD-R', 'at': 930})
        self.assertEqual(result['status'], 'unavailable')
