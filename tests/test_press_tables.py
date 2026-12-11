"""活字桌开放档期的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class PressTablesTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-print-table', {'code': 'TABLE-R', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-print-table', {'code': 'TABLE-R'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'TABLE-R', 'room': 'east', 'stations': 2, 'opens': 600, 'closes': 1200, 'maintenance': 0, 'specialty': 'ticket'}
        payload['code'] = ' bad / internal '
        self.rejected('register-print-table', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-print-table')['items']), 1)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-print-table', {'code': 'TABLE-R', 'room': 'east', 'stations': 2, 'opens': 600, 'closes': 1200, 'maintenance': 0, 'specialty': 'ticket'}, 'duplicate_code')
        history = self.call('revisions-print-table', {'code': 'TABLE-R'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'TABLE-R')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-print-table', {'code': 'TABLE-R', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-print-table', {'code': 'TABLE-R'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-print-table', {'code': 'TABLE-R', 'if_revision': 1})
        self.assertNotIn('TABLE-R', [row['code'] for row in self.call('browse-print-table')['items']])
        changes = self.call('revisions-print-table', {'code': 'TABLE-R'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-print-table', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-print-table', {'room': 'east'}, 'viewer')['items']
        self.assertTrue(any(row['code'] == 'TABLE-R' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-print-table', {'code': 'TABLE-R', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-print-table', {'code': 'TABLE-R'}, 'viewer')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-print-table', {'code': 'TABLE-R', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-print-table', {'code': 'TABLE-R'})['revisions']), 1)

    def test_end_exactly_closing_allowed(self):
        result = self.call('table-operating-window', {'code': 'TABLE-R', 'starts': 1170, 'duration': 30})
        self.assertEqual(result['status'], 'open')

    def test_rent_crosses_closing_time(self):
        result = self.call('table-operating-window', {'code': 'TABLE-R', 'starts': 1171, 'duration': 30})
        self.assertEqual(result['status'], 'outside_table_hours')
