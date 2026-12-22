"""ward_mappings: một phường cũ có thể chuyển sang nhiều phường mới

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-20

31 phường cũ của TP.HCM bị tách cho nhiều phường mới, nên UNIQUE theo cặp thay cho theo phường cũ.
Sau khi nâng cấp phải chạy lại scripts/seed_address.py để nạp đủ 308 cặp.
"""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

OLD_KEY = "ward_mappings_old_ward_id_key"
PAIR_KEY = "ward_mappings_old_ward_id_new_ward_id_key"


def upgrade() -> None:
    op.drop_constraint(OLD_KEY, "ward_mappings", type_="unique")
    op.create_unique_constraint(PAIR_KEY, "ward_mappings", ["old_ward_id", "new_ward_id"])


def downgrade() -> None:
    """Bảng cũ chỉ chứa được một phường mới cho mỗi phường cũ: giữ cặp nạp sớm nhất."""
    op.execute("DELETE FROM ward_mappings m USING ward_mappings first "
               "WHERE first.old_ward_id = m.old_ward_id AND first.id < m.id")
    op.drop_constraint(PAIR_KEY, "ward_mappings", type_="unique")
    op.create_unique_constraint(OLD_KEY, "ward_mappings", ["old_ward_id"])
