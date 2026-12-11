"""Operating permissions and route names for the service."""
from domain import press_tables, desk_offers, offer_views, table_bookings, promotion_models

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
}

# Mutable evidence, revocations and revisions must be checked on every request.
NO_REPLAY = frozenset(OPERATIONS)
