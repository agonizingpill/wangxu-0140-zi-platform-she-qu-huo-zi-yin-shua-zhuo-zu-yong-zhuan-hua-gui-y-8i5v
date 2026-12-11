"""Operating permissions and route names for the service."""
from domain import press_tables, desk_offers, offer_views, table_bookings, promotion_models, paper_cutting

ALL = ('admin', 'operator', 'viewer')
TEAM = ('admin', 'operator')
ADMIN = ('admin',)

OPERATIONS = {
    'register-print-table': (press_tables.register, TEAM),
    'revise-print-table': (press_tables.revise, TEAM),
    'withdraw-print-table': (press_tables.withdraw, ADMIN),
    'browse-print-table': (press_tables.browse, ALL),
    'revisions-print-table': (press_tables.revisions, TEAM),
    'get-print-table': (press_tables.current, ALL),
    'table-operating-window': (press_tables.evaluate, ALL),
    'register-desk-offer': (desk_offers.register, TEAM),
    'revise-desk-offer': (desk_offers.revise, TEAM),
    'withdraw-desk-offer': (desk_offers.withdraw, ADMIN),
    'browse-desk-offer': (desk_offers.browse, ALL),
    'revisions-desk-offer': (desk_offers.revisions, TEAM),
    'get-desk-offer': (desk_offers.current, ALL),
    'desk-offer-capacity': (desk_offers.evaluate, ALL),
    'register-offer-view': (offer_views.register, TEAM),
    'revise-offer-view': (offer_views.revise, TEAM),
    'withdraw-offer-view': (offer_views.withdraw, ADMIN),
    'browse-offer-view': (offer_views.browse, ALL),
    'revisions-offer-view': (offer_views.revisions, TEAM),
    'get-offer-view': (offer_views.current, ALL),
    'mature-offer-views': (offer_views.evaluate, ALL),
    'register-desk-rental': (table_bookings.register, TEAM),
    'revise-desk-rental': (table_bookings.revise, TEAM),
    'withdraw-desk-rental': (table_bookings.withdraw, ADMIN),
    'browse-desk-rental': (table_bookings.browse, ALL),
    'revisions-desk-rental': (table_bookings.revisions, TEAM),
    'get-desk-rental': (table_bookings.current, ALL),
    'attribute-desk-rentals': (table_bookings.evaluate, ALL),
    'register-offer-model': (promotion_models.register, TEAM),
    'revise-offer-model': (promotion_models.revise, TEAM),
    'withdraw-offer-model': (promotion_models.withdraw, ADMIN),
    'browse-offer-model': (promotion_models.browse, ALL),
    'revisions-offer-model': (promotion_models.revisions, TEAM),
    'get-offer-model': (promotion_models.current, ALL),
    'rank-desk-offers': (promotion_models.evaluate, ALL),
    'register-paper-plan': (paper_cutting.register_plan, TEAM),
    'browse-paper-plan': (paper_cutting.browse_plans, ALL),
    'create-paper-cutting-order': (paper_cutting.create_order, TEAM),
    'finalize-paper-cutting-order': (paper_cutting.finalize_order, TEAM),
    'get-paper-cutting-order': (paper_cutting.get_order, ALL),
}

# 裁纸单开单和领队准信登记可能被客户端重试，需要按请求键幂等重放；
# 其余涉及可变证据、撤销与修订的读操作仍必须在每次请求看到最新已提交策略。
REPLAYABLE = frozenset({'create-paper-cutting-order', 'finalize-paper-cutting-order'})
NO_REPLAY = frozenset(OPERATIONS) - REPLAYABLE
