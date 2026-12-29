"""create users and refresh sessions"""

from alembic import op
import sqlalchemy as sa


revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('users',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('email', sa.String(length=254), nullable=False),
    sa.Column('age', sa.Integer(), nullable=True),
    sa.Column('role', sa.String(length=20), server_default='passenger', nullable=False),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('hashed_password', sa.String(length=255), nullable=False),
    sa.Column('attempt_try', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('locked_until', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("role IN ('passenger', 'operator', 'admin')", name='Check_role_constraint'),
    sa.CheckConstraint('age >= 0 AND age < 150', name='Check_age_constraint'),
    sa.CheckConstraint('char_length(name) > 0', name='Check_name_constraint'),
    sa.PrimaryKeyConstraint('id'),
    schema='auth_service'
    )
    op.create_index(op.f('ix_auth_service_users_email'), 'users', ['email'], unique=True, schema='auth_service')
    op.create_table('refresh_sessions',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['auth_service.users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    schema='auth_service'
    )
    op.create_index(op.f('ix_auth_service_refresh_sessions_user_id'), 'refresh_sessions', ['user_id'], unique=False, schema='auth_service')


def downgrade() -> None:
    op.drop_index(op.f('ix_auth_service_refresh_sessions_user_id'), table_name='refresh_sessions', schema='auth_service')
    op.drop_table('refresh_sessions', schema='auth_service')
    op.drop_index(op.f('ix_auth_service_users_email'), table_name='users', schema='auth_service')
    op.drop_table('users', schema='auth_service')
