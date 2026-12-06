import os
os.environ.setdefault('PRJ_PREFIX', 'test')
os.environ.setdefault('COGNITO_REGION', 'ap-northeast-1')

import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from flask import Flask
from app.admin import (
    admin_role_editor_required,
    check_acl_service_id,
    check_admin_role,
)
from app.admin.category import validation_schema_categories_post
from app.admin.comment import schema_post_comment_status
from app.admin.file import generate_s3_key, validation_schema_files
from app.admin.post import (
    update_post_tags,
    validation_schema_posts_post,
    validation_schema_posts_post_status,
)
from app.admin.post_group import (
    validation_schema_group_detail_post_ids,
    validation_schema_group_list_post,
)
from app.admin.service import schema_put_service_content, validation_schema_services
from app.admin.tag import validation_schema
from app.admin.user import (
    support_datetime_default,
    user_to_dict_for_response,
    validation_schema_users_post,
)
from app.common.error import InvalidUsage
from app.common.request import validate_params


def _ok(schema, params):
    return validate_params(schema, params)


def _ng(schema, params):
    try:
        validate_params(schema, params)
    except InvalidUsage:
        return
    raise AssertionError('expected InvalidUsage')


class TestAdminRole(unittest.TestCase):
    def test_check_admin_role(self):
        with patch('app.admin.current_cognito_jwt', {'custom:role': 'admin'}):
            self.assertEqual(check_admin_role('admin'), 'admin')
        with patch('app.admin.current_cognito_jwt', {'custom:role': 'viewer'}):
            with self.assertRaises(InvalidUsage) as ctx:
                check_admin_role('admin')
        self.assertEqual(ctx.exception.status_code, 403)

    def test_editor_required(self):
        app = Flask(__name__)

        @admin_role_editor_required
        def view():
            return 'ok'

        with app.test_request_context(method='GET'):
            with patch('app.admin.current_cognito_jwt', {'custom:role': 'viewer'}):
                self.assertEqual(view(), 'ok')
        for method in ('POST', 'PUT', 'DELETE'):
            with app.test_request_context(method=method):
                with patch('app.admin.current_cognito_jwt', {'custom:role': 'viewer'}):
                    with self.assertRaises(InvalidUsage) as ctx:
                        view()
            self.assertEqual(ctx.exception.status_code, 403)
        with app.test_request_context(method='POST'):
            with patch('app.admin.current_cognito_jwt', {'custom:role': 'editor'}):
                self.assertEqual(view(), 'ok')

    def test_acl_service(self):
        with patch('app.admin.current_cognito_jwt', {'cognito:username': 'user'}):
            with patch('app.admin.AdminUserConfig.get_val', return_value=['other']):
                with self.assertRaises(InvalidUsage) as ctx:
                    check_acl_service_id('svc')
            self.assertEqual(ctx.exception.status_code, 403)

            with patch('app.admin.AdminUserConfig.get_val', return_value=['svc']), \
                    patch('app.admin.Service.get_one_by_id', return_value=None):
                with self.assertRaises(InvalidUsage) as ctx:
                    check_acl_service_id('svc')
            self.assertEqual(ctx.exception.status_code, 404)

            with patch('app.admin.AdminUserConfig.get_val', return_value=['svc']), \
                    patch('app.admin.Service.get_one_by_id', return_value={'serviceId': 'svc'}):
                item = check_acl_service_id('svc')
            self.assertEqual(item['serviceId'], 'svc')

            with patch('app.admin.AdminUserConfig.get_val', return_value=['svc']), \
                    patch('app.admin.Service.get_one_by_id', return_value={'serviceId': 'svc'}), \
                    patch('app.admin.ServiceConfig.get_all_by_service', return_value={'theme': 'a'}):
                item = check_acl_service_id('svc', True)
            self.assertEqual(item['configs'], {'theme': 'a'})


class TestAdminHelpers(unittest.TestCase):
    def test_s3_key(self):
        self.assertEqual(
            generate_s3_key({
                'serviceId': 'svc', 'fileId': 'fid', 'fileType': 'image',
                'mimeType': 'image/jpeg',
            }, 'raw'),
            'svc/images/fid/raw.jpg')
        self.assertEqual(
            generate_s3_key({
                'serviceId': 'svc', 'fileId': 'fid', 'fileType': 'file',
                'mimeType': 'application/pdf',
            }),
            'svc/docs/fid.pdf')

    def test_user_dict(self):
        created = datetime(2020, 1, 1, tzinfo=timezone.utc)
        user = {
            'Username': 'ada',
            'Enabled': True,
            'UserStatus': 'CONFIRMED',
            'UserCreateDate': created,
            'Attributes': [{'Name': 'email', 'Value': 'a@b.co'}],
        }
        res = user_to_dict_for_response(user)
        self.assertEqual(res['email'], 'a@b.co')
        self.assertEqual(res['role'], 'normal')
        self.assertNotIn('acceptServiceIds', res)
        user['UserAttributes'] = user.pop('Attributes')
        user['UserAttributes'].append({'Name': 'custom:role', 'Value': 'editor'})
        res = user_to_dict_for_response(user, [])
        self.assertEqual(res['role'], 'editor')
        self.assertEqual(res['acceptServiceIds'], [])
        self.assertTrue(support_datetime_default(created).startswith('2020-01-01'))
        with self.assertRaises(TypeError):
            support_datetime_default(1)


class TestUpdatePostTags(unittest.TestCase):
    def _post(self):
        return {
            'serviceId': 'svc',
            'postId': 'p1',
            'statusPublishAt': 'publish#t',
            'publishAt': 't',
        }

    def test_same_ids_skip_writes(self):
        with patch('app.admin.post.PostTag') as post_tag, \
                patch('app.admin.post.Tag') as tag:
            post_tag.get_all_by_pkey.return_value = [{'tagId': 'a'}]
            result = update_post_tags(self._post(), [{'tagId': 'a'}])
            self.assertEqual(result['current_ids'], ['a'])
            post_tag.batch_delete.assert_not_called()
            post_tag.batch_save.assert_not_called()
            tag.create.assert_not_called()

    def test_existing_label_and_new_label(self):
        with patch('app.admin.post.PostTag') as post_tag, \
                patch('app.admin.post.Tag') as tag:
            tag.get_all_by_service_id.return_value = [{'label': 'News', 'tagId': 't1'}]
            post_tag.get_all_by_pkey.return_value = []
            update_post_tags(self._post(), [{'label': 'News'}])
            tag.create.assert_not_called()
            saved = post_tag.batch_save.call_args[0][0]
            self.assertEqual(saved[0]['tagId'], 't1')

            tag.get_all_by_service_id.return_value = []
            tag.create.return_value = {'tagId': 'new'}
            update_post_tags(self._post(), [{'label': 'Fresh'}])
            tag.create.assert_called()
            saved = post_tag.batch_save.call_args[0][0]
            self.assertEqual(saved[0]['tagId'], 'new')

    def test_removed_tag_and_status_update(self):
        with patch('app.admin.post.PostTag') as post_tag:
            post_tag.get_all_by_pkey.return_value = [{'tagId': 'a'}, {'tagId': 'b'}]
            update_post_tags(self._post(), [{'tagId': 'a'}])
            deleted = post_tag.batch_delete.call_args[0][0]
            self.assertEqual(deleted, [{'tagId': 'b', 'postId': 'p1'}])

            post_tag.get_all_by_pkey.return_value = [{'tagId': 'a'}]
            update_post_tags(self._post(), [{'tagId': 'a'}], True)
            args = post_tag.batch_save.call_args[0]
            self.assertEqual(args[0][0]['tagId'], 'a')
            self.assertEqual(args[1], ['postId', 'tagId'])


class TestAdminSchemas(unittest.TestCase):
    def test_schemas(self):
        _ok(validation_schema_posts_post(), {
            'slug': 'hello', 'title': 'Title', 'bodyFormat': 'html',
        })
        _ng(validation_schema_posts_post(), {
            'slug': 'hello', 'title': 'Title', 'bodyFormat': 'nope',
        })

        _ok(validation_schema_posts_post_status(), {'status': 'publish'})
        _ng(validation_schema_posts_post_status(), {'status': 'nope'})

        _ok(validation_schema_categories_post(), {
            'slug': 'news', 'label': 'News', 'parentCategorySlug': 'root',
        })
        _ng(validation_schema_categories_post(), {
            'slug': 'news', 'label': '', 'parentCategorySlug': 'root',
        })

        _ok(validation_schema(), {'label': 'tag'})
        _ng(validation_schema(), {'label': ''})

        _ok(validation_schema_files(), {
            'fileType': 'image', 'fileStatus': 'reserved',
            'mimeType': 'image/png', 'name': 'a.png',
        })
        _ng(validation_schema_files(), {
            'fileType': 'video', 'fileStatus': 'reserved',
            'mimeType': 'image/png', 'name': 'a.png',
        })

        _ok(validation_schema_users_post(), {'username': 'admin'})
        _ng(validation_schema_users_post(), {'username': 'bad name'})

        _ok(validation_schema_group_list_post(), {
            'slug': 'group-a', 'label': 'Group',
        })
        _ng(validation_schema_group_list_post(), {'slug': 'slug', 'label': 'Group'})

        _ok(validation_schema_group_detail_post_ids(), {
            'postId': 'p1', 'isRegister': 'true',
        })
        _ng(validation_schema_group_detail_post_ids(), {
            'postId': '', 'isRegister': 'true',
        })

        _ok(schema_post_comment_status(), {'publishStatus': 'publish'})
        _ng(schema_post_comment_status(), {'publishStatus': 'hidden'})

        _ok(validation_schema_services(), {'serviceId': 'demo', 'label': 'Demo'})
        _ng(validation_schema_services(), {'serviceId': 'demo', 'label': ''})

        _ok(schema_put_service_content(), {'commentDefaultPublishStatus': 'publish'})
        _ng(schema_put_service_content(), {'commentDefaultPublishStatus': 'hidden'})


if __name__ == '__main__':
    unittest.main()
