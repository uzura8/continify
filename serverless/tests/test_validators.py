import os
os.environ.setdefault('PRJ_PREFIX', 'test')

import unittest
from app.common.error import InvalidUsage
from app.common.request import validate_params
from app.validators import NormalizerUtils, ValidatorExtended
from app.validators.schemas.common import (
    content_id_schema,
    get_pager_list_schemas,
    schema_with_detail,
    slug_schema,
    ulid_schema,
)


def _check(field_schema, value):
    validator = ValidatorExtended({
        'field': {'type': 'string', 'empty': True, **field_schema},
    })
    return validator.validate({'field': value})


class TestValidatorExtended(unittest.TestCase):
    def test_rules(self):
        self.assertTrue(_check({'valid_email': True}, 'a@b.co'))
        self.assertFalse(_check({'valid_email': True}, 'nope'))
        # False does not invert this rule; the check runs only when the constraint is truthy.
        self.assertTrue(_check({'valid_email': False}, 'a@b.co'))

        self.assertTrue(_check({'valid_tel': True}, '0312345678'))
        self.assertTrue(_check({'valid_tel': True}, '09012345678'))
        self.assertFalse(_check({'valid_tel': True}, '123'))
        self.assertTrue(_check({'valid_tel': False}, '123'))

        self.assertTrue(_check({'valid_url': True}, 'https://example.com'))
        self.assertFalse(_check({'valid_url': True}, 'example.com'))
        self.assertTrue(_check({'valid_url': False}, 'example.com'))

        ulid = '01arz3ndektsv4rrffq69g5fav'
        self.assertTrue(_check({'valid_ulid': True}, ulid))
        self.assertFalse(_check({'valid_ulid': True}, 'short'))
        self.assertTrue(_check({'valid_ulid': False}, 'short'))
        self.assertFalse(_check({'valid_ulid': False}, ulid))

        uuid_val = '0123456789abcdef0123456789abcdef0123'
        self.assertTrue(_check({'valid_uuid': True}, uuid_val))
        self.assertFalse(_check({'valid_uuid': True}, 'short'))
        self.assertFalse(_check({'valid_uuid': False}, uuid_val))

        self.assertTrue(_check({'valid_base64': True}, 'YQ=='))
        self.assertFalse(_check({'valid_base64': True}, 'YQ'))
        self.assertTrue(_check({'valid_base64': False}, 'YQ'))

        self.assertTrue(_check({'valid_date_str': True}, '20200101'))
        self.assertFalse(_check({'valid_date_str': True}, '2020-01-01'))
        self.assertTrue(_check({'valid_date_str': False}, '2020-01-01'))
        self.assertFalse(_check({'valid_date_str': False}, '20200101'))

    def test_empty_value_skips_rule(self):
        self.assertTrue(_check({'valid_email': True}, ''))


class TestNormalizerUtils(unittest.TestCase):
    def test_trim_and_bool_and_split_and_json(self):
        self.assertEqual(NormalizerUtils.trim(' a '), 'a')
        self.assertEqual(NormalizerUtils.trim(1), 1)
        self.assertEqual(NormalizerUtils.rtrim(' a '), ' a')
        self.assertTrue(NormalizerUtils.to_bool('true'))
        self.assertTrue(NormalizerUtils.to_bool('1'))
        self.assertFalse(NormalizerUtils.to_bool('yes'))
        self.assertEqual(NormalizerUtils.to_bool_int('true'), 1)
        self.assertEqual(NormalizerUtils.to_bool_int('no'), 0)
        self.assertEqual(NormalizerUtils.split(''), [])
        self.assertEqual(NormalizerUtils.split('a,b'), ['a', 'b'])
        self.assertEqual(NormalizerUtils.json2dict('{"a": 1}'), {'a': 1})
        self.assertIsNone(NormalizerUtils.json2dict(1))


class TestCommonSchemas(unittest.TestCase):
    def test_slug_ulid_and_content_id(self):
        self.assertEqual(validate_params({'slug': slug_schema}, {'slug': ' news '})['slug'], 'news')
        with self.assertRaises(InvalidUsage):
            validate_params({'slug': slug_schema}, {'slug': 'News'})
        with self.assertRaises(InvalidUsage):
            validate_params({'slug': slug_schema}, {'slug': 'a_b'})

        ulid = '01arz3ndektsv4rrffq69g5fav'
        self.assertEqual(validate_params({'id': ulid_schema}, {'id': ulid})['id'], ulid)
        with self.assertRaises(InvalidUsage):
            validate_params({'id': ulid_schema}, {'id': 'short'})

        self.assertEqual(
            validate_params({'contentId': content_id_schema}, {'contentId': 'post_1'})['contentId'],
            'post_1')
        with self.assertRaises(InvalidUsage):
            validate_params({'contentId': content_id_schema}, {'contentId': 'ab'})

    def test_pager_token_and_detail(self):
        self.assertEqual(validate_params(get_pager_list_schemas, {})['count'], 10)
        with self.assertRaises(InvalidUsage):
            validate_params(get_pager_list_schemas, {'count': 0})
        with self.assertRaises(InvalidUsage):
            validate_params(get_pager_list_schemas, {'count': 51})

        self.assertEqual(
            validate_params({'pageToken': get_pager_list_schemas['pageToken']}, {'pageToken': 'YQ=='})['pageToken'],
            'YQ==')
        with self.assertRaises(InvalidUsage):
            validate_params({'pageToken': get_pager_list_schemas['pageToken']}, {'pageToken': '!!!'})

        self.assertFalse(validate_params({'detail': schema_with_detail}, {})['detail'])
        self.assertTrue(validate_params({'detail': schema_with_detail}, {'detail': 'true'})['detail'])
        self.assertTrue(validate_params({'detail': schema_with_detail}, {'detail': '1'})['detail'])


if __name__ == '__main__':
    unittest.main()
