import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from src.pipeline.listing_cleaner import ListingCleaner


def raw_listing(**overrides):
    raw = {
        'transaction_type': 'Bán', 'province_old': 'Hồ Chí Minh', 'district_old': 'Tân Bình',
        'old_ward': 'Phường 15', 'new_ward': 'Phường Tân Sơn', 'new_city': 'Hồ Chí Minh',
        'old_address': '34A , Đường Tống Văn Hên, Phường 15, Quận Tân Bình, Hồ Chí Minh',
        'old_address_detail': '34A, Đường Tống Văn Hên, Phường 15',
        'new_address': 'Phường Tân Sơn, Hồ Chí Minh mới',
        'latitude': '10.8213708107892', 'longitude': '106.631550023485',
        'property_type': 'Nhà mặt phố', 'area': 150.5, 'frontage': 5.77, 'bedrooms': 14, 'bathrooms': 14,
        'road_width': 8, 'legal': 'Sổ hồng riêng', 'interior': 'Đầy đủ tiện nghi.', 'floors': 6,
        'price': 24900, 'price_per_m2': 165.45, 'posting_date': '27/08/2026',
        'expiration_date': '11/09/2026', 'listing_id': '46168511',
        'listing_url': 'https://batdongsan.com.vn/x-pr46168511', 'title': 'Bán nhà', 'description': 'Mô tả',
    }
    raw.update(overrides)
    return raw


def clean_one(**overrides):
    """Làm sạch một tin; trả về (dict tin sạch hoặc None, lý do loại hoặc None)."""
    clean, rejected = ListingCleaner().clean([raw_listing(**overrides)])
    if len(rejected):
        return None, rejected.loc[0, 'reason']
    return clean.iloc[0].to_dict(), None


class NormalizeTests(unittest.TestCase):
    def test_text_and_description(self):
        row, _ = clean_one(old_address='34A , Đường  A,\tPhường 1 ',
                           description='  a  b \n\n\n\n c ', interior='Đầy đủ.')
        self.assertEqual(row['old_address'], '34A, Đường A, Phường 1')
        self.assertEqual(row['description'], 'a b\n\nc')
        self.assertEqual(row['interior'], 'Đầy đủ')
        self.assertNotIn('raw_record', row)
        self.assertEqual(row['new_address'], 'Phường Tân Sơn, Hồ Chí Minh mới')

    def test_swapped_addresses_return_to_their_columns(self):
        row, _ = clean_one(
            old_ward='Phường Phú Nhuận', new_ward=None, new_city='Hồ Chí Minh cũ',
            old_address='Đường Trương Quốc Dung, Phường Phú Nhuận, Hồ Chí Minh',
            new_address='Quận Phú Nhuận, Hồ Chí Minh cũ')
        self.assertTrue(pd.isna(row['old_ward']))
        self.assertEqual(row['new_ward'], 'Phường Phú Nhuận')
        self.assertEqual(row['new_city'], 'Hồ Chí Minh')
        self.assertEqual(row['old_address'], 'Quận Phú Nhuận, Hồ Chí Minh cũ')
        self.assertEqual(row['new_address'],
                         'Đường Trương Quốc Dung, Phường Phú Nhuận, Hồ Chí Minh')

    def test_swapped_listing_takes_district_from_old_address(self):
        cases = {
            'Đường Trần Não, Quận 2, Hồ Chí Minh cũ': 'Quận 2',
            'Quận Tân Phú, Hồ Chí Minh cũ': 'Tân Phú',
            'Huyện Nhà Bè, Hồ Chí Minh cũ': 'Nhà Bè',
        }
        for old_line, district in cases.items():
            with self.subTest(old_line=old_line):
                row, _ = clean_one(district_old='An Khánh', new_address=old_line,
                                   old_address='Phường An Khánh, Hồ Chí Minh')
                self.assertEqual(row['district_old'], district)

    def test_swapped_listing_in_thu_duc_city_is_not_guessed(self):
        row, reason = clean_one(district_old='An Khánh', old_address='Phường An Khánh, Hồ Chí Minh',
                                new_address='Thành Phố Thủ Đức, Hồ Chí Minh cũ')
        self.assertIsNone(row)
        self.assertEqual(reason, 'district_outside_old_hcm')

    def test_legal_group(self):
        cases = {'Sổ đỏ/ Sổ hồng': 'so_do_so_hong', 'SHR': 'so_do_so_hong',
                 'Đang chờ sổ': 'dang_cho_so', 'HĐMB': 'hop_dong_mua_ban',
                 'Pháp lý rõ ràng': 'khac'}
        for legal, expected in cases.items():
            with self.subTest(legal):
                self.assertEqual(clean_one(legal=legal)[0]['legal_group'], expected)
        self.assertTrue(pd.isna(clean_one(legal=None)[0]['legal_group']))

    def test_dates(self):
        row, _ = clean_one(expiration_date='31/02/2026')
        self.assertEqual(row['posted_at'], '2026-08-27')
        self.assertTrue(pd.isna(row['expired_at']))
        self.assertIn('expired_at_invalid', row['quality_flags'])


class FlagTests(unittest.TestCase):
    def test_valid_listing_has_no_flag(self):
        row, reason = clean_one()
        self.assertIsNone(reason)
        self.assertEqual(row['quality_flags'], [])

    def test_out_of_range_values_become_missing(self):
        row, reason = clean_one(floors=3335, road_width=3000, frontage=435)
        self.assertIsNone(reason)
        for field in ('floors', 'road_width', 'frontage'):
            self.assertTrue(pd.isna(row[field]), field)
        self.assertEqual(set(row['quality_flags']), {
            'floors_out_of_range', 'road_width_out_of_range', 'frontage_out_of_range'})

    def test_area_thousands_separator(self):
        row, reason = clean_one(price=7500, area=1.437, price_per_m2=5.22)
        self.assertIsNone(reason)
        self.assertEqual(row['area'], 1437)
        self.assertIn('area_thousands_separator_fixed', row['quality_flags'])
        # Không khớp giá/m² của website thì không sửa, vẫn loại.
        self.assertEqual(clean_one(price=1980, area=8, price_per_m2=247.5)[1], 'area_too_small')


class RejectTests(unittest.TestCase):
    def test_coordinates_outside_hcm_are_rejected(self):
        # Website gán tọa độ Hà Nội cho tin không có vị trí: bị đặt None rồi loại.
        self.assertEqual(clean_one(latitude='21.0289486097874', longitude='105.852447225903')[1],
                         'missing_coordinates')
        self.assertEqual(clean_one(longitude=None)[1], 'missing_coordinates')

    def test_reject_reasons(self):
        cases = {
            'missing_price': {'price': None},
            'area_too_small': {'area': 1},
            'price_equals_price_per_m2': {'price': 66, 'price_per_m2': 66, 'area': 182},
            'price_per_m2_out_of_range': {'price': 13.9, 'price_per_m2': 115.83, 'area': 120},
            'district_outside_old_hcm': {'district_old': 'Dĩ An'},
            'missing_listing_id': {'listing_id': ''},
            'missing_coordinates': {'latitude': None},
        }
        for expected, overrides in cases.items():
            with self.subTest(expected):
                self.assertEqual(clean_one(**overrides)[1], expected)

    def test_expired_listing_is_kept(self):
        # Lọc tin hết hạn đang tắt: tin hết hạn từ 2020 vẫn được giữ.
        self.assertIsNone(clean_one(expiration_date='01/01/2020')[1])

    def test_deduplicate_keeps_latest(self):
        records = [raw_listing(posting_date='27/08/2026', title='mới'),
                   raw_listing(posting_date='01/08/2026', title='cũ')]
        clean, rejected = ListingCleaner().clean(records)
        self.assertEqual((len(clean), len(rejected)), (1, 0))
        self.assertEqual(clean.loc[0, 'title'], 'mới')


class RunTests(unittest.TestCase):
    def test_run_writes_clean_rejected_and_report(self):
        """Hai file đầu vào: tin trùng gộp, tin lỗi vào file loại kèm lý do, đủ ba file đầu ra."""
        files = [[raw_listing(), raw_listing(listing_id='2', price=None)],
                 [raw_listing(posting_date='01/09/2026', title='mới hơn'),
                  raw_listing(listing_id='3', area=1)]]
        with tempfile.TemporaryDirectory() as folder:
            paths = []
            for number, records in enumerate(files):
                paths.append(Path(folder, f'in{number}.json'))
                lines = [json.dumps(record) for record in records] + ['không phải json']
                paths[-1].write_text('\n'.join(lines) + '\n', encoding='utf-8')
            clean, rejected, report = ListingCleaner().run(paths, Path(folder, 'out'))

            self.assertEqual((len(clean), len(rejected)), (1, 2))
            self.assertEqual(clean.loc[0, 'title'], 'mới hơn')
            self.assertNotIn('raw_record', clean.columns)
            self.assertEqual(list(rejected.columns), ['reason', 'listing_id', 'listing_url', 'title'])
            self.assertEqual(report['input_lines'], 6)
            self.assertEqual(report['malformed_lines'], ['in0.json:3', 'in1.json:3'])
            self.assertEqual(report['duplicates_removed'], 1)
            self.assertEqual(report['reject_reasons'], {'missing_price': 1, 'area_too_small': 1})
            lines = Path(folder, 'out/listings_rejected.jsonl').read_text(encoding='utf-8').splitlines()
            self.assertEqual({json.loads(line)['reason'] for line in lines},
                             {'missing_price', 'area_too_small'})
            self.assertTrue(Path(folder, 'out/cleaning_report.json').exists())


if __name__ == '__main__':
    unittest.main()
