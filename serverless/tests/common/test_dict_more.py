import unittest
from app.common.dict import check_same_dicts, get_striped, keys_from_dicts


class TestGetStriped(unittest.TestCase):
    def test_blank_and_missing_use_default(self):
        self.assertEqual(get_striped({'a': '   '}, 'a', 'd'), 'd')
        self.assertEqual(get_striped({}, 'a', 'd'), 'd')

    def test_strips_padding(self):
        self.assertEqual(get_striped({'a': '  a  '}, 'a', 'd'), 'a')

    def test_non_string_raises(self):
        with self.assertRaises(AttributeError):
            get_striped({'a': 1}, 'a')


class TestKeysFromDicts(unittest.TestCase):
    def test_unique_and_order(self):
        dicts = [{'id': 'b'}, {'id': 'a'}, {'id': 'b'}]
        self.assertEqual(keys_from_dicts(dicts, 'id'), ['b', 'a'])

    def test_empty(self):
        self.assertEqual(keys_from_dicts([], 'id'), [])

    def test_missing_key(self):
        with self.assertRaises(KeyError):
            keys_from_dicts([{'id': 1}], 'nope')


class TestCheckSameDictsMore(unittest.TestCase):
    def test_nested_difference(self):
        self.assertFalse(check_same_dicts({'a': {'x': 1}}, {'a': {'x': 2}}))

    def test_key_only_on_one_side(self):
        self.assertFalse(check_same_dicts({'a': 1}, {'a': 1, 'b': 2}))

    def test_ignore_does_not_enter_nested_dicts(self):
        left = {'a': {'x': 1}}
        right = {'a': {'x': 2}}
        self.assertFalse(check_same_dicts(left, right, ['x']))

    def test_type_difference(self):
        self.assertFalse(check_same_dicts({'a': 1}, {'a': '1'}))


if __name__ == '__main__':
    unittest.main()
