"""single owner schema"""

from alembic import op
import sqlalchemy as sa


revision = '0001_initial'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('gyms',
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('timezone', sa.String(length=80), nullable=False),
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint('id = 1', name='ck_gym_singleton'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('rate_limits',
    sa.Column('key', sa.String(length=64), nullable=False),
    sa.Column('window', sa.Integer(), nullable=False),
    sa.Column('attempts', sa.Integer(), nullable=False),
    sa.PrimaryKeyConstraint('key', 'window')
    )
    op.create_table('automation_rules',
    sa.Column('label', sa.String(length=100), nullable=False),
    sa.Column('offset', sa.Integer(), nullable=False),
    sa.Column('event', sa.String(length=40), nullable=False),
    sa.Column('enabled', sa.Boolean(), nullable=False),
    sa.Column('gym_id', sa.Integer(), nullable=False),
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['gym_id'], ['gyms.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('gym_id', 'offset')
    )
    op.create_index(op.f('ix_automation_rules_gym_id'), 'automation_rules', ['gym_id'], unique=False)
    op.create_table('gym_settings',
    sa.Column('active', sa.Boolean(), nullable=False),
    sa.Column('channels', sa.JSON(), nullable=False),
    sa.Column('sms_fallback', sa.Boolean(), nullable=False),
    sa.Column('birthdays', sa.Boolean(), nullable=False),
    sa.Column('payment_messages', sa.Boolean(), nullable=False),
    sa.Column('welcome_messages', sa.Boolean(), nullable=False),
    sa.Column('renewal_messages', sa.Boolean(), nullable=False),
    sa.Column('retries', sa.Integer(), nullable=False),
    sa.Column('send_hour', sa.Integer(), nullable=False),
    sa.Column('send_minute', sa.Integer(), nullable=False),
    sa.Column('expiry_messages', sa.Boolean(), nullable=False),
    sa.Column('last_scan_date', sa.Date(), nullable=True),
    sa.Column('gym_id', sa.Integer(), nullable=False),
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['gym_id'], ['gyms.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('gym_id')
    )
    op.create_index(op.f('ix_gym_settings_gym_id'), 'gym_settings', ['gym_id'], unique=False)
    op.create_table('members',
    sa.Column('code', sa.String(length=32), nullable=False),
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('phone', sa.String(length=24), nullable=False),
    sa.Column('whatsapp', sa.String(length=24), nullable=True),
    sa.Column('email', sa.String(length=254), nullable=True),
    sa.Column('birth_date', sa.Date(), nullable=True),
    sa.Column('joined', sa.Date(), nullable=False),
    sa.Column('state', sa.String(length=16), nullable=False),
    sa.Column('consent', sa.JSON(), nullable=False),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('gym_id', sa.Integer(), nullable=False),
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['gym_id'], ['gyms.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('gym_id', 'code'),
    sa.UniqueConstraint('id', 'gym_id')
    )
    op.create_index(op.f('ix_members_gym_id'), 'members', ['gym_id'], unique=False)
    op.create_index(op.f('ix_members_name'), 'members', ['name'], unique=False)
    op.create_index(op.f('ix_members_phone'), 'members', ['phone'], unique=False)
    op.create_table('membership_plans',
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('days', sa.Integer(), nullable=False),
    sa.Column('price', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('active', sa.Boolean(), nullable=False),
    sa.Column('gym_id', sa.Integer(), nullable=False),
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['gym_id'], ['gyms.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('gym_id', 'name'),
    sa.UniqueConstraint('id', 'gym_id')
    )
    op.create_index(op.f('ix_membership_plans_gym_id'), 'membership_plans', ['gym_id'], unique=False)
    op.create_table('notification_templates',
    sa.Column('event', sa.String(length=40), nullable=False),
    sa.Column('channel', sa.String(length=16), nullable=False),
    sa.Column('body', sa.Text(), nullable=False),
    sa.Column('provider_template', sa.String(length=140), nullable=True),
    sa.Column('language', sa.String(length=12), nullable=False),
    sa.Column('variables', sa.JSON(), nullable=False),
    sa.Column('gym_id', sa.Integer(), nullable=False),
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['gym_id'], ['gyms.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('gym_id', 'event', 'channel')
    )
    op.create_index(op.f('ix_notification_templates_gym_id'), 'notification_templates', ['gym_id'], unique=False)
    op.create_table('owner',
    sa.Column('gym_id', sa.Integer(), nullable=False),
    sa.Column('email', sa.String(length=254), nullable=False),
    sa.Column('password', sa.String(length=250), nullable=False),
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('token_version', sa.Integer(), nullable=False),
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint('id = 1', name='ck_owner_singleton'),
    sa.ForeignKeyConstraint(['gym_id'], ['gyms.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('email')
    )
    op.create_table('attendance',
    sa.Column('member_id', sa.Integer(), nullable=False),
    sa.Column('entered_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('exited_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('method', sa.String(length=16), nullable=False),
    sa.Column('gym_id', sa.Integer(), nullable=False),
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['gym_id'], ['gyms.id'], ),
    sa.ForeignKeyConstraint(['member_id', 'gym_id'], ['members.id', 'members.gym_id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_attendance_entered_at'), 'attendance', ['entered_at'], unique=False)
    op.create_index(op.f('ix_attendance_gym_id'), 'attendance', ['gym_id'], unique=False)
    op.create_index('ix_attendance_open', 'attendance', ['gym_id', 'member_id'], unique=True, postgresql_where=sa.text('exited_at IS NULL'), sqlite_where=sa.text('exited_at IS NULL'))
    op.create_table('audit_logs',
    sa.Column('gym_id', sa.Integer(), nullable=True),
    sa.Column('user_id', sa.Integer(), nullable=True),
    sa.Column('action', sa.String(length=120), nullable=False),
    sa.Column('resource', sa.String(length=100), nullable=False),
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['gym_id'], ['gyms.id'], ),
    sa.ForeignKeyConstraint(['user_id'], ['owner.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_audit_logs_gym_id'), 'audit_logs', ['gym_id'], unique=False)
    op.create_table('memberships',
    sa.Column('member_id', sa.Integer(), nullable=False),
    sa.Column('plan_id', sa.Integer(), nullable=False),
    sa.Column('start', sa.Date(), nullable=False),
    sa.Column('expiry', sa.Date(), nullable=False),
    sa.Column('due_on', sa.Date(), nullable=False),
    sa.Column('fee', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('state', sa.String(length=16), nullable=False),
    sa.Column('frozen_on', sa.Date(), nullable=True),
    sa.Column('gym_id', sa.Integer(), nullable=False),
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['gym_id'], ['gyms.id'], ),
    sa.ForeignKeyConstraint(['member_id', 'gym_id'], ['members.id', 'members.gym_id'], ),
    sa.ForeignKeyConstraint(['plan_id', 'gym_id'], ['membership_plans.id', 'membership_plans.gym_id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('id', 'gym_id')
    )
    op.create_index('ix_membership_current', 'memberships', ['gym_id', 'member_id'], unique=True, postgresql_where=sa.text("state IN ('current', 'frozen')"), sqlite_where=sa.text("state IN ('current', 'frozen')"))
    op.create_index('ix_membership_expiry', 'memberships', ['gym_id', 'expiry'], unique=False)
    op.create_index(op.f('ix_memberships_gym_id'), 'memberships', ['gym_id'], unique=False)
    op.create_table('notifications',
    sa.Column('member_id', sa.Integer(), nullable=False),
    sa.Column('membership_id', sa.Integer(), nullable=True),
    sa.Column('event_key', sa.String(length=160), nullable=False),
    sa.Column('event', sa.String(length=40), nullable=False),
    sa.Column('channel', sa.String(length=16), nullable=False),
    sa.Column('body', sa.Text(), nullable=False),
    sa.Column('variables', sa.JSON(), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('attempts', sa.Integer(), nullable=False),
    sa.Column('next_attempt', sa.DateTime(timezone=True), nullable=False),
    sa.Column('provider_id', sa.String(length=200), nullable=True),
    sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('failure_reason', sa.String(length=500), nullable=True),
    sa.Column('manual', sa.Boolean(), nullable=False),
    sa.Column('gym_id', sa.Integer(), nullable=False),
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['gym_id'], ['gyms.id'], ),
    sa.ForeignKeyConstraint(['member_id', 'gym_id'], ['members.id', 'members.gym_id'], ),
    sa.ForeignKeyConstraint(['membership_id', 'gym_id'], ['memberships.id', 'memberships.gym_id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('gym_id', 'event_key', 'channel'),
    sa.UniqueConstraint('id', 'gym_id')
    )
    op.create_index('ix_notification_queue', 'notifications', ['status', 'next_attempt'], unique=False)
    op.create_index(op.f('ix_notifications_gym_id'), 'notifications', ['gym_id'], unique=False)
    op.create_index(op.f('ix_notifications_provider_id'), 'notifications', ['provider_id'], unique=False)
    op.create_table('payments',
    sa.Column('membership_id', sa.Integer(), nullable=False),
    sa.Column('amount', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('mode', sa.String(length=16), nullable=False),
    sa.Column('paid_on', sa.Date(), nullable=False),
    sa.Column('reference', sa.String(length=100), nullable=True),
    sa.Column('refund_of', sa.Integer(), nullable=True),
    sa.Column('gym_id', sa.Integer(), nullable=False),
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint('amount <> 0'),
    sa.ForeignKeyConstraint(['gym_id'], ['gyms.id'], ),
    sa.ForeignKeyConstraint(['membership_id', 'gym_id'], ['memberships.id', 'memberships.gym_id'], ),
    sa.ForeignKeyConstraint(['refund_of'], ['payments.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('gym_id', 'reference')
    )
    op.create_index(op.f('ix_payments_gym_id'), 'payments', ['gym_id'], unique=False)
    op.create_index(op.f('ix_payments_membership_id'), 'payments', ['membership_id'], unique=False)
    op.create_index(op.f('ix_payments_paid_on'), 'payments', ['paid_on'], unique=False)
    op.create_table('notification_logs',
    sa.Column('notification_id', sa.Integer(), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('detail', sa.String(length=500), nullable=True),
    sa.Column('gym_id', sa.Integer(), nullable=False),
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['gym_id'], ['gyms.id'], ),
    sa.ForeignKeyConstraint(['notification_id', 'gym_id'], ['notifications.id', 'notifications.gym_id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_notification_logs_gym_id'), 'notification_logs', ['gym_id'], unique=False)


def downgrade():
    op.drop_index(op.f('ix_notification_logs_gym_id'), table_name='notification_logs')
    op.drop_table('notification_logs')
    op.drop_index(op.f('ix_payments_paid_on'), table_name='payments')
    op.drop_index(op.f('ix_payments_membership_id'), table_name='payments')
    op.drop_index(op.f('ix_payments_gym_id'), table_name='payments')
    op.drop_table('payments')
    op.drop_index(op.f('ix_notifications_provider_id'), table_name='notifications')
    op.drop_index(op.f('ix_notifications_gym_id'), table_name='notifications')
    op.drop_index('ix_notification_queue', table_name='notifications')
    op.drop_table('notifications')
    op.drop_index(op.f('ix_memberships_gym_id'), table_name='memberships')
    op.drop_index('ix_membership_expiry', table_name='memberships')
    op.drop_index('ix_membership_current', table_name='memberships', postgresql_where=sa.text("state IN ('current', 'frozen')"), sqlite_where=sa.text("state IN ('current', 'frozen')"))
    op.drop_table('memberships')
    op.drop_index(op.f('ix_audit_logs_gym_id'), table_name='audit_logs')
    op.drop_table('audit_logs')
    op.drop_index('ix_attendance_open', table_name='attendance', postgresql_where=sa.text('exited_at IS NULL'), sqlite_where=sa.text('exited_at IS NULL'))
    op.drop_index(op.f('ix_attendance_gym_id'), table_name='attendance')
    op.drop_index(op.f('ix_attendance_entered_at'), table_name='attendance')
    op.drop_table('attendance')
    op.drop_table('owner')
    op.drop_index(op.f('ix_notification_templates_gym_id'), table_name='notification_templates')
    op.drop_table('notification_templates')
    op.drop_index(op.f('ix_membership_plans_gym_id'), table_name='membership_plans')
    op.drop_table('membership_plans')
    op.drop_index(op.f('ix_members_phone'), table_name='members')
    op.drop_index(op.f('ix_members_name'), table_name='members')
    op.drop_index(op.f('ix_members_gym_id'), table_name='members')
    op.drop_table('members')
    op.drop_index(op.f('ix_gym_settings_gym_id'), table_name='gym_settings')
    op.drop_table('gym_settings')
    op.drop_index(op.f('ix_automation_rules_gym_id'), table_name='automation_rules')
    op.drop_table('automation_rules')
    op.drop_table('rate_limits')
    op.drop_table('gyms')
