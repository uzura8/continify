import os
os.environ.setdefault('PRJ_PREFIX', 'test')

import unittest
from unittest.mock import MagicMock, patch
from app.media_image_maker import InvalidValueError as MakerError
from app.media_image_maker import MediaImageMaker
from app.media_image_modifier import InvalidValueError as ModifierError
from app.media_image_modifier import MediaImageModifier
from app.media_unused_files_cleaner import MediaUnusedFilesCleaner


def _new(cls):
    return cls.__new__(cls)


class TestSizeParsing(unittest.TestCase):
    def test_both_classes(self):
        for cls in (MediaImageMaker, MediaImageModifier):
            self.assertEqual(
                cls.conv_size_str_to_list('10x20'),
                (10, 20, 'relative'))
            self.assertEqual(
                cls.conv_size_str_to_list('10x20xc'),
                (10, 20, 'relative_crop'))
            self.assertEqual(
                cls.conv_size_str_to_list('10x20xs'),
                (10, 20, 'square_crop'))
            with self.assertRaises(UnboundLocalError):
                cls.conv_size_str_to_list('10x20xZ')


class TestObjectKey(unittest.TestCase):
    def test_props_and_key(self):
        for cls in (MediaImageMaker, MediaImageModifier):
            worker = _new(cls)
            worker.set_props_by_obj_key('/svc/images/abc/raw.jpg')
            self.assertEqual(worker.bucket_dir_path, 'svc/images/abc')
            self.assertEqual(worker.ext, 'jpg')
            self.assertEqual(worker.mimetype, 'image/jpeg')
            self.assertEqual(
                worker.get_obj_key_by_size('10x10'),
                'svc/images/abc/10x10.jpg')


class TestMakerAndModifierInit(unittest.TestCase):
    def _run(self, module, cls, error_cls):
        options = {
            'accept_mimetypes': ['image/jpeg'],
            'image_sizes': ['10x10'],
        }
        with patch(module + '.Service.check_exists', return_value=False):
            with self.assertRaises(error_cls):
                cls('svc', options)
        with patch(module + '.Service.check_exists', return_value=True):
            worker = cls('svc', options)
        self.assertIn('jpg', worker.accept_exts)
        self.assertIn('jpeg', worker.accept_exts)

    def test_maker(self):
        self._run('app.media_image_maker', MediaImageMaker, MakerError)

    def test_modifier(self):
        self._run('app.media_image_modifier', MediaImageModifier, ModifierError)


class TestThumbnails(unittest.TestCase):
    def _worker(self, cls):
        worker = _new(cls)
        worker.image_sizes = ['10x10', '20x20']
        worker.mimetype = 'image/jpeg'
        worker.ext = 'jpg'
        worker.bucket_dir_path = 'svc/images/abc'
        worker.s3handler = MagicMock()
        worker.image_raw = None
        return worker

    def test_skip_without_image_and_upload_with_image(self):
        for module, cls in (
            ('app.media_image_maker', MediaImageMaker),
            ('app.media_image_modifier', MediaImageModifier),
        ):
            worker = self._worker(cls)
            worker.make_thumbnail('10x10')
            worker.s3handler.upload.assert_not_called()

            image = MagicMock()
            image.resize.return_value = b'out'
            worker.image_raw = image
            worker.make_thumbnail('10x10')
            worker.s3handler.upload.assert_called_with(
                b'out', 'svc/images/abc/10x10.jpg', 'image/jpeg')

            with patch(module + '.AwsS3Handler') as s3_cls, \
                    patch(module + '.Image') as image_cls, \
                    patch(module + '.Service.check_exists', return_value=True):
                s3 = s3_cls.return_value
                s3.get_data.return_value = b'raw'
                image_cls.return_value.resize.return_value = b'out'
                made = cls('svc', {
                    'accept_mimetypes': ['image/jpeg'],
                    'image_sizes': ['10x10', '20x20'],
                })
                made.main('bucket', 'svc/images/abc/raw.jpg')
            self.assertEqual(s3.upload.call_count, 2)


class TestUnusedFilesCleaner(unittest.TestCase):
    def test_init_limit_and_expiry_hours(self):
        with patch('app.media_unused_files_cleaner.AwsS3Handler'), \
                patch('app.media_unused_files_cleaner.get_calced_date_str') as calc:
            calc.return_value = '2020-01-01T00:00:00Z'
            cleaner = MediaUnusedFilesCleaner('bucket', 24)
            calc.assert_called_with(None, None, hours=-24)
            self.assertEqual(cleaner.limit, 100)
            limited = MediaUnusedFilesCleaner('bucket', 24, limit=5)
            self.assertEqual(limited.limit, 5)

    def test_delete_s3_by_type(self):
        cleaner = _new(MediaUnusedFilesCleaner)
        cleaner.s3handler = MagicMock()
        cleaner.delete_s3_objects_by_type({
            'serviceId': 'svc', 'fileId': 'fid', 'fileType': 'image',
        })
        cleaner.s3handler.delete_by_dir.assert_called_with('svc/images/fid')
        cleaner.delete_s3_objects_by_type({
            'serviceId': 'svc', 'fileId': 'fid', 'fileType': 'file',
            'mimeType': 'application/pdf',
        })
        cleaner.s3handler.delete.assert_called_with('svc/docs/fid.pdf')
        with self.assertRaises(Exception):
            cleaner.delete_s3_objects_by_type({
                'serviceId': 'svc', 'fileId': 'fid', 'fileType': 'video',
            })

    def test_query_and_delete_and_main(self):
        cleaner = _new(MediaUnusedFilesCleaner)
        cleaner.limit = 100
        cleaner.expired_at_for_reseved = '2020-01-01T00:00:00Z'
        cleaner.s3handler = MagicMock()
        with patch('app.media_unused_files_cleaner.File') as file_model:
            file_model.get_all_pager_by_status.return_value = {'Items': []}
            cleaner.get_target_files_by_status('removed')
            removed_params = file_model.get_all_pager_by_status.call_args[0][1]
            self.assertNotIn('untilTime', removed_params)
            cleaner.get_target_files_by_status('reserved')
            reserved_params = file_model.get_all_pager_by_status.call_args[0][1]
            self.assertEqual(
                reserved_params['untilTime'], cleaner.expired_at_for_reseved)

            cleaner.delete_files([])
            file_model.batch_delete.assert_called_with([])
            cleaner.delete_files([
                {'fileId': 'a', 'serviceId': 'svc', 'fileType': 'image'},
            ])
            file_model.batch_delete.assert_called_with([{'fileId': 'a'}])

        with patch.object(MediaUnusedFilesCleaner, 'delete_files_by_status') as delete:
            cleaner.main()
            self.assertEqual(
                [call.args[0] for call in delete.call_args_list],
                ['removed', 'reserved'])


if __name__ == '__main__':
    unittest.main()
