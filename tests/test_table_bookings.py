"""租用盖戳的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class TableBookingsTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-desk-rental', {'code': 'RENT-11', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-desk-rental', {'code': 'RENT-11'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'RENT-11', 'offer': 'CARD-R', 'anon': 'G5-O55', 'confirmed_at': 652, 'state': 'confirmed', 'receipt': 'RH-131', 'stamp': '志愿者台签'}
        payload['code'] = ' bad / internal '
        self.rejected('register-desk-rental', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-desk-rental')['items']), 1)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-desk-rental', {'code': 'RENT-11', 'offer': 'CARD-R', 'anon': 'G5-O55', 'confirmed_at': 652, 'state': 'confirmed', 'receipt': 'RH-131', 'stamp': '志愿者台签'}, 'duplicate_code')
        history = self.call('revisions-desk-rental', {'code': 'RENT-11'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'RENT-11')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-desk-rental', {'code': 'RENT-11', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-desk-rental', {'code': 'RENT-11'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-desk-rental', {'code': 'RENT-11', 'if_revision': 1})
        self.assertNotIn('RENT-11', [row['code'] for row in self.call('browse-desk-rental')['items']])
        changes = self.call('revisions-desk-rental', {'code': 'RENT-11'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-desk-rental', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-desk-rental', {'offer': 'CARD-R'}, 'viewer')['items']
        self.assertTrue(any(row['code'] == 'RENT-11' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-desk-rental', {'code': 'RENT-11', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-desk-rental', {'code': 'RENT-11'}, 'viewer')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-desk-rental', {'code': 'RENT-11', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-desk-rental', {'code': 'RENT-11'})['revisions']), 1)

    def test_refund_leaves_previous_click_but_removes_label(self):
        self.call('revise-desk-rental',{'code':'RENT-11','if_revision':1,'state':'refunded'})
        statistics = self.call('attribute-desk-rentals',{'offer':'CARD-R','at':810,'horizon':60})
        self.assertEqual((statistics['clicks'],statistics['conversions']),(1,0))

    def test_one_rent_follows_one_click(self):
        result = self.call('attribute-desk-rentals', {'offer': 'CARD-R', 'at': 810, 'horizon': 60})
        self.assertEqual(result['views'], 2)
        self.assertEqual(result['clicks'], 1)
        self.assertEqual(result['conversions'], 1)

    def test_rent_not_mature_same_day(self):
        result = self.call('attribute-desk-rentals', {'offer': 'CARD-R', 'at': 650, 'horizon': 60})
        self.assertEqual(result['conversions'], 0)

    def test_attribution_waits_for_complete_post_click_window(self):
        before = self.call('attribute-desk-rentals',{'offer':'CARD-R','at':673,'horizon':60})
        close = self.call('attribute-desk-rentals',{'offer':'CARD-R','at':675,'horizon':60})
        self.assertEqual((before['views'],before['clicks'],before['conversions']),(1,0,0))
        self.assertEqual((close['views'],close['clicks'],close['conversions']),(2,1,1))

    def test_known_immature_last_click_never_credits_an_older_offer(self):
        self.call('register-desk-offer',{'code':'CARD-P','table_code':'TABLE-R','channel':'public',
                  'starts':930,'duration':40,'stock':2,'placement':'次窗口'})
        self.call('register-offer-view',{'code':'V-P','offer':'CARD-P','anon':'G5-O55','seen_at':630,
                  'clicked_at':640,'consented':1,'surface':'east-board','batch_key':'second-impression'})
        earlier = self.call('attribute-desk-rentals',{'offer':'CARD-R','at':680,'horizon':60})
        pending = self.call('attribute-desk-rentals',{'offer':'CARD-P','at':680,'horizon':60})
        matured = self.call('attribute-desk-rentals',{'offer':'CARD-P','at':700,'horizon':60})
        self.assertEqual((earlier['conversions'],pending['conversions'],matured['conversions']),(0,0,1))
        self.assertEqual(matured['assignments'],[{'view':'V-P','booking':'RENT-11'}])
