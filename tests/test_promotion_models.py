"""双阶段估计发布口径的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class PromotionModelsTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-offer-model', {'code': 'MODEL-2', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-offer-model', {'code': 'MODEL-2'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'MODEL-2', 'channel': 'public', 'prior_click': 1, 'prior_no_click': 2, 'prior_rent': 1, 'prior_no_rent': 3, 'horizon': 60, 'minimum_views': 2}
        payload['code'] = ' bad / internal '
        self.rejected('register-offer-model', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-offer-model')['items']), 1)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-offer-model', {'code': 'MODEL-2', 'channel': 'public', 'prior_click': 1, 'prior_no_click': 2, 'prior_rent': 1, 'prior_no_rent': 3, 'horizon': 60, 'minimum_views': 2}, 'duplicate_code')
        history = self.call('revisions-offer-model', {'code': 'MODEL-2'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'MODEL-2')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-offer-model', {'code': 'MODEL-2', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-offer-model', {'code': 'MODEL-2'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-offer-model', {'code': 'MODEL-2', 'if_revision': 1})
        self.assertNotIn('MODEL-2', [row['code'] for row in self.call('browse-offer-model')['items']])
        changes = self.call('revisions-offer-model', {'code': 'MODEL-2'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-offer-model', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-offer-model', {'channel': 'public'}, 'viewer')['items']
        self.assertTrue(any(row['code'] == 'MODEL-2' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-offer-model', {'code': 'MODEL-2', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-offer-model', {'code': 'MODEL-2'}, 'viewer')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-offer-model', {'code': 'MODEL-2', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-offer-model', {'code': 'MODEL-2'})['revisions']), 1)

    def test_posterior_uses_distinct_denominators(self):
        report = self.call('rank-desk-offers',{'code':'MODEL-2','at':810})
        candidate = report['ranked'][0]
        self.assertAlmostEqual(candidate['ctr'], 0.4)
        self.assertAlmostEqual(candidate['cvr'], 0.4)
        self.assertAlmostEqual(candidate['score'], 0.16)

    def test_no_consent_contaminates_neither_probability(self):
        self.call('revise-offer-view',{'code':'V-01','if_revision':1,'consented':0})
        candidate = self.call('rank-desk-offers',{'code':'MODEL-2','at':810})['ranked'][0]
        self.assertFalse(candidate['mature'])
        self.assertAlmostEqual(candidate['cvr'],0.25)

    def test_available_slot_can_be_recommended(self):
        result = self.call('rank-desk-offers', {'code': 'MODEL-2', 'at': 810})
        self.assertEqual(result['status'], 'servable')
        self.assertEqual(result['model_revision'], 1)
