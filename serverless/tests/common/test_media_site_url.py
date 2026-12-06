import unittest
from app.common.media import (
    get_ext_by_mimetype,
    get_ext_by_path,
    get_exts_by_mimetypes,
    get_mimetype_by_ext,
)
from app.common.site import (
    get_service_config_value,
    media_accept_mimetypes,
    media_bucket_file_dir,
    media_bucket_file_path,
)
from app.common.url import join_query


class TestMedia(unittest.TestCase):
    def test_mimetype_and_ext(self):
        self.assertEqual(get_ext_by_mimetype('image/jpeg'), 'jpg')
        self.assertEqual(get_mimetype_by_ext('jpg'), 'image/jpeg')
        self.assertEqual(get_mimetype_by_ext('jpeg'), 'image/jpeg')
        self.assertIsNone(get_ext_by_mimetype('image/unknown'))
        self.assertIsNone(get_mimetype_by_ext('JPG'))

    def test_exts_by_mimetypes(self):
        self.assertEqual(
            get_exts_by_mimetypes(['image/jpeg']),
            ['jpeg', 'jpg'])
        self.assertEqual(get_exts_by_mimetypes(['image/png']), ['png'])
        self.assertEqual(
            get_exts_by_mimetypes(['application/x-custom']),
            ['x-custom'])

    def test_ext_by_path(self):
        self.assertEqual(get_ext_by_path('dir/a.txt'), 'txt')
        self.assertEqual(get_ext_by_path('a.tar.gz'), 'tar.gz')
        with self.assertRaises(ValueError):
            get_ext_by_path('noext')


class TestSitePaths(unittest.TestCase):
    def test_bucket_paths(self):
        self.assertEqual(
            media_bucket_file_dir('svc', 'image', 'fid'),
            'svc/images/fid')
        self.assertEqual(
            media_bucket_file_dir('svc', 'file', 'fid'),
            'svc/docs')
        self.assertEqual(
            media_bucket_file_path('svc', 'image', 'fid', 'image/png', 'raw'),
            'svc/images/fid/raw.png')
        self.assertEqual(
            media_bucket_file_path('svc', 'file', 'fid', 'application/pdf'),
            'svc/docs/fid.pdf')
        with self.assertRaises(ValueError):
            media_bucket_file_path('svc', 'image', 'fid', 'image/png')
        self.assertEqual(
            media_bucket_file_path('svc', 'image', 'fid', 'image/nope', 'thumb'),
            'svc/images/fid/thumb.None')

    def test_accept_mimetypes_and_config_value(self):
        with self.assertRaises(ValueError):
            media_accept_mimetypes('video')
        configs = {'mediaUploadAcceptMimetypesImage': ['image/png']}
        self.assertEqual(
            media_accept_mimetypes('image', configs),
            ['image/png'])
        self.assertEqual(
            get_service_config_value('k', {'k': 'v'}),
            'v')
        self.assertIsNone(get_service_config_value('k', {'k': None}))
        self.assertIsNone(get_service_config_value('missing', {}))


class TestJoinQuery(unittest.TestCase):
    def test_join_query(self):
        self.assertEqual(
            join_query('https://ex.com/a?x=1', 'y=2'),
            'https://ex.com/a?x=1&y=2')
        self.assertEqual(
            join_query('https://ex.com/a?x=1#f', ''),
            'https://ex.com/a?x=1#f')
        self.assertEqual(
            join_query('https://ex.com/a', ''),
            'https://ex.com/a')


if __name__ == '__main__':
    unittest.main()
