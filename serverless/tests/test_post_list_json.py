import os
os.environ.setdefault('PRJ_PREFIX', 'test')
os.environ.setdefault('CONTENT_DELIVERY_MODE', 'api')

import unittest
from contextlib import nullcontext
from unittest.mock import patch
from flask import Flask, jsonify
from app.content_delivery import (
    affected_list_keys,
    all_list_key,
    build_list_document,
    category_list_key,
    is_public_route_blocked,
    list_file_action,
    tag_list_key,
    to_list_item,
)
from app.post_list_json_generator import handler as list_handler


def _visible(**overrides):
    post = {
        'postId': 'p1',
        'serviceId': 'svc',
        'slug': 'hello',
        'title': 'Title',
        'postStatus': 'publish',
        'publishAt': '2020-01-02T00:00:00Z',
        'updatedAt': '2020-01-02T00:00:00Z',
        'statusPublishAt': 'publish#2020-01-02T00:00:00Z',
        'isHiddenInList': False,
        'categorySlug': 'news',
        'categoryPath': '0#1',
        'images': [],
    }
    post.update(overrides)
    return post


def _image(**values):
    image = {}
    for key, val in values.items():
        if isinstance(val, bool):
            image[key] = {'BOOL': val}
        elif val is None:
            image[key] = {'NULL': True}
        else:
            image[key] = {'S': val}
    return image


def _record(name, new_image=None, old_image=None):
    record = {'eventName': name, 'dynamodb': {}}
    if new_image is not None:
        record['dynamodb']['NewImage'] = new_image
    if old_image is not None:
        record['dynamodb']['OldImage'] = old_image
    return record


class TestAffectedLists(unittest.TestCase):
    def _keys(self, old, new, old_tags=('t1',), new_tags=('t1',),
              old_categories=('news',), new_categories=('news',)):
        return affected_list_keys(
            old, new, old_tags, new_tags, old_categories, new_categories)

    def test_body_only_is_empty(self):
        old = _visible(body='a', bodyFormat='html', bodyHtml='<p>a</p>',
                       bodyText='a', bodyJson=None)
        new = _visible(body='b', bodyFormat='markdown', bodyHtml='<p>b</p>',
                       bodyText='b', bodyJson={'a': 1})
        self.assertEqual(self._keys(old, new), set())

    def test_ignored_fields_are_empty(self):
        old = _visible(updatedBy='a', previewToken='t', files=['a'], links=['a'])
        new = _visible(updatedBy='b', previewToken='u', files=['b'], links=['b'])
        self.assertEqual(self._keys(old, new), set())

    def test_no_change_is_empty(self):
        post = _visible()
        self.assertEqual(self._keys(post, dict(post)), set())

    def test_title_or_images_use_current_membership(self):
        expected = {
            all_list_key('svc'),
            category_list_key('svc', 'news'),
            category_list_key('svc', 'world'),
            tag_list_key('svc', 't1'),
        }
        titled = self._keys(
            _visible(title='Old'), _visible(title='New'),
            old_categories=('news', 'world'), new_categories=('news', 'world'))
        imaged = self._keys(
            _visible(images=[]), _visible(images=[{'fileId': 'f1'}]),
            old_categories=('news', 'world'), new_categories=('news', 'world'))
        self.assertEqual(titled, expected)
        self.assertEqual(imaged, expected)

    def test_category_change_uses_both_chains(self):
        keys = self._keys(
            _visible(categorySlug='news', categoryPath='0#1'),
            _visible(categorySlug='sports', categoryPath='0#2'),
            old_categories=('news', 'world'),
            new_categories=('sports',),
        )
        self.assertEqual(keys, {
            all_list_key('svc'),
            category_list_key('svc', 'news'),
            category_list_key('svc', 'world'),
            category_list_key('svc', 'sports'),
            tag_list_key('svc', 't1'),
        })

    def test_tag_change_rewrites_old_and_new_tags(self):
        keys = self._keys(
            _visible(), _visible(),
            old_tags=('t1',), new_tags=('t2',),
            old_categories=('news',), new_categories=('news',),
        )
        self.assertEqual(keys, {
            all_list_key('svc'),
            category_list_key('svc', 'news'),
            tag_list_key('svc', 't1'),
            tag_list_key('svc', 't2'),
        })

    def test_status_publish_at_hidden_and_slug(self):
        old = _visible()
        expected = {
            all_list_key('svc'),
            category_list_key('svc', 'news'),
            tag_list_key('svc', 't1'),
        }
        hidden = _visible(
            isHiddenInList=True,
            statusPublishAt='hidden#2020-01-02T00:00:00Z',
        )
        unpublished = _visible(
            postStatus='unpublish',
            statusPublishAt='unpublish#2020-01-02T00:00:00Z',
        )
        self.assertEqual(self._keys(old, _visible(slug='renamed')), expected)
        self.assertEqual(
            self._keys(old, _visible(publishAt='2020-02-01T00:00:00Z',
                                     statusPublishAt='publish#2020-02-01T00:00:00Z')),
            expected,
        )
        self.assertEqual(self._keys(old, hidden), expected)
        self.assertEqual(self._keys(old, unpublished), expected)

    def test_invisible_posts_are_not_members(self):
        future = _visible(statusPublishAt='reserve#2099-01-01T00:00:00Z')
        hidden = _visible(
            isHiddenInList=True,
            statusPublishAt='hidden#2020-01-02T00:00:00Z',
        )
        unpublished = _visible(
            postStatus='unpublish',
            statusPublishAt='unpublish#2020-01-02T00:00:00Z',
        )
        self.assertEqual(self._keys(future, _visible_title(future)), set())
        self.assertEqual(self._keys(hidden, _visible_title(hidden)), set())
        self.assertEqual(self._keys(unpublished, _visible_title(unpublished)), set())

    def test_insert_and_delete(self):
        post = _visible()
        expected = {
            all_list_key('svc'),
            category_list_key('svc', 'news'),
            tag_list_key('svc', 't1'),
        }
        self.assertEqual(self._keys(None, post), expected)
        self.assertEqual(self._keys(post, None), expected)


def _visible_title(post):
    changed = dict(post)
    changed['title'] = post['title'] + ' edited'
    return changed


class TestListDocument(unittest.TestCase):
    def test_list_item_shape(self):
        item = to_list_item(_visible(
            body='body',
            bodyHtml='<p>body</p>',
            bodyText='body',
            bodyJson={'k': 1},
            bodyFormat='html',
            category={'slug': 'news', 'label': 'News', 'serviceId': 'svc'},
            tags=[{'tagId': 't1', 'label': 'Topic', 'serviceId': 'svc'}],
            images=[{'fileId': 'f1'}],
        ))
        self.assertEqual(item['postId'], 'p1')
        self.assertEqual(item['slug'], 'hello')
        self.assertEqual(item['title'], 'Title')
        self.assertEqual(item['publishAt'], '2020-01-02T00:00:00Z')
        self.assertEqual(item['updatedAt'], '2020-01-02T00:00:00Z')
        self.assertEqual(item['categorySlug'], 'news')
        self.assertEqual(item['category'], {'slug': 'news', 'label': 'News'})
        self.assertEqual(item['tags'], [{'tagId': 't1', 'label': 'Topic'}])
        self.assertEqual(item['images'], [{'fileId': 'f1'}])
        for key in ('body', 'bodyHtml', 'bodyText', 'bodyJson', 'bodyFormat'):
            self.assertNotIn(key, item)

    def test_sort_desc_by_publish_at(self):
        older = to_list_item(_visible(postId='old', publishAt='2020-01-01T00:00:00Z'))
        newer = to_list_item(_visible(postId='new', publishAt='2020-02-01T00:00:00Z'))
        document = build_list_document([older, newer])
        self.assertEqual([item['postId'] for item in document['items']], ['new', 'old'])

    def test_object_keys(self):
        self.assertEqual(all_list_key('svc'), 'posts/svc/lists/all.json')
        self.assertEqual(
            category_list_key('svc', 'news'),
            'posts/svc/lists/categories/news.json')
        self.assertEqual(
            tag_list_key('svc', 't1'),
            'posts/svc/lists/tags/t1.json')

    def test_empty_list_is_deleted(self):
        self.assertEqual(list_file_action([]), 'delete')
        self.assertEqual(list_file_action([to_list_item(_visible())]), 'upload')


class TestPublicRouteGate(unittest.TestCase):
    def test_json_blocks_public_paths(self):
        paths = [
            '/api/posts/svc',
            '/api/categories/svc',
            '/api/tags/svc',
            '/api/comments/svc',
            '/api/votes/svc',
            '/api/contacts/svc',
            '/api',
            '/api/',
        ]
        for path in paths:
            self.assertTrue(is_public_route_blocked(path, 'json', '/api'), path)

    def test_json_allows_admin(self):
        self.assertFalse(is_public_route_blocked('/api/admin/posts/svc', 'json', '/api'))
        self.assertFalse(is_public_route_blocked('/api/admin', 'json', '/api'))

    def test_api_mode_allows_public_paths(self):
        self.assertFalse(is_public_route_blocked('/api/posts/svc', 'api', '/api'))

    def test_flask_client(self):
        app = Flask(__name__)

        @app.before_request
        def gate():
            from flask import request
            if is_public_route_blocked(request.path, 'json', '/api'):
                return jsonify({'message': 'Not Found'}), 404

        @app.route('/api/posts/<service_id>')
        def posts(service_id):
            return 'posts'

        @app.route('/api/categories/<service_id>')
        def categories(service_id):
            return 'categories'

        @app.route('/api/tags/<service_id>')
        def tags(service_id):
            return 'tags'

        @app.route('/api/comments/<service_id>')
        def comments(service_id):
            return 'comments'

        @app.route('/api/votes/<service_id>')
        def votes(service_id):
            return 'votes'

        @app.route('/api/contacts/<service_id>')
        def contacts(service_id):
            return 'contacts'

        @app.route('/api/')
        def root():
            return 'root'

        @app.route('/api/admin/posts/<service_id>')
        def admin_posts(service_id):
            return 'admin'

        client = app.test_client()
        for path in (
            '/api/posts/svc',
            '/api/categories/svc',
            '/api/tags/svc',
            '/api/comments/svc',
            '/api/votes/svc',
            '/api/contacts/svc',
            '/api/',
        ):
            self.assertEqual(client.get(path).status_code, 404, path)
        self.assertEqual(client.get('/api/admin/posts/svc').status_code, 200)


class TestGeneratorHandler(unittest.TestCase):
    def _published_image(self, **overrides):
        values = {
            'postId': 'p1',
            'serviceId': 'svc',
            'slug': 'hello',
            'title': 'Title',
            'postStatus': 'publish',
            'publishAt': '2020-01-02T00:00:00Z',
            'statusPublishAt': 'publish#2020-01-02T00:00:00Z',
            'isHiddenInList': False,
            'categorySlug': 'news',
            'categoryPath': '0#1',
        }
        values.update(overrides)
        return _image(**values)

    def test_api_mode_does_not_upload(self):
        event = {'Records': [_record(
            'MODIFY',
            self._published_image(title='New'),
            self._published_image(title='Old'),
        )]}
        with patch.dict(os.environ, {'CONTENT_DELIVERY_MODE': 'api'}):
            with patch('app.post_list_json_generator.AwsS3Handler') as s3:
                result = list_handler(event, None)
        self.assertEqual(result, 'Skipped')
        s3.return_value.upload.assert_not_called()

    def test_unchanged_list_fields_do_not_upload(self):
        old = self._published_image()
        new = self._published_image()
        new['body'] = {'S': 'changed'}
        event = {'Records': [_record('MODIFY', new, old)]}
        with patch.dict(os.environ, {'CONTENT_DELIVERY_MODE': 'json'}):
            with patch('app.post_list_json_generator.AwsS3Handler') as s3:
                result = list_handler(event, None)
        self.assertEqual(result, 'Success')
        s3.return_value.upload.assert_not_called()

    def test_title_change_uploads_membership_keys(self):
        event = {'Records': [_record(
            'MODIFY',
            self._published_image(title='New'),
            self._published_image(title='Old'),
        )]}
        post = _visible(title='New', category={'slug': 'news', 'label': 'News'},
                        tags=[{'tagId': 't1', 'label': 'Topic'}])
        with patch.dict(os.environ, {'CONTENT_DELIVERY_MODE': 'json'}):
            with patch('app.post_list_json_generator.service_lock', return_value=nullcontext()), \
                    patch('app.post_list_json_generator.AwsS3Handler') as s3, \
                    patch('app.post_list_json_generator.PostListJsonGenerator.category_slugs', return_value=['news']), \
                    patch('app.post_list_json_generator.PostListJsonGenerator.tag_ids_for_post', return_value=['t1']), \
                    patch('app.post_list_json_generator.PostListJsonGenerator.load_list_posts', return_value=[post]), \
                    patch('app.post_list_json_generator.PostListJsonGenerator.enrich_post', side_effect=lambda item: item):
                result = list_handler(event, None)
        self.assertEqual(result, 'Success')
        uploaded = {call.args[1] for call in s3.return_value.upload.call_args_list}
        self.assertEqual(uploaded, {
            all_list_key('svc'),
            category_list_key('svc', 'news'),
            tag_list_key('svc', 't1'),
        })
