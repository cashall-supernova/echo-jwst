from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'pipeline'))
from update import http


class HttpRetryTests(unittest.TestCase):
    def test_custom_timeout_is_preserved_on_retry(self):
        response = Mock(status_code=200)
        with patch('update.requests.request', side_effect=[requests.ReadTimeout(), response]) as send, patch('update.time.sleep'):
            self.assertIs(http('POST', 'https://example.invalid', timeout=(10, 30), attempts=2), response)
        self.assertEqual([call.kwargs['timeout'] for call in send.call_args_list], [(10, 30), (10, 30)])
        self.assertTrue(all('attempts' not in call.kwargs for call in send.call_args_list))

    def test_single_attempt_returns_control_to_batch_splitter(self):
        with patch('update.requests.request', side_effect=requests.ReadTimeout()) as send:
            with self.assertRaises(requests.ReadTimeout):
                http('POST', 'https://example.invalid', attempts=1)
        self.assertEqual(send.call_count, 1)


if __name__ == '__main__':
    unittest.main()
