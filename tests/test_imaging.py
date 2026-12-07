import unittest

from picgen.imaging import upscale_dims


class UpscaleDimTests(unittest.TestCase):
    def test_double(self):
        self.assertEqual(upscale_dims(512, 512, 2), (1024, 1024))

    def test_quad(self):
        self.assertEqual(upscale_dims(512, 512, 4), (2048, 2048))

    def test_keeps_aspect(self):
        self.assertEqual(upscale_dims(1024, 768, 2), (2048, 1536))

    def test_caps_long_side(self):
        self.assertEqual(upscale_dims(1024, 768, 4), (4096, 3072))

    def test_never_shrinks(self):
        self.assertEqual(upscale_dims(4096, 4096, 2), (4096, 4096))

    def test_resize_png_if_pillow(self):
        try:
            from io import BytesIO

            from PIL import Image

            from picgen.imaging import resize_png
        except Exception:
            self.skipTest("Pillow not installed")

        buffer = BytesIO()
        Image.new("RGB", (64, 32), "red").save(buffer, format="PNG")
        resized = resize_png(buffer.getvalue(), 128, 64)
        with Image.open(BytesIO(resized)) as image:
            self.assertEqual(image.size, (128, 64))


if __name__ == "__main__":
    unittest.main()
