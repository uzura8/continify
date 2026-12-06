import json
import logging
import os
import unittest
from decimal import Decimal
from flask import Flask
from boto3.dynamodb.types import Binary
from app.common.custom_json_provider import CustomJsonProvider
from app.common.decimal_encoder import DecimalEncoder, decimal_default
from app.common.error import InvalidUsage
from app.common.log import get_log_level_by_env
from app.common.request import validate_params
from app.common.util import float_to_decimal, remove_bytes_value


class TestUtil(unittest.TestCase):
    def test_float_to_decimal(self):
        data = {'n': 0.1, 'items': [1, 'a', Decimal('2')]}
        converted = float_to_decimal(data)
        self.assertEqual(converted['n'], Decimal('0.1'))
        self.assertEqual(converted['items'][0], 1)
        self.assertEqual(converted['items'][1], 'a')
        self.assertEqual(converted['items'][2], Decimal('2'))

    def test_remove_bytes_value(self):
        self.assertEqual(remove_bytes_value({'a': b'x', 'b': 1}), {'b': 1})
        nested = {'a': {'b': b'x'}}
        self.assertEqual(remove_bytes_value(nested), nested)
        self.assertIsNone(remove_bytes_value(b'x'))
        with self.assertRaises(AttributeError):
            remove_bytes_value([b'x'])


class TestDecimal(unittest.TestCase):
    def test_encoder_uses_float(self):
        encoded = json.dumps({'n': Decimal('2')}, cls=DecimalEncoder)
        self.assertEqual(encoded, '{"n": 2.0}')

    def test_decimal_default(self):
        self.assertEqual(decimal_default(Decimal('1')), 1)
        self.assertEqual(decimal_default(Decimal('1.0')), 1)
        self.assertEqual(decimal_default(Decimal('1.5')), 1.5)
        with self.assertRaises(TypeError):
            decimal_default('x')


class TestInvalidUsage(unittest.TestCase):
    def test_to_dict_and_status(self):
        err = InvalidUsage('m')
        self.assertEqual(err.status_code, 400)
        self.assertEqual(err.to_dict(), {'message': 'm'})
        custom = InvalidUsage('m', 404, {'a': 1, 'message': 'old'})
        self.assertEqual(custom.status_code, 404)
        self.assertEqual(custom.to_dict(), {'a': 1, 'message': 'm'})


class TestLogLevel(unittest.TestCase):
    def setUp(self):
        self._saved = {
            key: os.environ.get(key) for key in ('LOG_LEVEL', 'FLASK_ENV')
        }
        os.environ.pop('LOG_LEVEL', None)
        os.environ.pop('FLASK_ENV', None)

    def tearDown(self):
        for key, val in self._saved.items():
            if val is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = val

    def test_levels(self):
        self.assertEqual(get_log_level_by_env(), logging.INFO)
        os.environ['FLASK_ENV'] = 'production'
        self.assertEqual(get_log_level_by_env(), logging.INFO)
        os.environ['FLASK_ENV'] = 'development'
        self.assertEqual(get_log_level_by_env(), logging.DEBUG)
        os.environ['LOG_LEVEL'] = 'warning'
        self.assertEqual(get_log_level_by_env(), logging.WARNING)
        os.environ['LOG_LEVEL'] = 'nope'
        self.assertEqual(get_log_level_by_env(), logging.INFO)
        self.assertEqual(get_log_level_by_env(True), 'NOPE')


class TestValidateParams(unittest.TestCase):
    def test_success_default_and_override(self):
        schema = {
            'name': {'type': 'string', 'required': True, 'empty': False},
            'count': {
                'type': 'integer', 'coerce': int, 'required': False,
                'default': 10, 'min': 1,
            },
        }
        self.assertEqual(
            validate_params(schema, {'name': 'a'}),
            {'name': 'a', 'count': 10})
        self.assertEqual(
            validate_params(schema, {'name': 'a', 'count': '3'}, {'count': 4}),
            {'name': 'a', 'count': 4})

    def test_unaccepted_key(self):
        from app.common.request import validate_req_params
        schema = {'name': {'type': 'string', 'required': True}}
        with self.assertRaises(InvalidUsage) as ctx:
            validate_req_params(schema, {'name': 'a', 'extra': 1}, ['name'])
        self.assertEqual(ctx.exception.status_code, 400)

    def test_unknown_key_is_dropped(self):
        schema = {'name': {'type': 'string', 'required': True}}
        self.assertEqual(
            validate_params(schema, {'name': 'a', 'zzz': 1}),
            {'name': 'a'})

    def test_validation_errors(self):
        schema = {'name': {'type': 'string', 'required': True, 'empty': False}}
        with self.assertRaises(InvalidUsage) as ctx:
            validate_params(schema, {'name': ''})
        self.assertEqual(ctx.exception.status_code, 400)
        errors = ctx.exception.to_dict()['errors']
        self.assertTrue(errors)
        self.assertIn('field', errors[0])
        self.assertIn('message', errors[0])

    def test_none_params_still_apply_defaults(self):
        schema = {
            'count': {
                'type': 'integer', 'coerce': int, 'required': False, 'default': 10,
            },
        }
        self.assertEqual(validate_params(schema, None), {'count': 10})


class TestCustomJsonProvider(unittest.TestCase):
    def setUp(self):
        self.provider = CustomJsonProvider(Flask(__name__))

    def test_default(self):
        self.assertEqual(self.provider.default(Decimal('2')), 2)
        self.assertEqual(self.provider.default(Decimal('2.5')), 2.5)
        self.assertEqual(self.provider.default(b'ab'), 'ab')
        self.assertEqual(self.provider.default(Binary(b'ab')), b'ab')
        self.assertEqual(sorted(self.provider.default({1, 2})), [1, 2])
        with self.assertRaises(TypeError):
            self.provider.default(object())


if __name__ == '__main__':
    unittest.main()
