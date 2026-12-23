import unittest

from RPI.vision.colors import classify


class FaceReferencesTest(unittest.TestCase):
    def test_confirmed_green_examples_classify_green(self):
        from PIL import Image
        image = Image.new('RGB', (2, 1))
        image.putdata([(202, 254, 190), (175, 243, 168)])
        refs = {'white': [199, 227, 241], 'red': [201, 117, 113],
                'green': [113, 172, 131], 'yellow': [255, 254, 224],
                'orange': [255, 214, 177], 'blue': [86, 156, 242]}
        profile = {'version': 2, 'distance_metric': 'hsv_hs_v1', 'id': 'test', 'image_size': [2, 1],
                   'facelet_references': {'D2': refs, 'D7': refs},
                   'max_distance': 150, 'min_margin': 5}
        result = classify(image, profile, {'D2': [0, 0, 1, 1], 'D7': [1, 0, 2, 1]})
        for sample in result.values():
            self.assertEqual(sample['color'], 'green')
            self.assertEqual(sample['distance_metric'], 'hsv_hs_v1')

    def test_thresholds_still_reject_a_distant_color(self):
        from PIL import Image
        profile = {'version': 2, 'distance_metric': 'hsv_hs_v1', 'id': 'test', 'image_size': [1, 1],
                   'facelet_references': {'D1': {'red': [255, 0, 0], 'blue': [0, 0, 255]}},
                   'max_distance': 10, 'min_margin': 5}
        result = classify(Image.new('RGB', (1, 1), (200, 50, 0)), profile, {'D1': [0, 0, 1, 1]})['D1']
        self.assertEqual(result['color'], 'UNKNOWN')
        self.assertEqual(result['rejection_reason'], 'DISTANCE_THRESHOLD')

    def test_equal_hue_saturation_is_ambiguous(self):
        from PIL import Image
        profile = {'version': 2, 'distance_metric': 'hsv_hs_v1', 'id': 'test', 'image_size': [1, 1],
                   'facelet_references': {'D1': {'red': [100, 0, 0], 'orange': [200, 0, 0]}},
                   'max_distance': 10, 'min_margin': 5}
        result = classify(Image.new('RGB', (1, 1), (100, 0, 0)), profile, {'D1': [0, 0, 1, 1]})['D1']
        self.assertEqual(result['color'], 'UNKNOWN')
        self.assertEqual(result['rejection_reason'], 'MARGIN_THRESHOLD')

    def test_profile_requires_explicit_metric(self):
        from PIL import Image
        profile = {'version': 2, 'id': 'test', 'image_size': [1, 1],
                   'facelet_references': {'D1': {'red': [100, 0, 0], 'blue': [0, 0, 100]}},
                   'max_distance': 10, 'min_margin': 5}
        with self.assertRaisesRegex(ValueError, 'distance_metric'):
            classify(Image.new('RGB', (1, 1)), profile, {'D1': [0, 0, 1, 1]})

    def test_rejects_mismatched_color_names(self):
        from PIL import Image
        profile = {'version': 2, 'distance_metric': 'hsv_hs_v1', 'id': 'test', 'image_size': [2, 1],
                   'facelet_references': {
                       'D1': {'red': [100, 0, 0], 'blue': [0, 0, 100]},
                       'F7': {'red': [100, 0, 0], 'green': [0, 100, 0]}},
                   'max_distance': 20, 'min_margin': 10}
        with self.assertRaises(ValueError):
            classify(Image.new('RGB', (2, 1)), profile, {'D1': [0, 0, 1, 1], 'F7': [1, 0, 2, 1]})

    def test_per_facelet_reference_selection_and_no_fallback(self):
        from PIL import Image
        image = Image.new('RGB', (2, 1), (100, 0, 0))
        regions = {'D1': [0, 0, 1, 1], 'D2': [1, 0, 2, 1]}
        profile = {'version': 2, 'distance_metric': 'hsv_hs_v1', 'id': 'test', 'image_size': [2, 1],
                   'facelet_references': {
                       'D1': {'red': [100, 0, 0], 'blue': [0, 0, 100]},
                       'D2': {'red': [0, 0, 100], 'blue': [100, 0, 0]}},
                   'max_distance': 20, 'min_margin': 10}
        result = classify(image, profile, regions)
        self.assertEqual(result['D1']['color'], 'red')
        self.assertEqual(result['D2']['color'], 'blue')
        del profile['facelet_references']['D2']
        with self.assertRaises(ValueError):
            classify(image, profile, regions)
