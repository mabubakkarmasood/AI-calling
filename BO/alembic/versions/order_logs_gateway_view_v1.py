"""SQL view order_logs: Stripe gateway export-style columns over tenant_payment_activity_logs.

Revision ID: order_logs_gateway_view_v1
Revises: pay_log_audience_v1

The view is for DB tools (e.g. SQL clients). log_id is the row UUID as text (stable).
order_id = Stripe subscription id when set, else tenant UUID. customer_id = tenant UUID.
category is left blank (reserved). scope/method/url classify Stripe webhooks vs app traffic.
"""
from alembic import op

revision = "order_logs_gateway_view_v1"
down_revision = "pay_log_audience_v1"
branch_labels = None
depends_on = None

_VIEW_SQL = """
CREATE OR REPLACE VIEW order_logs AS
SELECT
  l.id::text AS log_id,
  COALESCE(t.stripe_subscription_id, t.id::text) AS order_id,
  t.id::text AS customer_id,
  NULL::varchar(255) AS category,
  CASE
    WHEN l.http_path IS NOT NULL AND lower(l.http_path) LIKE '%webhook%' THEN 'stripe_webhook'
    WHEN l.log_kind = 'checkout_journey' THEN 'checkout_client'
    WHEN coalesce(l.http_path, '') <> '' THEN trim(both from l.http_path)
    ELSE coalesce(l.log_kind, '')
  END::varchar(500) AS scope,
  coalesce(
    nullif(trim(both from coalesce(l.stripe_event_type, '')), ''),
    nullif(trim(both from coalesce(l.summary, '')), ''),
    l.log_kind,
    'log'
  )::varchar(500) AS method,
  CASE
    WHEN l.http_path IS NOT NULL AND lower(l.http_path) LIKE '%webhook%' THEN
      'POST ' || coalesce(l.http_path, '/billing/webhook')
    WHEN coalesce(l.stripe_event_type, '') <> '' THEN
      'https://api.stripe.com/v1/events' ||
      CASE WHEN l.stripe_event_id IS NOT NULL AND l.stripe_event_id <> '' THEN '/' || l.stripe_event_id ELSE '' END
    ELSE
      'POST ' || coalesce(l.http_path, '/billing')
  END::text AS url,
  NULL::text AS headers,
  coalesce(l.request_body::text, '') AS request_data,
  coalesce(l.response_body::text, '') AS response_data,
  l.created_at AS date_added,
  l.created_at AS date_modified
FROM tenant_payment_activity_logs l
JOIN tenants t ON t.id = l.tenant_id
"""


def upgrade():
    op.execute(_VIEW_SQL)


def downgrade():
    op.execute("DROP VIEW IF EXISTS order_logs")
