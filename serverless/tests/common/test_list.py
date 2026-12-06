import unittest
from app.common.list import filter_dicts, find_dicts, find_dicts_val


ITEMS = [{'id': 1, 'name': 'a'}, {'id': 2, 'name': 'b'}, {'id': 1, 'name': 'c'}]


class TestListHelpers(unittest.TestCase):
    def test_filter_dicts(self):
        self.assertEqual(filter_dicts(ITEMS, 'id', 9), [])
        self.assertEqual(len(filter_dicts(ITEMS, 'id', 1)), 2)

    def test_filter_missing_key(self):
        with self.assertRaises(KeyError):
            filter_dicts([{'id': 1}], 'name', 'a')

    def test_find_dicts(self):
        self.assertEqual(find_dicts(ITEMS, 'id', 1)['name'], 'a')
        self.assertIsNone(find_dicts(ITEMS, 'id', 9))

    def test_find_dicts_val(self):
        self.assertEqual(find_dicts_val(ITEMS, 'id', 2, 'name'), 'b')
        self.assertIsNone(find_dicts_val(ITEMS, 'id', 2, 'missing'))
        self.assertIsNone(find_dicts_val(ITEMS, 'id', 9, 'name'))
        self.assertEqual(find_dicts_val([{'id': 1, 'n': 0}], 'id', 1, 'n'), 0)
        self.assertEqual(find_dicts_val([{'id': 1, 'n': ''}], 'id', 1, 'n'), '')


if __name__ == '__main__':
    unittest.main()
