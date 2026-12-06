import re
import unittest
from app.common.string import (
    new_uuid,
    nl2br,
    random_str,
    strip_html_tags,
    strip_html_tags_simple,
    to_camel_case,
    to_kebab_case,
    to_pascal_case,
    to_snake_case,
    url2link,
    validate_base64,
    validate_email,
    validate_json,
    validate_url,
    validate_uuid,
)


class TestStripHtmlTagsMore(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(strip_html_tags(''), '')

    def test_character_reference(self):
        self.assertEqual(strip_html_tags('a&amp;b'), 'a&b')

    def test_nested(self):
        self.assertEqual(strip_html_tags('<div><span>in</span></div>'), 'in')

    def test_unclosed(self):
        self.assertEqual(strip_html_tags('<p>open'), 'open')

    def test_comment_is_removed(self):
        self.assertEqual(strip_html_tags('a<!-- secret -->b'), 'ab')

    def test_simple_strips_and_keeps_plain(self):
        self.assertEqual(strip_html_tags_simple('<b>x</b>'), 'x')
        self.assertEqual(strip_html_tags_simple('plain'), 'plain')

    def test_simple_keeps_tag_that_contains_newline(self):
        self.assertEqual(strip_html_tags_simple('<p\n>x</p>'), '<p\n>x')


class TestCaseConverters(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(to_pascal_case(''), '')
        self.assertEqual(to_camel_case(''), '')
        self.assertEqual(to_snake_case(''), '')
        self.assertEqual(to_kebab_case(''), '')

    def test_separators(self):
        self.assertEqual(to_pascal_case('foo bar'), 'FooBar')
        self.assertEqual(to_camel_case('foo_bar'), 'fooBar')
        self.assertEqual(to_snake_case('foo-bar'), 'foo_bar')
        self.assertEqual(to_kebab_case('foo bar'), 'foo-bar')

    def test_single_word(self):
        self.assertEqual(to_pascal_case('foo'), 'Foo')
        self.assertEqual(to_camel_case('Foo'), 'foo')

    def test_repeated_and_leading_separators(self):
        self.assertEqual(to_snake_case('foo__bar'), 'foo_bar')
        self.assertEqual(to_snake_case('_foo'), '_foo')

    def test_camel_case_is_not_split(self):
        self.assertEqual(to_snake_case('fooBar'), 'foobar')


class TestStringValidators(unittest.TestCase):
    def test_email(self):
        self.assertTrue(validate_email('  a@b.co  '))
        self.assertFalse(validate_email('   '))
        self.assertTrue(validate_email('user@example.com'))
        self.assertFalse(validate_email('no-at'))
        self.assertFalse(validate_email('User@Example.com'))
        self.assertFalse(validate_email('a@b.museum'))
        self.assertTrue(validate_email('a@b.co.uk'))

    def test_url(self):
        self.assertTrue(validate_url('http://example.com'))
        self.assertTrue(validate_url('https://example.com/a?q=1#f'))
        self.assertFalse(validate_url('example.com'))
        self.assertFalse(validate_url('HTTP://example.com'))
        self.assertFalse(validate_url(''))

    def test_json(self):
        self.assertTrue(validate_json('{"a": 1}'))
        self.assertTrue(validate_json('[]'))
        self.assertTrue(validate_json('null'))
        self.assertFalse(validate_json('{'))
        self.assertFalse(validate_json(''))

    def test_base64(self):
        self.assertTrue(validate_base64('YQ=='))
        self.assertFalse(validate_base64('YQ'))
        self.assertTrue(validate_base64(''))

    def test_uuid(self):
        self.assertTrue(validate_uuid('01arz3ndektsv4rrffq69g5fav'))
        self.assertFalse(validate_uuid('01ARZ3NDEKTSV4RRFFQ69G5FAV'))
        hyphenated = '0123456789abcdef0123456789abcdef0123'
        self.assertEqual(len(hyphenated), 36)
        self.assertTrue(validate_uuid(hyphenated, 'uuidv4'))
        self.assertFalse(validate_uuid('0123456789abcdef0123456789abcdef', 'uuidv4'))
        with self.assertRaises(NameError):
            validate_uuid('abc', 'other')

    def test_new_uuid_shape(self):
        ulid = new_uuid('ulid')
        self.assertRegex(ulid, r'^[0-9a-z]{26}$')
        uuid_val = new_uuid('uuidv4')
        self.assertRegex(uuid_val, r'^[0-9a-f]{32}$')
        other = new_uuid('other')
        self.assertRegex(other, r'^[0-9a-f]{32}$')

    def test_random_str(self):
        self.assertEqual(random_str(0), '')
        digits = random_str(8, True)
        self.assertEqual(len(digits), 8)
        self.assertRegex(digits, r'^[0-9]{8}$')
        mixed = random_str(6)
        self.assertRegex(mixed, r'^[0-9a-zA-Z]{6}$')


class TestNl2brAndUrl2link(unittest.TestCase):
    def test_nl2br(self):
        self.assertEqual(nl2br('a\nb'), 'a<br>\nb')
        self.assertEqual(nl2br('a\n\nb'), 'a<br>\n<br>\nb')
        self.assertEqual(nl2br('a\r\nb'), 'a\r<br>\nb')

    def test_url2link(self):
        one = url2link('see https://example.com now')
        self.assertIn('<a href="https://example.com"', one)
        two = url2link('https://a.example https://b.example')
        self.assertEqual(len(re.findall(r'<a ', two)), 2)
        self.assertEqual(url2link('no link'), 'no link')


if __name__ == '__main__':
    unittest.main()
