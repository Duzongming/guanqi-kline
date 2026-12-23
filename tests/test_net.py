"""联网：虚拟网卡识别、DNS 应答解析。不联网。"""
import os, sys, unittest
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gq import net

RT = '''
          0.0.0.0          0.0.0.0      192.168.1.1      192.168.1.5     50
          0.0.0.0          0.0.0.0       198.18.0.2       198.18.0.1      0
'''


class T(unittest.TestCase):
    def test_routes(self):
        self.assertEqual(net.routes(RT), [(50, '192.168.1.5')])

    def test_plain(self):
        """没开虚拟网卡：原样连接，不绑地址。"""
        with mock.patch.object(net, 'source', lambda: None), mock.patch.object(net, '_REAL') as c:
            net.connect(('a.cn', 80), 3)
            c.assert_called_once_with(('a.cn', 80), 3)

    def test_bound_then_fallback(self):
        with mock.patch.object(net, 'source', lambda: '192.168.1.5'), mock.patch.object(net, '_REAL', side_effect=[OSError(), 'ok']) as c:
            self.assertEqual(net.connect(('1.2.3.4', 80), 3), 'ok')
            self.assertEqual(c.call_args_list[0].args, (('1.2.3.4', 80), 3, ('192.168.1.5', 0)))

    def test_answer(self):
        self.assertEqual(net.answer('{"Answer":[{"type":5,"data":"b.cn"},{"type":1,"data":"9.8.7.6"}]}'), '9.8.7.6')
        self.assertIsNone(net.answer('{"Status":3}'))


if __name__ == '__main__':
    unittest.main()
