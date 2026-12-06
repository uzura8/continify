import unittest
from datetime import datetime, timedelta, timezone
from app.common.date import (
    date_to_zfill,
    get_calced_date_str,
    is_future,
    iso_offset2utc,
    local_dt2udate_iso,
    str2dt,
    utc_iso,
    utc_str2local_str,
    utime2udate_iso,
    validate_date_str,
)


class TestDate(unittest.TestCase):
    def test_utc_iso_fixed_and_millis_and_z(self):
        dt = datetime(2020, 1, 2, 3, 4, 5, 6000, tzinfo=timezone.utc)
        self.assertEqual(utc_iso(False, False, dt), '2020-01-02T03:04:05+00:00')
        self.assertTrue(utc_iso(True, False, dt).startswith('2020-01-02T03:04:05.006'))
        self.assertEqual(utc_iso(False, True, dt), '2020-01-02T03:04:05Z')

    def test_utc_iso_replaces_offset_without_converting(self):
        jst = timezone(timedelta(hours=9))
        dt = datetime(2020, 1, 1, 9, 0, tzinfo=jst)
        self.assertEqual(utc_iso(False, True, dt), '2020-01-01T09:00:00Z')

    def test_iso_offset2utc(self):
        self.assertEqual(
            iso_offset2utc('2020-01-01T09:00:00+09:00'),
            '2020-01-01T00:00:00+00:00')
        self.assertEqual(
            iso_offset2utc('2020-01-01T00:00:00-05:00', True),
            '2020-01-01T05:00:00Z')
        self.assertEqual(
            iso_offset2utc('2020-01-01T00:00:00Z'),
            '2020-01-01T00:00:00+00:00')
        with self.assertRaises(Exception):
            iso_offset2utc('2020-01-01T00:00:00.123+00:00')
        with self.assertRaises(Exception):
            iso_offset2utc('not-a-date')

    def test_utime2udate_iso(self):
        self.assertEqual(utime2udate_iso(0), '1970-01-01T00:00:00+00:00')
        self.assertEqual(utime2udate_iso(0, True), '1970-01-01T00:00:00Z')

    def test_local_dt2udate_iso(self):
        jst = timezone(timedelta(hours=9))
        local = datetime(2020, 1, 1, 9, 0, tzinfo=jst)
        self.assertEqual(local_dt2udate_iso(local, False, True), '2020-01-01T00:00:00Z')

    def test_str2dt(self):
        padded = str2dt('2020/1/2 03:04:05', ajust_to_zeropadding_fmt=True)
        self.assertEqual(padded, datetime(2020, 1, 2, 3, 4, 5))
        plain = str2dt('2020/01/02 03:04:05')
        self.assertEqual(plain, datetime(2020, 1, 2, 3, 4, 5))
        with self.assertRaises(ValueError):
            str2dt('not-a-date')

    def test_utc_str2local_str_crosses_date(self):
        self.assertEqual(
            utc_str2local_str('2020-01-01T00:00:00Z', 'Asia/Tokyo'),
            '2020/01/01 09:00:00')
        self.assertEqual(
            utc_str2local_str('2020-01-01T15:00:00Z', 'Asia/Tokyo'),
            '2020/01/02 00:00:00')

    def test_date_to_zfill(self):
        self.assertEqual(date_to_zfill('2020/1/2'), '2020/01/02')

    def test_is_future(self):
        fmt = '%Y-%m-%dT%H:%M:%S%z'
        base = '2020-01-02T00:00:00+0000'
        self.assertTrue(is_future('2020-01-03T00:00:00+0000', fmt, base))
        self.assertFalse(is_future(base, fmt, base))
        self.assertFalse(is_future('2020-01-01T00:00:00+0000', fmt, base))

    def test_get_calced_date_str(self):
        base = '2020-01-01T00:00:00+0000'
        fmt = '%Y-%m-%dT%H:%M:%S%z'
        self.assertEqual(
            get_calced_date_str(base, fmt, days=1),
            '2020-01-02T00:00:00Z')
        self.assertEqual(
            get_calced_date_str(base, fmt, days=-1),
            '2019-12-31T00:00:00Z')

    def test_validate_date_str(self):
        self.assertTrue(validate_date_str('2020-01-01T00:00:00+0000'))
        self.assertFalse(validate_date_str('not-a-date'))
        self.assertTrue(validate_date_str('20200101', '%Y%m%d'))
        self.assertFalse(validate_date_str(''))


if __name__ == '__main__':
    unittest.main()
