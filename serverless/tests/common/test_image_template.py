import io
import os
import tempfile
import unittest
from PIL import Image as PilImage
from app.common.image import Image
from app.common.template_renderer import TemplateRenderer


def _png(width, height):
    buf = io.BytesIO()
    PilImage.new('RGB', (width, height), 'red').save(buf, format='PNG')
    return buf.getvalue()


def _open(data):
    return PilImage.open(io.BytesIO(data))


class TestImage(unittest.TestCase):
    def test_relative_shrinks_and_does_not_enlarge(self):
        shrunk = _open(Image(_png(40, 20)).resize(10, 10, 'relative'))
        self.assertLessEqual(shrunk.size[0], 10)
        self.assertLessEqual(shrunk.size[1], 10)
        self.assertLess(max(shrunk.size), 40)

        same = _open(Image(_png(8, 8)).resize(100, 100, 'relative'))
        self.assertEqual(same.size, (8, 8))

    def test_square_crop_is_square(self):
        cropped = _open(Image(_png(40, 20)).resize(8, 8, 'square_crop'))
        self.assertEqual(cropped.size, (8, 8))

    def test_non_jpeg_has_no_exif(self):
        self.assertEqual(Image(_png(4, 4)).exifs, {})


class TestTemplateRenderer(unittest.TestCase):
    def test_custom_delimiters_and_exists(self):
        with tempfile.TemporaryDirectory() as directory:
            with open(os.path.join(directory, 'mail.txt'), 'w') as handle:
                handle.write('Hello [[ inputs.name ]] {{ name }}')
            renderer = TemplateRenderer(directory)
            self.assertEqual(
                renderer.render('mail.txt', {'name': 'Ada'}),
                'Hello Ada {{ name }}')
            self.assertTrue(renderer.check_exists_tmplate('mail.txt'))
            self.assertFalse(renderer.check_exists_tmplate('missing.txt'))


if __name__ == '__main__':
    unittest.main()
