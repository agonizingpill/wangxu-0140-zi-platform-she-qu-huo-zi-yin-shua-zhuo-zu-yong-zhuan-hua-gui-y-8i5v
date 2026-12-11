"""曝光点击事件的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class OfferViewsTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-offer-view', {'code': 'V-01', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-offer-view', {'code': 'V-01'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'V-01', 'offer': 'CARD-R', 'anon': 'G5-O55', 'seen_at': 610, 'clicked_at': 615, 'consented': 1, 'surface': 'east-board', 'batch_key': 'reader-65'}
        payload['code'] = ' bad / internal '
        self.rejected('register-offer-view', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-offer-view')['items']), 3)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-offer-view', {'code': 'V-01', 'offer': 'CARD-R', 'anon': 'G5-O55', 'seen_at': 610, 'clicked_at': 615, 'consented': 1, 'surface': 'east-board', 'batch_key': 'reader-65'}, 'duplicate_code')
        history = self.call('revisions-offer-view', {'code': 'V-01'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'V-01')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-offer-view', {'code': 'V-01', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-offer-view', {'code': 'V-01'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-offer-view', {'code': 'V-01', 'if_revision': 1})
        self.assertNotIn('V-01', [row['code'] for row in self.call('browse-offer-view')['items']])
        changes = self.call('revisions-offer-view', {'code': 'V-01'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-offer-view', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-offer-view', {'offer': 'CARD-R'}, 'viewer')['items']
        self.assertTrue(any(row['code'] == 'V-01' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-offer-view', {'code': 'V-01', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-offer-view', {'code': 'V-01'}, 'viewer')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-offer-view', {'code': 'V-01', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-offer-view', {'code': 'V-01'})['revisions']), 1)

    def test_incomplete_window_not_counted(self):
        result = self.call('mature-offer-views', {'offer': 'CARD-R', 'at': 620, 'wait': 30})
        self.assertEqual(result['views'], 0)

    def test_one_touch_counts_click_without_confusing_dirty_row(self):
        result = self.call('mature-offer-views', {'offer': 'CARD-R', 'at': 810, 'wait': 40})
        self.assertEqual(result['views'], 2)
        self.assertEqual(result['clicks'], 1)
        self.assertEqual(result['dirty'], ['V-INC'])
