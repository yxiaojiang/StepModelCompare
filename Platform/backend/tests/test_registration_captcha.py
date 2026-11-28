"""自测进程内验证码的边界与原子核销，依赖确定性时钟和标准库并发执行器。"""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import unittest
from unittest.mock import patch

from app.auth.captcha import RegistrationCaptcha


class RegistrationCaptchaTests(unittest.TestCase):
    """验证验证码固定容量、进程签名隔离以及多请求只能核销一次。"""

    def test_capacity_and_process_isolation(self):
        """超容量淘汰最早条目，重启生成的签名键不能验证上一实例令牌。"""
        registry = RegistrationCaptcha(120, 2, clock=lambda: 0)
        with patch("app.auth.captcha.secrets.choice", return_value="A"):
            first, second, third = (registry.issue()["captcha_token"] for _ in range(3))
        self.assertFalse(registry.consume(first, "AAAAA"))
        other = RegistrationCaptcha(120, 2, clock=lambda: 0)
        self.assertFalse(other.consume(second, "AAAAA"))
        self.assertTrue(registry.consume(second, "AAAAA"))
        self.assertTrue(registry.consume(third, "AAAAA"))

    def test_parallel_consumption_is_once_only(self):
        """两个并发请求提交同一正确答案，仅一个通过。"""
        registry = RegistrationCaptcha(120, 2)
        with patch("app.auth.captcha.secrets.choice", return_value="A"):
            token = registry.issue()["captcha_token"]
        gate = Barrier(2)

        def answer(_):
            gate.wait(timeout=5)
            return registry.consume(token, "AAAAA")

        with ThreadPoolExecutor(max_workers=2) as workers:
            self.assertCountEqual(workers.map(answer, range(2)), [False, True])
