import os
os.environ.setdefault('PRJ_PREFIX', 'test')

import unittest
from app.models.dynamodb.base import Base, ModelInvalidParamsException
from app.models.dynamodb.category import Category
from app.models.dynamodb.post import Post


class Sample(Base):
    table_name = 'sample'
    public_attrs = ['id', {'key': 'name', 'label': 'title'}]
    private_attrs = ['secret']
    all_attrs = ['id', {'key': 'name', 'label': 'title'}, 'secret']
    response_attrs = public_attrs
    reserved_values = {'status': ['removed']}


class TestBase(unittest.TestCase):
    def test_table_name_and_projection(self):
        self.assertEqual(
            Sample.get_table_name(),
            f'{Sample.PRJ_PREFIX}-sample')
        self.assertEqual(Sample.prj_exps_str(True), 'id, name')
        self.assertEqual(Sample.prj_exps_str(False), 'id, name, secret')

    def test_to_response_drops_falsy_and_renames(self):
        self.assertEqual(
            Sample.to_response({'id': '1', 'name': 'n', 'secret': 'x', 'empty': ''}),
            {'id': '1', 'title': 'n'})
        self.assertEqual(Sample.to_response({'id': '', 'name': 0}), {})

    def test_reserved_values(self):
        self.assertEqual(Sample.get_reserved_values('missing'), [])
        self.assertEqual(Sample.get_reserved_values('status'), ['removed'])
        bare = Base
        self.assertEqual(bare.get_reserved_values('status'), [])
        with self.assertRaises(ModelInvalidParamsException):
            Sample.check_set_reserved_value({'status': 'removed'})
        self.assertTrue(
            Sample.check_set_reserved_value({'status': 'removed'}, False))
        self.assertFalse(Sample.check_set_reserved_value({'status': 'ok'}))
        self.assertEqual(str(ModelInvalidParamsException('bad')), 'bad')

    def test_adjust_count_and_pager_key(self):
        self.assertEqual(Base.get_adjust_count(9, False), 20)
        self.assertEqual(Base.get_adjust_count(10, False), 50)
        self.assertEqual(Base.get_adjust_count(50, False), 100)
        self.assertEqual(Base.get_adjust_count(9, True), 50)
        self.assertEqual(Base.get_adjust_count(10, True), 100)
        self.assertEqual(Base.get_adjust_count(50, True), 300)
        items = [{'pk': 1, 'ipk': 'a', 'isk': 'b'}, {'pk': 2, 'ipk': 'c', 'isk': 'd'}]
        self.assertEqual(
            Base.get_pager_key_from_list(items, 'pk', 'ipk', 'isk'),
            {'pk': 2, 'ipk': 'c', 'isk': 'd'})

    def test_count_up_options(self):
        add_only = Base.get_count_up_and_update_options({'id': '1'}, {'count': 1})
        self.assertEqual(add_only['UpdateExpression'], 'ADD count :count')
        self.assertEqual(add_only['ExpressionAttributeValues'], {':count': 1})
        both = Base.get_count_up_and_update_options(
            {'id': '1'}, {'count': 1}, {'name': 'a'})
        self.assertIn('ADD count :count', both['UpdateExpression'])
        self.assertIn('SET name = :name', both['UpdateExpression'])
        self.assertEqual(both['ExpressionAttributeValues'][':name'], 'a')


class TestPostHelpers(unittest.TestCase):
    def test_sort_key_items(self):
        now = '2020-01-02T00:00:00Z'
        self.assertEqual(
            Post.get_sort_key_items(False, False, '2020-01-03T00:00:00Z', now),
            ('unpublish', '2020-01-03T00:00:00Z'))
        self.assertEqual(
            Post.get_sort_key_items(True, False, '2020-01-03T00:00:00Z', now),
            ('reserve', '2020-01-03T00:00:00Z'))
        self.assertEqual(
            Post.get_sort_key_items(True, True, '2020-01-01T00:00:00Z', now),
            ('hidden', '2020-01-01T00:00:00Z'))
        self.assertEqual(
            Post.get_sort_key_items(True, False, '2020-01-01T00:00:00Z', now),
            ('publish', '2020-01-01T00:00:00Z'))
        self.assertEqual(
            Post.get_sort_key_items(True, False, None, now),
            ('publish', now))

    def test_body_formats(self):
        html, text, body_json = Post.conv_body_to_each_format(
            '# Hello\nhttps://example.com', 'markdown')
        self.assertIn('Hello', html)
        self.assertIn('example.com', html)
        self.assertIn('Hello', text)
        self.assertIsNone(body_json)

        html, text, body_json = Post.conv_body_to_each_format(
            'line\nhttps://example.com', 'text')
        self.assertIn('<br>', html)
        self.assertIn('example.com', html)
        self.assertEqual(text, 'line\nhttps://example.com')

        html, text, body_json = Post.conv_body_to_each_format('{"n": 0.1}', 'json')
        self.assertIn('language-json', html)
        self.assertEqual(text, '')
        self.assertEqual(body_json['n'], __import__('decimal').Decimal('0.1'))

        html, text, body_json = Post.conv_body_to_each_format('<b>x</b>', 'html')
        self.assertEqual(html, '<b>x</b>')
        self.assertEqual(text, 'x')

    def test_filter_expressions(self):
        names, vals, expr = Post.get_filter_exps_for_pager_admin({}, {}, {
            'filters': {'attribute': 'title', 'compare': 'contains', 'value': 'abc'},
        })
        self.assertEqual(expr, 'contains(#fattr, :fval)')
        self.assertEqual(names['#fattr'], 'title')
        self.assertEqual(vals[':fval'], 'abc')

        names, vals, expr = Post.get_filter_exps_for_pager_admin({}, {}, {
            'filters': {'attribute': 'slug', 'compare': 'eq', 'value': 'news'},
        })
        self.assertEqual(expr, '#fattr = :fval')

        names, vals, expr = Post.get_filter_exps_for_pager_admin({}, {}, {
            'filters': {'attribute': 'title', 'compare': 'contains', 'value': ''},
        })
        self.assertEqual(expr, '')

        names, vals, exprs = Post.get_filter_exps_for_categories({}, {}, [], ['a', 'b'])
        self.assertIn('OR', exprs[-1])
        self.assertEqual(vals[':cid0'], 'a')
        self.assertEqual(vals[':cid1'], 'b')
        names, vals, exprs = Post.get_filter_exps_for_categories({}, {}, [], [])
        self.assertEqual(exprs, [])


class TestCategoryNested(unittest.TestCase):
    def test_parent_and_child(self):
        categories = [
            {'id': 1, 'parentPath': '0', 'label': 'P', 'slug': 'p'},
            {'id': 2, 'parentPath': '1', 'label': 'C', 'slug': 'c'},
        ]
        nested = Category.convert_to_nested(categories)
        self.assertEqual(len(nested), 1)
        self.assertEqual(nested[0]['id'], 1)
        self.assertEqual(nested[0]['children'][0]['id'], 2)

    def test_flat_when_no_parent_node(self):
        categories = [{'id': 1, 'parentPath': '0', 'label': 'P', 'slug': 'p'}]
        nested = Category.convert_to_nested(categories)
        self.assertEqual(nested, categories)
        self.assertNotIn('children', nested[0])

    def test_for_response_keeps_child(self):
        categories = [
            {'id': 1, 'parentPath': '0', 'label': 'P', 'slug': 'p'},
            {'id': 2, 'parentPath': '1', 'label': 'C', 'slug': 'c'},
        ]
        nested = Category.convert_to_nested(categories, True)
        self.assertEqual(nested[0]['children'][0]['label'], 'C')


if __name__ == '__main__':
    unittest.main()
