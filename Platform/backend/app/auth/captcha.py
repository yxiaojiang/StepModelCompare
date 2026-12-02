"""签发本地图形验证码并一次性核销。依赖标准库，签名键和短期答案摘要随应用进程销毁。"""

from collections import OrderedDict
import hmac
from math import cos, radians, sin
import re
import secrets
from threading import Lock
from time import monotonic

# 固定字形以七行五列位图表示，SVG 中只输出路径，避免答案作为文本节点出现。
_GLYPHS = {
    "2": (14, 17, 1, 2, 4, 8, 31), "3": (30, 1, 1, 14, 1, 1, 30),
    "4": (2, 6, 10, 18, 31, 2, 2), "5": (31, 16, 16, 30, 1, 1, 30),
    "6": (14, 16, 16, 30, 17, 17, 14), "7": (31, 1, 2, 4, 8, 8, 8),
    "8": (14, 17, 17, 14, 17, 17, 14), "9": (14, 17, 17, 15, 1, 1, 14),
    "A": (14, 17, 17, 31, 17, 17, 17), "C": (14, 17, 16, 16, 16, 17, 14),
    "E": (31, 16, 16, 30, 16, 16, 31), "F": (31, 16, 16, 30, 16, 16, 16),
    "H": (17, 17, 17, 31, 17, 17, 17), "J": (7, 2, 2, 2, 18, 18, 12),
    "K": (17, 18, 20, 24, 20, 18, 17), "M": (17, 27, 21, 21, 17, 17, 17),
    "N": (17, 25, 21, 19, 17, 17, 17), "P": (30, 17, 17, 30, 16, 16, 16),
    "R": (30, 17, 17, 30, 20, 18, 17), "T": (31, 4, 4, 4, 4, 4, 4),
    "U": (17, 17, 17, 17, 17, 17, 14), "V": (17, 17, 17, 17, 17, 10, 4),
    "X": (17, 17, 10, 4, 10, 17, 17), "Y": (17, 17, 10, 4, 4, 4, 4),
}
_ALPHABET = tuple(_GLYPHS)
_TOKEN = re.compile(r"[A-Za-z0-9_-]{32}\.[a-f0-9]{64}")


class RegistrationCaptcha:
    """以有界 LRU、固定 TTL 和进程内随机 HMAC 键管理注册验证码。"""

    def __init__(self, ttl: int, capacity: int, clock=monotonic):
        """以秒数 ttl、条数 capacity 初始化存储；非正参数抛 ValueError，clock 可供确定性自测。"""
        if ttl <= 0 or capacity <= 0:
            raise ValueError("验证码有效期与容量须为正数")
        self._ttl = ttl
        self._capacity = capacity
        self._clock = clock
        self._key = secrets.token_bytes(32)
        self._entries: OrderedDict[str, tuple[float, bytes]] = OrderedDict()
        self._lock = Lock()

    def issue(self) -> dict:
        """返回签名令牌、有效秒数和图形 SVG；淘汰过期和最早签发的验证码。"""
        nonce = secrets.token_urlsafe(24)
        answer = "".join(secrets.choice(_ALPHABET) for _ in range(5))
        svg = _draw_svg(answer)
        with self._lock:
            now = self._clock()
            while self._entries and next(iter(self._entries.values()))[0] <= now:
                self._entries.popitem(last=False)
            self._entries[nonce] = (now + self._ttl, self._digest(f"答案:{nonce}:{answer}"))
            if len(self._entries) > self._capacity:
                self._entries.popitem(last=False)
        return {"captcha_token": f"{nonce}.{self._digest('令牌:' + nonce).hex()}",
                "expires_in": self._ttl, "svg": svg}

    def consume(self, token: str, answer: str) -> bool:
        """原子消耗签名正确的 token，返回答案是否正确且未超时；篡改、过期或重放返回 False。"""
        if not _TOKEN.fullmatch(token):
            return False
        nonce, signature = token.split(".")
        if not hmac.compare_digest(self._digest("令牌:" + nonce).hex(), signature):
            return False
        with self._lock:
            entry = self._entries.pop(nonce, None)
            if entry is None or entry[0] <= self._clock():
                return False
        normalized = answer.strip().upper()
        if len(normalized) != 5 or any(character not in _GLYPHS for character in normalized):
            return False
        return hmac.compare_digest(entry[1], self._digest(f"答案:{nonce}:{normalized}"))

    def _digest(self, value: str) -> bytes:
        return hmac.digest(self._key, value.encode("utf-8"), "sha256")


def _draw_svg(answer: str) -> str:
    random_int = secrets.randbelow
    noise = []
    for _ in range(12):
        noise.append(
            f'<path d="M{random_int(170)} {random_int(48)} Q{random_int(170)} {random_int(48)} '
            f'{random_int(170)} {random_int(48)}" fill="none" stroke="#67869b" opacity=".38"/>'
        )
    pixels = []
    for index, character in enumerate(answer):
        left = 12 + 31 * index + random_int(9)
        top = 10 + random_int(8)
        angle = radians(random_int(31) - 15)
        cosine, sine = cos(angle), sin(angle)
        scale = .96 + random_int(15) / 100
        for row, line in enumerate(_GLYPHS[character]):
            for column in range(5):
                if not line & (16 >> column):
                    continue
                jitter_x, jitter_y = (random_int(13) / 10 - .6 for _ in range(2))
                corners = []
                for dx, dy in ((0, 0), (3.3, 0), (3.3, 3.3), (0, 3.3)):
                    x = (column * 3 + dx) * scale + jitter_x
                    y = (row * 3 + dy) * scale + jitter_y
                    corners.append(f"{left + x * cosine - y * sine:.1f} {top + x * sine + y * cosine:.1f}")
                pixels.append("M" + "L".join(corners) + "z")
    # 打散并合并轮廓，避免脚本通过元素顺序或逐字形路径直接读出验证码。
    secrets.SystemRandom().shuffle(pixels)
    glyphs = f'<path d="{"".join(pixels)}" fill="#18354c"/>'
    foreground = ''.join(
        f'<circle cx="{random_int(170)}" cy="{random_int(48)}" r="1" fill="#5a7387" opacity=".56"/>'
        for _ in range(28)
    )
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="170" height="48" viewBox="0 0 170 48">'
            '<rect width="170" height="48" fill="#eaf3f9"/>' + ''.join(noise) + glyphs + foreground + '</svg>')
