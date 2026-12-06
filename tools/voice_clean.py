# -*- coding: utf-8 -*-
"""실시간 목소리 다듬기(CPU, numpy/scipy) — 블록 단위로 불리고 상태를 이어 간다.

NoiseGate  : 입력에 거는 노이즈 게이트(열림 기준·닫힘 여유·유지·닫히는 속도·닫혔을 때 줄이는 양).
MouthClean : 입력에서 쩝쩝·물먹는 소리 같은 짧은 딸깍 소리를 높은 대역만 눌러 줄인다(변환 전에 없애야 모델이 이상한 소리로 안 바꿈).
DeEsser    : 출력에서 ㅅ·ㅆ·ㅊ 치찰음이 튀는 순간 높은 대역만 눌러 줄인다.
Bright     : 출력의 3kHz 위 고음을 올려 먹먹함을 푼다.
"""
import numpy as np
from scipy.ndimage import median_filter
from scipy.signal import firwin, lfilter


def _db(x):
    return 20.0 * np.log10(np.maximum(x, 1e-9))


class _Split:
    """높은 대역 / 나머지로 나누기. 위상이 안 틀어지는 선형 위상 FIR(약 2ms) 을 쓰고
    원래 소리도 같은 만큼(약 1ms) 늦춰서, 높은 대역만 깎아도 나머지가 그대로 남게 한다."""

    def __init__(self, sr, fc):
        taps = int(sr * 0.002) | 1
        self.b = firwin(taps, fc, fs=sr, pass_zero=False)
        self.zi = np.zeros(taps - 1)
        self.dl = np.zeros((taps - 1) // 2)

    def split(self, x):
        hi, self.zi = lfilter(self.b, 1.0, x, zi=self.zi)
        ext = np.r_[self.dl, x]
        xd, self.dl = ext[: len(x)], ext[len(x):]
        return xd, hi


class NoiseGate:
    def __init__(self, sr, frame):
        self.sr, self.frame = sr, frame          # frame = 10ms 표본 수
        self.gain = 0.0
        self.hold_left = 0
        self.is_open = False
        self.level_db = -120.0                   # 화면 표시용(블록의 최대 프레임 크기)

    def process(self, x, on, open_db, hyst_db, hold_ms, release_ms, floor_db):
        n = len(x) // self.frame
        if n == 0:
            return x
        fr = x[: n * self.frame].reshape(n, self.frame)
        db = _db(np.sqrt(np.mean(fr * fr, axis=1)))
        self.level_db = float(db.max())
        if not on:
            self.is_open = True
            self.gain = 1.0
            return x
        floor = 10.0 ** (floor_db / 20.0)
        close_db = open_db - hyst_db
        hold_frames = int(hold_ms / 10.0)
        rel = np.exp(-10.0 / max(release_ms, 1.0))           # 10ms 마다 남는 비율
        gains = np.empty(n + 1, dtype=np.float32)
        gains[0] = self.gain
        for i in range(n):
            if db[i] >= open_db:
                self.is_open, self.hold_left = True, hold_frames
            elif db[i] < close_db:
                if self.hold_left > 0:
                    self.hold_left -= 1
                else:
                    self.is_open = False
            if self.is_open:
                self.gain = 1.0                                  # 여는 건 바로(말 첫소리 안 잘리게)
            else:
                self.gain = floor + (self.gain - floor) * rel    # 닫는 건 천천히
            gains[i + 1] = self.gain
        # 프레임 사이를 선으로 이어 표본마다 곱함(딸깍 소리 안 나게)
        env = np.interp(np.arange(n * self.frame), np.arange(n + 1) * self.frame, gains)
        y = x.copy()
        y[: n * self.frame] *= env.astype(x.dtype)
        y[n * self.frame:] *= gains[-1]
        return y


class MouthClean:
    """짧게(8ms 아래) 튀는 높은 대역 소리를 바로 앞뒤(약 50ms)보다 크면 눌러 줄인다.
    ㅅ·ㅊ·ㅍ 처럼 길게 이어지는 자음은 길이로 걸러서 안 건드린다."""

    W = 12          # 앞뒤 12칸(2ms 칸) = 약 24ms 씩
    MAX_RUN = 4     # 4칸(8ms) 넘게 이어지면 자음으로 보고 놔둠

    def __init__(self, sr):
        self.sr = sr
        self.split = _Split(sr, 2500.0)
        self.sub = max(16, int(sr * 0.002))
        self.hist = np.zeros(0)

    def process(self, x, amount):
        xd, hi = self.split.split(x.astype(np.float64))
        if amount <= 0:
            self.hist = np.zeros(0)
            return xd.astype(x.dtype)
        n = len(x) // self.sub
        if n == 0:
            return xd.astype(x.dtype)
        h = hi[: n * self.sub].reshape(n, self.sub)
        e = np.sqrt(np.mean(h * h, axis=1)) + 1e-9
        ext = np.r_[self.hist, e]
        loc = median_filter(ext, size=2 * self.W + 1, mode="nearest")[len(self.hist):]
        self.hist = ext[-self.W:]
        # amount 0→1 : 주변보다 12dB → 4dB 넘게 튀면 깎음
        thr = loc * 10.0 ** ((12.0 - 8.0 * amount) / 20.0)
        over = e / thr
        hit = over > 1.0
        # 길게 이어진 덩어리는 빼기
        i = 0
        while i < n:
            if hit[i]:
                j = i
                while j < n and hit[j]:
                    j += 1
                if j - i > self.MAX_RUN:
                    hit[i:j] = False
                i = j
            else:
                i += 1
        g = np.where(hit, 1.0 / np.minimum(over, 16.0) ** (0.6 + 0.4 * amount), 1.0)
        # 바로 옆 칸도 반쯤 같이(딸깍 앞뒤 꼬리)
        g = np.minimum(g, np.minimum(np.r_[1.0, g[:-1]], np.r_[g[1:], 1.0]) ** 0.5)
        env = np.repeat(g, self.sub)
        y = xd.copy()
        seg = slice(0, n * self.sub)
        y[seg] -= hi[seg] * (1.0 - env)
        return y.astype(x.dtype)


class DeEsser:
    """ㅅ·ㅆ·ㅊ 대역(약 5kHz 위)이 몸통보다 크게 튀면 그 대역만 눌러 줄인다."""

    def __init__(self, sr):
        self.sr = sr
        fc = min(5000.0, sr * 0.45 * 0.6)
        self.split = _Split(sr, fc)
        self.frame = max(32, int(sr * 0.005))
        self.gain = 1.0

    def process(self, x, amount):
        xd, hi = self.split.split(x.astype(np.float64))
        if amount <= 0:
            self.gain = 1.0
            return xd.astype(x.dtype)
        n = len(x) // self.frame
        if n == 0:
            return xd.astype(x.dtype)
        fx = xd[: n * self.frame].reshape(n, self.frame)
        fh = hi[: n * self.frame].reshape(n, self.frame)
        ex = np.sqrt(np.mean(fx * fx, axis=1)) + 1e-9
        eh = np.sqrt(np.mean(fh * fh, axis=1)) + 1e-9
        ratio_db = _db(eh) - _db(ex)               # 높은 대역이 전체에서 차지하는 정도
        # amount 0→1 : 기준 -6dB → -16dB, 최대 깎기 6dB → 18dB
        thr = -6.0 - 10.0 * amount
        max_cut = 6.0 + 12.0 * amount
        cut = np.clip((ratio_db - thr) * 1.5, 0.0, max_cut)
        cut[_db(ex) < -55.0] = 0.0                  # 거의 조용한 데선 안 건드림
        target = 10.0 ** (-cut / 20.0)
        gains = np.empty(n + 1)
        gains[0] = self.gain
        for i in range(n):
            t = target[i]
            self.gain = t if t < self.gain else self.gain + (t - self.gain) * 0.35   # 빨리 누르고 천천히 놓기
            gains[i + 1] = self.gain
        env = np.interp(np.arange(n * self.frame), np.arange(n + 1) * self.frame, gains)
        y = xd.copy()
        seg = slice(0, n * self.frame)
        y[seg] -= hi[seg] * (1.0 - env)
        return y.astype(x.dtype)


class Bright:
    """출력 고음 살리기(먹먹함 풀기) — 3kHz 위만 db 만큼 올린다. 선형 위상이라 나머지 소리는 그대로."""

    def __init__(self, sr):
        self.sp = _Split(sr, min(3000.0, sr * 0.2))

    def process(self, x, db):
        xd, hi = self.sp.split(x.astype(np.float64))
        return (xd + (10.0 ** (db / 20.0) - 1.0) * hi).astype(np.float32)
