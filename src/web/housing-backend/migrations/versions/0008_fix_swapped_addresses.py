"""listings: trả hai dòng địa chỉ bị đảo về đúng cột

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-20

Tin đăng bằng địa chỉ mới hiện dòng "Quận ..., Hồ Chí Minh cũ" ở vị trí địa chỉ mới, nên crawler ghi
ngược cột. Cùng quy tắc với ListingCleaner (src/pipeline/listing_cleaner.py). Sau khi sửa,
old_address kết thúc bằng "cũ" chỉ còn ở các tin này: downgrade dựa vào đó.
"""

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

FIX_SWAPPED_SQL = """
UPDATE listings SET new_ward = old_ward, old_ward = NULL, new_city = 'Hồ Chí Minh',
       new_address = old_address, old_address = new_address
 WHERE right(new_address, 3) = ' cũ'
"""
RESTORE_SWAPPED_SQL = """
UPDATE listings SET old_ward = new_ward, new_ward = NULL, new_city = 'Hồ Chí Minh cũ',
       new_address = old_address, old_address = new_address
 WHERE right(old_address, 3) = ' cũ'
"""


def _run(sql: str) -> None:
    """Sửa cột chữ rồi nối lại khoá ngoài địa chỉ theo chữ mới."""
    op.execute(sql)
    op.execute("SELECT refresh_listing_address_ids()")


def upgrade() -> None:
    _run(FIX_SWAPPED_SQL)


def downgrade() -> None:
    _run(RESTORE_SWAPPED_SQL)
