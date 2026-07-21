import unittest

from app.pipeline import MiniCpmEditor, QwenAsr


class PipelineNormalizationTests(unittest.TestCase):
    def test_qwen_result_normalization(self):
        self.assertEqual(QwenAsr._text([{"text": " 会议开始 "}]), "会议开始")

    def test_minicpm_json_extraction(self):
        payload = MiniCpmEditor._json('说明\n{"summary":"完成","action_items":[]}\n')
        self.assertEqual(payload["summary"], "完成")