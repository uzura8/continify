import os
os.environ.setdefault('PRJ_PREFIX', 'test')

import unittest
from unittest.mock import MagicMock, patch
from app.models.dynamodb.base import ModelInvalidParamsException
from app.post_detail_json_generator import (
    InvalidValueError,
    PostDetailJsonGenerator,
    get_event_item,
    get_val,
    handler as json_handler,
)
from app.post_status_updater import PostStatusUpdater, handler as status_handler


def _image(**values):
    return {key: {'S': val} for key, val in values.items()}


def _record(name, new_image=None, old_image=None):
    record = {'eventName': name, 'dynamodb': {}}
    if new_image is not None:
        record['dynamodb']['NewImage'] = new_image
    if old_image is not None:
        record['dynamodb']['OldImage'] = old_image
    return record


class TestPostDetailHelpers(unittest.TestCase):
    def test_get_val_and_event_item(self):
        image = _image(postId='p1')
        self.assertEqual(get_val(image, 'postId', 'S'), 'p1')
        self.assertIsNone(get_val(image, 'slug', 'S'))
        event = _record('INSERT', image, _image(slug='old'))
        self.assertEqual(get_event_item(event)['postId']['S'], 'p1')
        self.assertEqual(get_event_item(event, False)['slug']['S'], 'old')

    def test_generate_object_key(self):
        self.assertEqual(
            PostDetailJsonGenerator.generate_object_key('svc', 'hello'),
            'posts/svc/hello.json')


class TestPostDetailHandler(unittest.TestCase):
    def _run(self, event, is_future=False):
        with patch('app.post_detail_json_generator.AwsS3Handler'), \
                patch('app.post_detail_json_generator.is_future', return_value=is_future), \
                patch.object(PostDetailJsonGenerator, 'create_json') as create, \
                patch.object(PostDetailJsonGenerator, 'remove_json') as remove:
            result = json_handler(event, None)
        return result, create, remove

    def test_branches(self):
        published = _image(postId='p', postStatus='publish', publishAt='past', slug='new', serviceId='svc')
        old = _image(postId='p', postStatus='publish', publishAt='past', slug='old', serviceId='svc')

        result, create, remove = self._run(None)
        self.assertIsNone(result)
        create.assert_not_called()

        result, create, remove = self._run({'Records': [_record('OTHER', published)]})
        self.assertEqual(result, 'Success')
        create.assert_not_called()

        result, create, remove = self._run({
            'Records': [_record('INSERT', _image(postId='p', postStatus='unpublish', publishAt='past', slug='a'))],
        })
        create.assert_not_called()

        result, create, remove = self._run({
            'Records': [_record('INSERT', published)],
        }, is_future=True)
        create.assert_not_called()

        result, create, remove = self._run({
            'Records': [_record('INSERT', published)],
        })
        create.assert_called_once()

        unpublished = _image(postId='p', postStatus='unpublish', publishAt='past', slug='new')
        result, create, remove = self._run({
            'Records': [_record('MODIFY', unpublished, old)],
        })
        remove.assert_called_once()
        create.assert_not_called()

        future_new = _image(postId='p', postStatus='publish', publishAt='future', slug='old')
        past_old = _image(postId='p', postStatus='publish', publishAt='past', slug='old')
        result, create, remove = self._run({
            'Records': [_record('MODIFY', future_new, past_old)],
        }, is_future=True)
        remove.assert_called_once()
        create.assert_not_called()

        result, create, remove = self._run({
            'Records': [_record('MODIFY', published, old)],
        })
        remove.assert_called_once()
        create.assert_called_once()

        result, create, remove = self._run({
            'Records': [_record('REMOVE', None, old)],
        })
        remove.assert_called_once()

        with patch('app.post_detail_json_generator.AwsS3Handler'), \
                patch('app.post_detail_json_generator.is_future', return_value=False), \
                patch.object(PostDetailJsonGenerator, 'create_json', side_effect=RuntimeError('x')):
            result = json_handler({'Records': [_record('INSERT', published)]}, None)
        self.assertIn('Error', result)

    def test_create_json(self):
        event = _image(postId='p1')
        with patch('app.post_detail_json_generator.AwsS3Handler') as s3_cls, \
                patch('app.post_detail_json_generator.Post') as post, \
                patch('app.post_detail_json_generator.is_future', return_value=False):
            post.get_one_by_pkey_new.return_value = None
            generator = PostDetailJsonGenerator()
            with self.assertRaises(InvalidValueError):
                generator.create_json(event)

            post.get_one_by_pkey_new.return_value = {
                'postId': 'p1', 'postStatus': 'unpublish', 'publishAt': 't',
                'serviceId': 'svc', 'slug': 'hello',
            }
            with self.assertRaises(InvalidValueError):
                generator.create_json(event)

            post.get_one_by_pkey_new.return_value['postStatus'] = 'publish'
            with patch('app.post_detail_json_generator.is_future', return_value=True):
                with self.assertRaises(InvalidValueError):
                    generator.create_json(event)

            post.to_response.return_value = {'slug': 'hello'}
            s3 = s3_cls.return_value
            with patch('app.post_detail_json_generator.is_future', return_value=False):
                generator.create_json(event)
            s3.upload.assert_called()
            self.assertEqual(s3.upload.call_args[0][1], 'posts/svc/hello.json')


class TestPostStatusUpdater(unittest.TestCase):
    def test_update_post_status(self):
        updater = PostStatusUpdater()
        post = {
            'postId': 'p1',
            'postStatus': 'publish',
            'publishAt': '2020-01-01T00:00:00Z',
            'categoryPath': 'news',
        }
        with patch('app.post_status_updater.Post') as post_model:
            post_model.get_sort_key_items.return_value = ('reserve', 'later')
            self.assertIsNone(updater.update_post_status(post))
            post_model.update_new.assert_not_called()

            post_model.get_sort_key_items.return_value = ('publish', '2020-01-01T00:00:00Z')
            post_model.update_new.return_value = {'statusPublishAt': 'publish#2020-01-01T00:00:00Z'}
            updater.update_post_status(post)
            vals = post_model.update_new.call_args[0][1]
            self.assertEqual(vals['statusPublishAt'], 'publish#2020-01-01T00:00:00Z')
            self.assertEqual(
                vals['statusCategoryPathPublishAt'],
                'publish_news_2020-01-01T00:00:00Z')

            bare = dict(post)
            bare.pop('categoryPath')
            updater.update_post_status(bare)
            vals = post_model.update_new.call_args[0][1]
            self.assertEqual(
                vals['statusCategoryPathPublishAt'],
                'publish__2020-01-01T00:00:00Z')

            post_model.update_new.side_effect = ModelInvalidParamsException('bad')
            self.assertIsNone(updater.update_post_status(post))
            post_model.update_new.side_effect = RuntimeError('bad')
            self.assertIsNone(updater.update_post_status(post))

    def test_service_loop_and_handler(self):
        updater = PostStatusUpdater()
        with patch('app.post_status_updater.Post') as post_model, \
                patch('app.post_status_updater.PostTag') as post_tag, \
                patch.object(updater, 'update_post_status', return_value=None) as update_post, \
                patch.object(updater, 'update_post_tag_status') as update_tag:
            post_model.get_all_new.return_value = [{'postId': 'p1'}]
            updater.update_posts_status_by_service('svc')
            update_tag.assert_not_called()

            update_post.return_value = {'statusPublishAt': 'publish#t'}
            post_tag.get_all_new.return_value = []
            updater.update_posts_status_by_service('svc')
            update_tag.assert_not_called()

            post_tag.get_all_new.return_value = [{'tagId': 't1'}]
            updater.update_posts_status_by_service('svc')
            update_tag.assert_called_with('p1', 't1', 'publish#t')

        with patch.object(PostStatusUpdater, 'main', return_value=None):
            self.assertEqual(status_handler({}, None), 'Success')
        with patch.object(PostStatusUpdater, 'main', side_effect=RuntimeError('x')):
            self.assertIsNone(status_handler({}, None))


if __name__ == '__main__':
    unittest.main()
