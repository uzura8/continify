import unittest
from app.common.string import strip_html_tags


class TestStripHtmlTags(unittest.TestCase):
    def test_strips_tags(self):
        html = '<p>Hello <strong>world</strong></p>'
        self.assertEqual(strip_html_tags(html), 'Hello world')

    def test_strips_script_and_noscript(self):
        html = '<div>visible</div><script>alert(1)</script><noscript>off</noscript>'
        self.assertEqual(strip_html_tags(html), 'visiblealert(1)off')

    def test_plain_text(self):
        self.assertEqual(strip_html_tags('plain text'), 'plain text')


if __name__ == '__main__':
    unittest.main()
