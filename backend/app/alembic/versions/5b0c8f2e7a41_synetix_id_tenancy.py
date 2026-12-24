"""Sign in with Synetix ID, and give each row an organization

Revision ID: 5b0c8f2e7a41
Revises: fe56fa70289e
Create Date: 2026-12-24 14:30:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '5b0c8f2e7a41'
down_revision = 'fe56fa70289e'
branch_labels = None
depends_on = None


def upgrade():
    # Password users have no Synetix ID subject and no organization, so this
    # migration cannot convert them. It must not delete them either.
    if op.get_bind().execute(sa.text('SELECT 1 FROM "user" LIMIT 1')).first():
        raise RuntimeError(
            'The "user" table has password users. Export the data that you need, '
            'delete these users, and run the migration again.'
        )

    op.create_table(
        'organization',
        sa.Column('id', sa.Uuid(), primary_key=True),
        sa.Column('external_id', sa.String(255), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index('ix_organization_external_id', 'organization', ['external_id'], unique=True)

    op.drop_index('ix_user_email', table_name='user')
    op.drop_column('user', 'hashed_password')
    op.drop_column('user', 'is_active')
    op.drop_column('user', 'is_superuser')
    op.add_column('user', sa.Column('sub', sa.String(255), nullable=False))
    op.add_column('user', sa.Column('role', sa.String(50), nullable=False))
    op.add_column('user', sa.Column('organization_id', sa.Uuid(), nullable=False))
    op.alter_column('user', 'created_at', nullable=False, server_default=sa.func.now())
    op.create_index('ix_user_sub', 'user', ['sub'], unique=True)
    op.create_index('ix_user_organization_id', 'user', ['organization_id'])
    op.create_foreign_key('user_organization_id_fkey', 'user', 'organization', ['organization_id'], ['id'], ondelete='CASCADE')

    op.add_column('item', sa.Column('organization_id', sa.Uuid(), nullable=False))
    op.create_index('ix_item_organization_id', 'item', ['organization_id'])
    op.create_foreign_key('item_organization_id_fkey', 'item', 'organization', ['organization_id'], ['id'], ondelete='CASCADE')

    op.create_table(
        'auth_session',
        sa.Column('id', sa.String(64), primary_key=True),
        sa.Column('user_id', sa.Uuid(), sa.ForeignKey('user.id', ondelete='CASCADE'), nullable=False),
        sa.Column('refresh_token', sa.String(), nullable=True),
        sa.Column('refresh_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_auth_session_user_id', 'auth_session', ['user_id'])


def downgrade():
    raise NotImplementedError('Synetix ID users have no password to go back to.')
