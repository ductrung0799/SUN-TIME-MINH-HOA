import unittest
from datetime import datetime, timezone, timedelta
from PIL import Image
import suntime

TZ = timezone(timedelta(hours=7))

class SunTimeTests(unittest.TestCase):
    def test_solar_positions_are_finite(self):
        for hour in (0, 6, 12, 18, 23):
            alt, az = suntime.solar_position(datetime(2026, 12, 17, hour, 0, tzinfo=TZ))
            self.assertTrue(-90 <= alt <= 90)
            self.assertTrue(0 <= az < 360)

    def test_daytime_classification(self):
        alt, az = suntime.solar_position(datetime(2026, 12, 17, 12, 0, tzinfo=TZ))
        phase, label = suntime.get_phase(alt, az)
        self.assertEqual(phase, "day")
        self.assertEqual(label, "Ban ngày")

    def test_nighttime_classification(self):
        alt, az = suntime.solar_position(datetime(2026, 12, 17, 22, 0, tzinfo=TZ))
        phase, _ = suntime.get_phase(alt, az)
        self.assertEqual(phase, "night")

    def test_8k_source_dimensions(self):
        image_path = suntime.DEFAULT_IMAGE
        self.assertIsNotNone(image_path)
        with Image.open(image_path) as image:
            self.assertEqual(image.size, (7680, 4320))

    def test_renderer_outputs_8k(self):
        path, _, _, _ = suntime.render_wallpaper(datetime(2026, 12, 17, 12, 0, tzinfo=TZ))
        with Image.open(path) as image:
            self.assertEqual(image.size, (7680, 4320))

if __name__ == "__main__":
    unittest.main(verbosity=2)