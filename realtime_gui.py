import os
import sys
import math

now_dir = os.path.dirname(os.path.abspath(__file__))

from tools.file_io import read_text

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

os.environ["OMP_NUM_THREADS"] = "4"

realtime_config_path = os.path.join(now_dir, "configs", "config.json")

flag_vc = False

# ── 화면 색 ─────────────────────────────────────────────
BG = "#17151c"        # 창 바탕
CARD = "#231f2b"      # 칸 바탕
INPUT = "#2f2a39"
TRACK = "#3d3648"
TEXT = "#efeaf5"
DIM = "#9a91a8"
PINK = "#ff7eb6"
GREEN = "#6fdc9a"
FONT = ("Malgun Gothic", 10)
FONT_B = ("Malgun Gothic", 10, "bold")

# 노브: 키, 이름, 최소, 최대, 한 칸, 기본, 표시 형식, 설명
KNOBS = {
    # 목소리 — 돌리는 즉시 바뀜
    "pitch": ("음높이", -16, 16, 1, 8, "{:+.0f}", "반음 단위. 남자 → 여자는 보통 +8 ~ +12"),
    "formant": ("굵기", -2, 2, 0.05, 0.0, "{:+.2f}", "올리면 가늘게, 내리면 굵게"),
    "index_rate": ("모델 닮기", 0, 1, 0.01, 0.4, "{:.2f}", "높이면 모델 목소리 결을 더 따라감(발음이 뭉개지면 낮추기)"),
    "rms_mix_rate": ("크기 따르기", 0, 1, 0.01, 0.0, "{:.2f}", "0 이면 내 말소리 크기 흐름을 그대로 따라감"),
    "bright": ("맑게", 0, 12, 0.5, 3.0, "{:+.1f}dB", "먹먹하면 올리기 — 3kHz 위 고음을 살림. 치찰음이 같이 커지면 치찰음도 올리기"),
    # 깨끗하게 — 돌리는 즉시 바뀜
    "gate_open_db": ("게이트", -80, -10, 1, -50, "{:.0f}dB", "이 크기보다 작은 소리는 막음. 키보드·숨소리가 새면 올리기"),
    "gate_hold": ("말끝 유지", 0, 600, 10, 200, "{:.0f}ms", "작아진 뒤에도 이만큼 더 열어 둠. 말끝이 잘리면 늘리기"),
    "gate_floor": ("막는 깊이", -80, 0, 1, -60, "{:.0f}dB", "막을 때 얼마나 줄일지. -80 이면 거의 무음"),
    "mouth_amount": ("쩝·물소리", 0, 100, 5, 40, "{:.0f}%", "짧게 튀는 쩝·딸깍·물먹는 소리를 바꾸기 전에 눌러 줌"),
    "deess_amount": ("치찰음", 0, 100, 5, 50, "{:.0f}%", "ㅅ·ㅆ·ㅊ 가 귀를 찌르면 올리기. 너무 올리면 혀 짧은 소리"),
    # 지연·끊김 — 다시 시작해야 바뀜
    "block_time": ("블록", 0.05, 1.0, 0.01, 0.25, "{:.2f}s", "한 번에 바꾸는 길이. 줄이면 지연 줄고 끊김 위험 늘어남"),
    "out_latency": ("끊김 방지", 0, 400, 10, 120, "{:.0f}ms", "소리 장치에 미리 쌓아 둘 여유. 같은 소리가 반복되거나 튀면 늘리기(그만큼 늦어짐)"),
    "crossfade_length": ("겹침", 0.01, 0.15, 0.01, 0.05, "{:.2f}s", "블록 이음새를 부드럽게"),
    "extra_time": ("앞 여유", 0.5, 5.0, 0.05, 2.5, "{:.2f}s", "앞 소리를 얼마나 같이 보고 바꿀지. 길수록 자연스럽지만 무거움"),
}
HOT = ("gate_open_db", "gate_hold", "gate_floor", "mouth_amount", "deess_amount", "bright")
COLD = ("block_time", "out_latency", "crossfade_length", "extra_time")
# 화면에서 뺀 게이트 값(고정)
GATE_FIXED = {"gate_hyst": 6, "gate_release": 120}


def printt(strr, *args):
    if len(args) == 0:
        print(strr, flush=True)
    else:
        print(strr % args, flush=True)


def free_comfy():
    """이 PC 의 ComfyUI 가 들고 있는 모델을 내려 달라고 한다(돌던 생성은 끝난 뒤에 내림 — 끊지 않음).
    영상 생성이 그래픽 메모리를 꽉 채우면 변환기 몫이 시스템 메모리로 밀려나 느려지고 끊김·되풀이가 난다."""
    import json as _j
    import urllib.request as _u
    try:
        req = _u.Request("http://127.0.0.1:8188/free", data=_j.dumps({"unload_models": True, "free_memory": True}).encode(),
                         headers={"Content-Type": "application/json"})
        _u.urlopen(req, timeout=2).close()
        printt("ComfyUI 에 그래픽 메모리 비워 달라고 함")
    except Exception:
        pass


def setup_theme(sg):
    sg.theme_add_new(
        "RVCPink",
        {
            "BACKGROUND": CARD, "TEXT": TEXT, "INPUT": INPUT, "TEXT_INPUT": TEXT,
            "SCROLL": TRACK, "BUTTON": (TEXT, "#4a4356"), "PROGRESS": (PINK, INPUT),
            "BORDER": 0, "SLIDER_DEPTH": 0, "PROGRESS_DEPTH": 0,
        },
    )
    sg.theme("RVCPink")
    sg.set_options(font=FONT, element_padding=(4, 3))


class Knob:
    """그래프 위에 그린 노브. 위아래로 끌기·휠로 돌리고, 두 번 누르면 기본값."""

    W, H = 92, 112

    def __init__(self, key, value=None):
        self.key = key
        self.label, self.lo, self.hi, self.step, self.default, self.fmt, self.tip = KNOBS[key]
        self.v = self.clamp(self.default if value is None else value)
        self._y0 = None
        self.g = None

    def clamp(self, v):
        v = round(round(float(v) / self.step) * self.step, 6)
        return min(self.hi, max(self.lo, v))

    def element(self, sg):
        self.g = sg.Graph((self.W, self.H), (0, 0), (100, 122), key=self.key, enable_events=True,
                          drag_submits=True, background_color=CARD, tooltip=self.tip, pad=(3, 2))
        return self.g

    def bind(self):
        self.g.bind("<MouseWheel>", "+WHEEL")
        self.g.bind("<Double-Button-1>", "+DBL")
        try:
            self.g.widget.configure(cursor="sb_v_double_arrow")
        except Exception:
            pass

    def draw(self):
        g = self.g
        g.erase()
        frac = (self.v - self.lo) / (self.hi - self.lo)
        g.draw_text(self.label, (50, 113), color=DIM, font=("Malgun Gothic", 9))
        box = ((16, 98), (84, 30))                      # 가운데 (50,64) 반지름 34
        g.draw_arc(*box, -270, 225, style="arc", arc_color=TRACK, line_width=7)
        if frac > 0.004:
            g.draw_arc(*box, -270 * frac, 225, style="arc", arc_color=PINK, line_width=7)
        g.draw_circle((50, 64), 22, fill_color=INPUT, line_color="#3a3445", line_width=1)
        a = math.radians(225 - 270 * frac)
        g.draw_line((50 + 8 * math.cos(a), 64 + 8 * math.sin(a)),
                    (50 + 19 * math.cos(a), 64 + 19 * math.sin(a)), color=TEXT, width=3)
        g.draw_text(self.fmt.format(self.v), (50, 12), color=TEXT, font=FONT_B)

    def handle(self, event, values):
        """노브 이벤트 처리. 값이 바뀌면 True."""
        old = self.v
        if event == self.key:
            pos = values.get(self.key)
            if not pos or pos[1] is None:
                return False
            y = pos[1]
            if self._y0 is None:
                self._y0, self._v0 = y, self.v
                return False
            self.v = self.clamp(self._v0 + (y - self._y0) / 120.0 * (self.hi - self.lo))
        elif event == self.key + "+UP":
            self._y0 = None
        elif event == self.key + "+WHEEL":
            d = getattr(self.g.user_bind_event, "delta", 0)
            self.v = self.clamp(self.v + (self.step if d > 0 else -self.step))
        elif event == self.key + "+DBL":
            self._y0 = None
            self.v = self.clamp(self.default)
        if self.v != old:
            self.draw()
            return True
        return False


def build_layout(sg, data, hostapis, input_devices, output_devices):
    """창 배치와 노브들. (GPU 없이 화면만 띄워 볼 수 있게 밖으로 뺌)"""
    knobs = {k: Knob(k, data.get(k)) for k in KNOBS}

    def card(title, rows, **kw):
        return sg.Frame("  " + title + "  ", rows, font=FONT_B, title_color=PINK,
                        relief=sg.RELIEF_FLAT, border_width=0, pad=(6, 6), **kw)

    def lab(t, w=8):
        return sg.Text(t, size=(w, 1), text_color=DIM)

    def row(*keys):
        return [knobs[k].element(sg) for k in keys]

    model = card("목소리 모델", [
        [lab("모델"), sg.Input(data.get("pth_path", ""), key="pth_path", size=(62, 1)),
         sg.FileBrowse("찾기", initial_folder=os.path.join(now_dir, "models"),
                       file_types=(("모델", "*.pth"),), size=(6, 1))],
        [lab("인덱스"), sg.Input(data.get("index_path", ""), key="index_path", size=(62, 1)),
         sg.FileBrowse("찾기", initial_folder=os.path.join(now_dir, "models"),
                       file_types=(("인덱스", "*.index"),), size=(6, 1))],
    ], expand_x=True)

    device = card("소리 장치", [
        [lab("마이크"),
         sg.Combo(input_devices, key="sg_input_device", default_value=data.get("sg_input_device", ""),
                  enable_events=True, size=(44, 1), readonly=True),
         sg.Combo(hostapis, key="sg_hostapi", default_value=data.get("sg_hostapi", ""),
                  enable_events=True, size=(20, 1), readonly=True, tooltip="장치 방식(보통 DirectSound)")],
        [lab("내보낼 곳"),
         sg.Combo(output_devices, key="sg_output_device", default_value=data.get("sg_output_device", ""),
                  enable_events=True, size=(44, 1), readonly=True),
         sg.Button("장치 다시 읽기", key="reload_devices", size=(17, 1))],
    ], expand_x=True)

    voice = card("목소리", [row("pitch", "formant", "index_rate", "rms_mix_rate", "bright")])

    clean = card("깨끗하게", [
        row("gate_open_db", "gate_hold", "gate_floor", "mouth_amount", "deess_amount"),
        [sg.Checkbox("게이트", key="gate_on", default=bool(data.get("gate_on", True)), enable_events=True,
                     font=FONT_B),
         sg.Graph((200, 14), (-80, 0), (0, 1), key="meter", background_color=INPUT, pad=((2, 4), (6, 6)),
                  tooltip="마이크 크기 — 흰 선(게이트)을 넘으면 열림"),
         sg.Text("멈춤", key="gate_state", text_color=DIM, size=(4, 1)),
         sg.Checkbox("잡음 줄이기", key="noise_reduce", enable_events=True,
                     default=bool(data.get("I_noise_reduce", False)),
                     tooltip="마이크에 깔리는 웅 소리·팬 소리를 바꾸기 전에 줄임(바꾼 목소리엔 안 걸어서 먹먹해지지 않음)")],
    ])

    perf = card("지연·끊김", [
        row("block_time", "out_latency", "crossfade_length", "extra_time"),
        [sg.Checkbox("가볍게", key="light_f0", default=data.get("f0method") == "fcpe", enable_events=True,
                     tooltip="음높이 모델을 가벼운 것(FCPE)으로 — 그래픽 메모리 0.15GB 덜 쓰고 빠름, 대신 음높이가 조금 덜 정확"),
         sg.Text("", key="cold_hint", text_color=PINK, font=("Malgun Gothic", 9), size=(44, 1))],
    ])

    bar = sg.Column([
        [sg.Button("▶  변환 시작", key="start_vc", button_color=(BG, PINK), font=("Malgun Gothic", 11, "bold"),
                   size=(13, 1)),
         sg.Button("■  멈춤", key="stop_vc", font=("Malgun Gothic", 11), size=(9, 1)),
         sg.Checkbox("내 목소리 그대로 듣기", key="im", default=False, enable_events=True),
         sg.Push(),
         sg.Text("지연", text_color=DIM), sg.Text("0", key="delay_time", size=(4, 1), font=FONT_B),
         sg.Text("ms  처리", text_color=DIM), sg.Text("0", key="infer_time", size=(4, 1), font=FONT_B),
         sg.Text("ms  끊김", text_color=DIM),
         sg.Text("0", key="glitch", size=(4, 1), font=FONT_B,
                 tooltip="소리가 늦어 잠깐 비운 횟수(옛 소리를 되풀이하지 않고 비움). 자주 늘면 [끊김 방지]를 올리기"),
         sg.Text("멈춤", key="run_state", text_color=DIM, size=(7, 1), justification="right", font=FONT_B)],
    ], background_color=CARD, pad=(6, 6), expand_x=True)

    head = [sg.Text("RVC 실시간 목소리", font=("Malgun Gothic", 15, "bold"), text_color=PINK,
                    background_color=BG, pad=(10, (10, 0))),
            sg.Text("끌어 올리고 내리기 · 휠 · 두 번 누르면 처음 값", text_color=DIM, background_color=BG,
                    pad=(8, (14, 0)))]
    mid = [sg.Column([[voice], [perf]], background_color=BG, pad=(0, 0), vertical_alignment="top"),
           sg.Column([[clean]], background_color=BG, pad=(0, 0), vertical_alignment="top")]
    return [head, [model], [device], mid, [bar]], knobs


if __name__ == "__main__":
    import json
    import re
    import time
    import traceback

    import librosa
    from tools.torchgate import TorchGate
    from tools.voice_clean import NoiseGate, MouthClean, DeEsser, Bright
    import queue
    import threading
    import numpy as np
    import FreeSimpleGUI as sg
    import sounddevice as sd
    import torch
    import torch.nn.functional as F
    import torchaudio.transforms as tat

    from configs.config import Config
    from infer import rtrvc as rvc_for_realtime
    from i18n.i18n import I18nAuto
    from tools.cuda_graph import cuda_graph_enabled, run_cuda_graph

    i18n = I18nAuto()

    class GUIConfig:
        def __init__(self) :
            self.pth_path = ""
            self.index_path = ""
            self.sr_type = "sr_model"
            self.I_noise_reduce = False
            self.O_noise_reduce = False
            self.f0method = "rmvpe"
            self.sg_hostapi = ""
            self.wasapi_exclusive = False
            self.sg_input_device = ""
            self.sg_output_device = ""
            self.gate_on = True
            for k, v in KNOBS.items():
                setattr(self, k, v[4])
            for k, v in GATE_FIXED.items():
                setattr(self, k, v)
            self.crossfade_time = self.crossfade_length

    class GUI:
        def __init__(self) :
            self.gui_config = GUIConfig()
            self.config = Config()
            printt("RVC_CUDA_GRAPH=%s", os.environ.get("RVC_CUDA_GRAPH", "0"))
            self.function = "vc"
            self.delay_time = 0
            self.hostapis = None
            self.input_devices = None
            self.output_devices = None
            self.input_devices_indices = None
            self.output_devices_indices = None
            self.stream = None
            self.meter_db = -120.0
            self.meter_open = False
            self.infer_ms = 0
            self.glitches = 0
            self.need_reinit = False
            self.last_reinit = 0.0
            self.vram_low = False
            self._shown = None
            self.update_devices()
            self.launcher()

        def default_devices(self, data):
            data["sg_hostapi"] = self.hostapis[0]
            data["sg_input_device"] = self.input_devices[
                self.input_devices_indices.index(sd.default.device[0])
            ]
            data["sg_output_device"] = self.output_devices[
                self.output_devices_indices.index(sd.default.device[1])
            ]

        def load(self):
            try:
                data = json.loads(read_text(realtime_config_path))
            except Exception:
                data = {"pth_path": "", "index_path": ""}
            if "gate_open_db" not in data and "threhold" in data:   # 옛 응답 임계값
                data["gate_open_db"] = data["threhold"]
            try:
                if data.get("sg_hostapi") in self.hostapis:
                    self.update_devices(hostapi_name=data["sg_hostapi"])
                    if (
                        data.get("sg_input_device") not in self.input_devices
                        or data.get("sg_output_device") not in self.output_devices
                    ):
                        self.update_devices()
                        self.default_devices(data)
                else:
                    self.default_devices(data)
            except Exception:
                printt(traceback.format_exc())
            gc = self.gui_config
            gc.f0method = data.get("f0method") if data.get("f0method") in ("pm", "rmvpe", "fcpe") else "rmvpe"
            gc.sr_type = data.get("sr_type", "sr_model")
            gc.gate_on = bool(data.get("gate_on", True))
            return data

        def launcher(self):
            data = self.load()
            setup_theme(sg)
            layout, self.knobs = build_layout(sg, data, self.hostapis, self.input_devices, self.output_devices)
            for k, kn in self.knobs.items():
                setattr(self.gui_config, k, kn.v)
            icon = os.path.join(now_dir, "rvc.ico")
            self.window = sg.Window(
                "RVC 실시간 목소리", layout=layout, finalize=True, background_color=BG,
                icon=icon if os.path.exists(icon) else None, margins=(6, 6),
            )
            for kn in self.knobs.values():
                kn.bind()
                kn.draw()
            self.refresh_status(force=True)
            self.event_handler()

        def kv(self, k):
            return self.knobs[k].v

        def save_settings(self, values):
            gc = self.gui_config
            settings = {
                "pth_path": values["pth_path"],
                "index_path": values["index_path"],
                "sg_hostapi": values["sg_hostapi"],
                "sg_wasapi_exclusive": False,
                "sg_input_device": values["sg_input_device"],
                "sg_output_device": values["sg_output_device"],
                "sr_type": gc.sr_type,
                "f0method": gc.f0method,
                "I_noise_reduce": bool(values["noise_reduce"]),
                "O_noise_reduce": False,
                "gate_on": bool(values["gate_on"]),
            }
            settings.update({k: self.kv(k) for k in KNOBS})
            settings.update(GATE_FIXED)
            try:
                with open(realtime_config_path, "w", encoding="utf8") as j:
                    json.dump(settings, j, ensure_ascii=False)
            except Exception:
                printt(traceback.format_exc())

        def refresh_status(self, force=False):
            """마이크 크기 막대·게이트 상태·처리 시간 그리기(화면 쪽에서만, 0.08초마다)"""
            gc = self.gui_config
            lvl = max(-80.0, min(0.0, self.meter_db)) if flag_vc else -80.0
            state = (round(lvl), self.meter_open, flag_vc, gc.gate_on, gc.gate_open_db, self.infer_ms,
                     self.glitches)
            if not force and state == self._shown:
                return
            self._shown = state
            m = self.window["meter"]
            m.erase()
            if lvl > -80:
                m.draw_rectangle((-80, 0), (lvl, 1), line_width=0,
                                 fill_color=PINK if (self.meter_open or not gc.gate_on) else "#6b6378")
            if gc.gate_on:
                m.draw_line((gc.gate_open_db, 0), (gc.gate_open_db, 1), color="#ffffff", width=2)
            if not flag_vc:
                self.window["gate_state"].update("멈춤", text_color=DIM)
            elif not gc.gate_on:
                self.window["gate_state"].update("꺼짐", text_color=DIM)
            elif self.meter_open:
                self.window["gate_state"].update("열림", text_color=GREEN)
            else:
                self.window["gate_state"].update("닫힘", text_color=DIM)
            self.window["run_state"].update("변환 중" if flag_vc else "멈춤", text_color=GREEN if flag_vc else DIM)
            self.window["glitch"].update(self.glitches if flag_vc else 0)
            late = flag_vc and self.infer_ms > gc.block_time * 1000 * 0.8
            self.window["infer_time"].update(int(self.infer_ms) if flag_vc else 0,
                                             text_color=PINK if late else TEXT)

        def on_devices(self, values):
            self.gui_config.sg_hostapi = values["sg_hostapi"]
            self.update_devices(hostapi_name=values["sg_hostapi"])
            if self.gui_config.sg_hostapi not in self.hostapis:
                self.gui_config.sg_hostapi = self.hostapis[0]
            self.window["sg_hostapi"].Update(values=self.hostapis)
            self.window["sg_hostapi"].Update(value=self.gui_config.sg_hostapi)
            if self.gui_config.sg_input_device not in self.input_devices and len(self.input_devices) > 0:
                self.gui_config.sg_input_device = self.input_devices[0]
            self.window["sg_input_device"].Update(values=self.input_devices)
            self.window["sg_input_device"].Update(value=self.gui_config.sg_input_device)
            if self.gui_config.sg_output_device not in self.output_devices:
                self.gui_config.sg_output_device = self.output_devices[0]
            self.window["sg_output_device"].Update(values=self.output_devices)
            self.window["sg_output_device"].Update(value=self.gui_config.sg_output_device)
            self.refresh_status(force=True)

        def on_knob(self, k):
            gc = self.gui_config
            v = self.kv(k)
            setattr(gc, k, v)
            if k == "pitch" and hasattr(self, "rvc"):
                self.rvc.change_key(v)
            elif k == "formant" and hasattr(self, "rvc"):
                self.rvc.change_formant(v)
            elif k == "index_rate" and hasattr(self, "rvc"):
                self.rvc.change_index_rate(v)
            elif k in COLD:
                gc.crossfade_time = gc.crossfade_length
                if flag_vc:
                    self.window["cold_hint"].update("바꾼 값은 [멈춤] → [변환 시작] 하면 적용돼요")
            if k in HOT:
                self.refresh_status(force=True)

        def event_handler(self):
            global flag_vc
            while True:
                event, values = self.window.read(timeout=80)
                if event == sg.WINDOW_CLOSED:
                    self.stop_stream()
                    sys.exit()
                if event == sg.TIMEOUT_EVENT:
                    self.refresh_status()
                    # 바꾸기가 계속 늦으면(그래픽 메모리가 밀려난 상태) 손으로 [멈춤]→[시작] 하던 걸 알아서
                    if flag_vc and self.need_reinit and time.time() - self.last_reinit > 60:
                        self.need_reinit = False
                        self.last_reinit = time.time()
                        printt("계속 늦어서 변환 엔진을 다시 올림(%s)", time.strftime("%H:%M:%S"))
                        self.stop_stream()
                        self.start(values)
                    continue
                base = event.split("+")[0] if isinstance(event, str) else event
                if base in self.knobs:
                    if self.knobs[base].handle(event, values):
                        self.on_knob(base)
                    continue
                if event in ("reload_devices", "sg_hostapi"):
                    self.on_devices(values)
                elif event == "start_vc" and not flag_vc:
                    self.start(values)
                elif event == "gate_on":
                    self.gui_config.gate_on = bool(values["gate_on"])
                    self.refresh_status(force=True)
                elif event == "noise_reduce":
                    on = bool(values["noise_reduce"])
                    if self.stream is not None and on != self.gui_config.I_noise_reduce:
                        self.delay_time += (1 if on else -1) * min(self.gui_config.crossfade_time, 0.04)
                        self.window["delay_time"].update(int(np.round(self.delay_time * 1000)))
                    self.gui_config.I_noise_reduce = on
                elif event == "light_f0" and flag_vc:
                    self.window["cold_hint"].update("바꾼 값은 [멈춤] → [변환 시작] 하면 적용돼요")
                elif event == "im":
                    self.function = "im" if values["im"] else "vc"
                elif event in ("stop_vc", "sg_input_device", "sg_output_device"):
                    self.stop_stream()
                    self.window["cold_hint"].update("")
                    self.refresh_status(force=True)

        def start(self, values):
            if not self.set_values(values):
                return
            printt(i18n("CUDA可用：%s"), torch.cuda.is_available())
            try:
                self.start_vc()
            except Exception:
                err = traceback.format_exc()
                printt(err)
                self.stop_stream()
                sg.popup_error("변환을 시작하지 못했어요.\n\n" + err.strip().splitlines()[-1],
                               title="RVC 실시간 목소리", background_color=CARD)
                return
            self.save_settings(values)
            gc = self.gui_config
            if self.stream is not None:
                # 받는 블록(받기 장치 지연에 들어 있음) + 쌓아 두는 여유(끊김 방지 + 평균 반 블록) + 내보내기 장치 지연
                self.delay_time = (self.stream.latency + self.out_stream.latency + gc.block_time * 0.5
                                   + gc.out_latency / 1000.0 + gc.crossfade_time + 0.03)
            if gc.I_noise_reduce:
                self.delay_time += min(gc.crossfade_time, 0.04)
            self.window["delay_time"].update(int(np.round(self.delay_time * 1000)))
            self.window["cold_hint"].update(
                "그래픽카드 메모리가 거의 꽉 찼어요(영상 작업 중?) — 끊기면 그 작업이 끝난 뒤 나아져요"
                if self.vram_low else "")
            self.refresh_status(force=True)

        def set_values(self, values):
            if len(values["pth_path"].strip()) == 0:
                sg.popup("모델 파일(.pth)을 골라 주세요.", title="RVC 실시간 목소리")
                return False
            if len(values["index_path"].strip()) == 0:
                sg.popup("인덱스 파일(.index)을 골라 주세요.", title="RVC 실시간 목소리")
                return False
            pattern = re.compile("[^\x00-\x7F]+")
            if pattern.findall(values["pth_path"]) or pattern.findall(values["index_path"]):
                sg.popup("모델·인덱스 파일 경로에 한글 등 영어가 아닌 글자가 있으면 못 읽어요.", title="RVC 실시간 목소리")
                return False
            self.set_devices(values["sg_input_device"], values["sg_output_device"])
            gc = self.gui_config
            gc.sg_hostapi = values["sg_hostapi"]
            gc.sg_wasapi_exclusive = False
            gc.sg_input_device = values["sg_input_device"]
            gc.sg_output_device = values["sg_output_device"]
            gc.pth_path = values["pth_path"]
            gc.index_path = values["index_path"]
            gc.I_noise_reduce = bool(values["noise_reduce"])
            gc.O_noise_reduce = False
            gc.gate_on = bool(values["gate_on"])
            gc.f0method = "fcpe" if values["light_f0"] else "rmvpe"
            for k in KNOBS:
                setattr(gc, k, self.kv(k))
            gc.crossfade_time = gc.crossfade_length
            self.function = "im" if values["im"] else "vc"
            return True

        def start_vc(self):
            free_comfy()
            torch.cuda.empty_cache()
            self.rvc = rvc_for_realtime.RVC(
                self.gui_config.pitch,
                self.gui_config.formant,
                self.gui_config.pth_path,
                self.gui_config.index_path,
                self.gui_config.index_rate,
                self.config,
                self.rvc if hasattr(self, "rvc") else None,
            )
            for unused in ({"rmvpe": "model_fcpe", "fcpe": "model_rmvpe"}.get(self.gui_config.f0method, ""),):
                if unused and hasattr(self.rvc, unused):
                    delattr(self.rvc, unused)
            self.gui_config.samplerate = (
                self.rvc.tgt_sr
                if self.gui_config.sr_type == "sr_model"
                else self.get_device_samplerate()
            )
            self.gui_config.channels = self.get_device_channels()
            self.zc = self.gui_config.samplerate // 100
            self.block_frame = (
                int(
                    np.round(
                        self.gui_config.block_time
                        * self.gui_config.samplerate
                        / self.zc
                    )
                )
                * self.zc
            )
            self.block_frame_16k = 160 * self.block_frame // self.zc
            self.crossfade_frame = (
                int(
                    np.round(
                        self.gui_config.crossfade_time
                        * self.gui_config.samplerate
                        / self.zc
                    )
                )
                * self.zc
            )
            self.sola_buffer_frame = min(self.crossfade_frame, 4 * self.zc)
            self.sola_search_frame = self.zc
            self.extra_frame = (
                int(
                    np.round(
                        self.gui_config.extra_time
                        * self.gui_config.samplerate
                        / self.zc
                    )
                )
                * self.zc
            )
            self.input_wav = torch.zeros(
                self.extra_frame
                + self.crossfade_frame
                + self.sola_search_frame
                + self.block_frame,
                device=self.config.device,
                dtype=torch.float32,
            )
            self.input_wav_denoise = self.input_wav.clone()
            self.input_wav_res = torch.zeros(
                160 * self.input_wav.shape[0] // self.zc,
                device=self.config.device,
                dtype=torch.float32,
            )
            self.sola_buffer = torch.zeros(
                self.sola_buffer_frame, device=self.config.device, dtype=torch.float32
            )
            self.sola_den_kernel = torch.ones(
                1,
                1,
                self.sola_buffer_frame,
                device=self.config.device,
                dtype=torch.float32,
            )
            self.nr_buffer = self.sola_buffer.clone()
            self.output_buffer = self.input_wav.clone()
            self.skip_head = self.extra_frame // self.zc
            self.return_length = (
                self.block_frame + self.sola_buffer_frame + self.sola_search_frame
            ) // self.zc
            self.fade_in_window = (
                torch.sin(
                    0.5
                    * np.pi
                    * torch.linspace(
                        0.0,
                        1.0,
                        steps=self.sola_buffer_frame,
                        device=self.config.device,
                        dtype=torch.float32,
                    )
                )
                ** 2
            )
            self.fade_out_window = 1 - self.fade_in_window
            self.resampler = tat.Resample(
                orig_freq=self.gui_config.samplerate,
                new_freq=16000,
                dtype=torch.float32,
            ).to(self.config.device)
            if self.rvc.tgt_sr != self.gui_config.samplerate:
                self.resampler2 = tat.Resample(
                    orig_freq=self.rvc.tgt_sr,
                    new_freq=self.gui_config.samplerate,
                    dtype=torch.float32,
                ).to(self.config.device)
            else:
                self.resampler2 = None
            # Bundled torch.istft is not CUDA Graph-capturable, so TorchGate
            # stays eager while resampling and RVC inference still use graphs.
            self.tg = TorchGate(
                sr=self.gui_config.samplerate, n_fft=4 * self.zc, prop_decrease=0.9
            ).to(self.config.device)
            # 노이즈 게이트·입소리(입력), 치찰음(출력) — CPU 에서 블록마다
            self.gate = NoiseGate(self.gui_config.samplerate, self.zc)
            self.mouth = MouthClean(self.gui_config.samplerate)
            self.deesser = DeEsser(self.gui_config.samplerate)
            self.bright = Bright(self.gui_config.samplerate)
            self.prewarm_cuda_graph()
            torch.cuda.empty_cache()    # 준비하며 잠깐 쓴 그래픽 메모리를 돌려줌(다른 프로그램 몫)
            if torch.cuda.is_available():
                free, total = torch.cuda.mem_get_info()
                self.vram_mb = torch.cuda.memory_reserved() // 2 ** 20
                printt("그래픽 메모리 · 변환기 %dMB · 남은 것 %.1fGB / %.1fGB",
                       self.vram_mb, free / 2 ** 30, total / 2 ** 30)
                self.vram_low = free < 700 * 2 ** 20
            self.start_stream()

        def prewarm_cuda_graph(self):
            if not cuda_graph_enabled(self.config.device):
                return
            try:
                printt(i18n("正在预热CUDA Graph"))
                samples = self.input_wav_res.shape[0]
                phase = torch.arange(
                    samples, device=self.config.device, dtype=torch.float32
                )
                probe = 0.05 * torch.sin(2 * np.pi * 220.0 * phase / 16000.0)
                self.input_wav_res.copy_(probe)

                if self.gui_config.I_noise_reduce:
                    short = self.input_wav[
                        -self.sola_buffer_frame - self.block_frame :
                    ].unsqueeze(0)
                    self.tg(short, self.input_wav.unsqueeze(0))

                resample_input = self.input_wav[-self.block_frame - 2 * self.zc :]
                run_cuda_graph(
                    self.resampler,
                    "realtime-input-resample",
                    lambda audio: self.resampler(audio),
                    resample_input,
                )

                inferred = self.rvc.infer(
                    self.input_wav_res,
                    self.block_frame_16k,
                    self.skip_head,
                    self.return_length,
                    self.gui_config.f0method,
                )
                if self.resampler2 is not None:
                    inferred = run_cuda_graph(
                        self.resampler2,
                        "realtime-output-resample",
                        lambda audio: self.resampler2(audio),
                        inferred,
                    )
                if self.gui_config.O_noise_reduce:
                    self.tg(inferred.unsqueeze(0), self.output_buffer.unsqueeze(0))
                torch.cuda.synchronize(self.config.device)
                printt(i18n("CUDA Graph预热完成"))
            except Exception:
                printt(traceback.format_exc())
            finally:
                self.input_wav.zero_()
                self.input_wav_denoise.zero_()
                self.input_wav_res.zero_()
                self.output_buffer.zero_()
                self.sola_buffer.zero_()
                self.nr_buffer.zero_()
                self.rvc.cache_pitch.zero_()
                self.rvc.cache_pitchf.zero_()

        def start_stream(self):
            global flag_vc
            if not flag_vc:
                flag_vc = True
                if (
                    "WASAPI" in self.gui_config.sg_hostapi
                    and self.gui_config.sg_wasapi_exclusive
                ):
                    extra_settings = sd.WasapiSettings(exclusive=True)
                else:
                    extra_settings = None
                # 받기·바꾸기·내보내기를 따로 돌린다(옛날엔 한 번에 해서, 한 블록이 늦으면 소리 장치가
                # 옛 소리를 되풀이하고 두 장치의 시계 차이가 쌓여 결국 [멈춤]→[시작]으로 풀어야 했음)
                sr, B = self.gui_config.samplerate, self.block_frame
                self.in_q = queue.Queue(maxsize=8)
                self.ring = np.zeros(0, np.float32)
                self.ring_lock = threading.Lock()
                self.margin = int(sr * self.gui_config.out_latency / 1000.0)
                self.primed = False
                self.fade_next = False
                self.glitches = 0
                self.late_hist = []
                self.need_reinit = False
                self.in_ch = min(sd.query_devices(sd.default.device[0])["max_input_channels"], 2)
                self.out_ch = min(sd.query_devices(sd.default.device[1])["max_output_channels"], 2)
                self.worker = threading.Thread(target=self.work_loop, daemon=True)
                self.worker.start()
                self.out_stream = sd.OutputStream(
                    callback=self.out_callback, samplerate=sr, channels=self.out_ch, dtype="float32",
                    extra_settings=extra_settings, latency="low",
                )
                self.stream = sd.InputStream(
                    callback=self.in_callback, blocksize=B, samplerate=sr, channels=self.in_ch,
                    dtype="float32", extra_settings=extra_settings, latency="low",
                )
                self.out_stream.start()
                self.stream.start()

        def stop_stream(self):
            global flag_vc
            if flag_vc:
                flag_vc = False
                for s in (getattr(self, "stream", None), getattr(self, "out_stream", None)):
                    if s is not None:
                        try:
                            s.abort()
                            s.close()
                        except Exception:
                            printt(traceback.format_exc())
                self.stream = self.out_stream = None
                w = getattr(self, "worker", None)
                if w is not None and w is not threading.current_thread():
                    w.join(timeout=2)

        def in_callback(self, indata, frames, times, status):
            """마이크 블록을 받아 줄에 넣기만(무거운 일은 work_loop). 줄이 꽉 차면 가장 옛 것을 버림."""
            blk = indata.mean(axis=1).astype(np.float32)
            try:
                self.in_q.put_nowait(blk)
            except queue.Full:
                try:
                    self.in_q.get_nowait()
                except queue.Empty:
                    pass
                self.in_q.put_nowait(blk)

        def work_loop(self):
            gc = self.gui_config
            B = self.block_frame
            while flag_vc:
                try:
                    blk = self.in_q.get(timeout=0.5)
                except queue.Empty:
                    continue
                # 밀려 있으면(바꾸기가 늦었던 뒤) 옛 블록은 건너뛰고 따라잡음 — 지연이 쌓이지 않게
                while self.in_q.qsize() > 1:
                    blk = self.in_q.get_nowait()
                t0 = time.perf_counter()
                try:
                    out = self.process_block(blk)
                except Exception:
                    printt(traceback.format_exc())
                    continue
                dt = time.perf_counter() - t0
                self.infer_ms = int(dt * 1000)
                # 지켜보기: 최근 40블록 중 12번 넘게 늦으면(그래픽 메모리가 밀려난 상태) 엔진을 다시 올림
                self.late_hist = (self.late_hist + [dt > gc.block_time * 0.9])[-40:]
                if sum(self.late_hist) >= 12:
                    self.late_hist = []
                    self.need_reinit = True
                with self.ring_lock:
                    lvl = len(self.ring)
                    if lvl > self.margin + B:       # 너무 쌓임(시계 차이·밀린 뒤) → 앞을 버려 지연을 되돌림
                        self.ring = self.ring[lvl - self.margin:]
                        self.fade_next = True
                    self.ring = np.concatenate([self.ring, out])

        def out_callback(self, outdata, frames, times, status):
            """바꾼 소리를 내보내기. 모자라면 옛 소리를 되풀이하지 않고 잠깐 비우고, 다시 넉넉히 쌓이면 이어 감."""
            with self.ring_lock:
                if not self.primed:
                    if len(self.ring) >= self.margin + self.block_frame:
                        self.primed, self.fade_next = True, True
                    else:
                        outdata[:] = 0
                        return
                n = min(frames, len(self.ring))
                y = self.ring[:n].copy()
                self.ring = self.ring[n:]
                fade_in, self.fade_next = self.fade_next, False
                if n < frames:
                    self.primed = False
                    self.glitches += 1
            f = min(64, n)
            if fade_in and f:
                y[:f] *= np.linspace(0.0, 1.0, f, dtype=np.float32)
            if n < frames and f:
                y[-f:] *= np.linspace(1.0, 0.0, f, dtype=np.float32)
            outdata[:n] = y[:, None]
            outdata[n:] = 0

        def process_block(self, indata):
            """블록 하나 바꾸기(입소리·게이트 → 변환 → 고음·치찰음). → 내보낼 소리(1채널)"""
            gc = self.gui_config
            # 입소리(쩝·딸깍·물소리) 먼저 누르고 → 노이즈 게이트
            indata = self.mouth.process(indata, gc.mouth_amount / 100.0)
            indata = self.gate.process(
                indata, gc.gate_on, gc.gate_open_db, gc.gate_hyst,
                gc.gate_hold, gc.gate_release, gc.gate_floor,
            ).astype(np.float32)
            self.meter_db = self.gate.level_db
            self.meter_open = self.gate.is_open
            self.input_wav[: -self.block_frame] = self.input_wav[
                self.block_frame :
            ].clone()
            self.input_wav[-indata.shape[0] :] = torch.from_numpy(indata).to(
                self.config.device
            )
            self.input_wav_res[: -self.block_frame_16k] = self.input_wav_res[
                self.block_frame_16k :
            ].clone()
            # input noise reduction and resampling
            if gc.I_noise_reduce:
                self.input_wav_denoise[: -self.block_frame] = self.input_wav_denoise[
                    self.block_frame :
                ].clone()
                input_wav = self.input_wav[-self.sola_buffer_frame - self.block_frame :]
                input_wav = self.tg(
                    input_wav.unsqueeze(0), self.input_wav.unsqueeze(0)
                ).squeeze(0)
                input_wav[: self.sola_buffer_frame] *= self.fade_in_window
                input_wav[: self.sola_buffer_frame] += (
                    self.nr_buffer * self.fade_out_window
                )
                self.input_wav_denoise[-self.block_frame :] = input_wav[
                    : self.block_frame
                ]
                self.nr_buffer[:] = input_wav[self.block_frame :]
                resample_input = self.input_wav_denoise[
                    -self.block_frame - 2 * self.zc :
                ]
                self.input_wav_res[-self.block_frame_16k - 160 :] = run_cuda_graph(
                    self.resampler,
                    "realtime-input-resample",
                    lambda audio: self.resampler(audio),
                    resample_input,
                )[160:]
            else:
                resample_input = self.input_wav[-indata.shape[0] - 2 * self.zc :]
                self.input_wav_res[-160 * (indata.shape[0] // self.zc + 1) :] = run_cuda_graph(
                    self.resampler,
                    "realtime-input-resample",
                    lambda audio: self.resampler(audio),
                    resample_input,
                )[160:]
            # infer
            if self.function == "vc":
                infer_wav = self.rvc.infer(
                    self.input_wav_res,
                    self.block_frame_16k,
                    self.skip_head,
                    self.return_length,
                    gc.f0method,
                )
                if self.resampler2 is not None:
                    infer_wav = run_cuda_graph(
                        self.resampler2,
                        "realtime-output-resample",
                        lambda audio: self.resampler2(audio),
                        infer_wav,
                    )
            elif gc.I_noise_reduce:
                infer_wav = self.input_wav_denoise[self.extra_frame :].clone()
            else:
                infer_wav = self.input_wav[self.extra_frame :].clone()
            # output noise reduction
            if gc.O_noise_reduce and self.function == "vc":
                self.output_buffer[: -self.block_frame] = self.output_buffer[
                    self.block_frame :
                ].clone()
                self.output_buffer[-self.block_frame :] = infer_wav[-self.block_frame :]
                infer_wav = self.tg(
                    infer_wav.unsqueeze(0), self.output_buffer.unsqueeze(0)
                ).squeeze(0)
            # volume envelop mixing
            if gc.rms_mix_rate < 1 and self.function == "vc":
                if gc.I_noise_reduce:
                    input_wav = self.input_wav_denoise[self.extra_frame :]
                else:
                    input_wav = self.input_wav[self.extra_frame :]
                rms1 = librosa.feature.rms(
                    y=input_wav[: infer_wav.shape[0]].cpu().numpy(),
                    frame_length=4 * self.zc,
                    hop_length=self.zc,
                )
                rms1 = torch.from_numpy(rms1).to(self.config.device)
                rms1 = F.interpolate(
                    rms1.unsqueeze(0),
                    size=infer_wav.shape[0] + 1,
                    mode="linear",
                    align_corners=True,
                )[0, 0, :-1]
                rms2 = librosa.feature.rms(
                    y=infer_wav[:].cpu().numpy(),
                    frame_length=4 * self.zc,
                    hop_length=self.zc,
                )
                rms2 = torch.from_numpy(rms2).to(self.config.device)
                rms2 = F.interpolate(
                    rms2.unsqueeze(0),
                    size=infer_wav.shape[0] + 1,
                    mode="linear",
                    align_corners=True,
                )[0, 0, :-1]
                rms2 = torch.max(rms2, torch.zeros_like(rms2) + 1e-3)
                infer_wav *= torch.pow(
                    rms1 / rms2, 1.0 - gc.rms_mix_rate
                )
            # SOLA algorithm from https://github.com/yxlllc/DDSP-SVC
            conv_input = infer_wav[
                None, None, : self.sola_buffer_frame + self.sola_search_frame
            ]
            cor_nom = F.conv1d(conv_input, self.sola_buffer[None, None, :])
            cor_den = torch.sqrt(
                F.conv1d(
                    conv_input**2,
                    self.sola_den_kernel,
                )
                + 1e-8
            )
            if sys.platform == "darwin":
                _, sola_offset = torch.max(cor_nom[0, 0] / cor_den[0, 0])
                sola_offset = sola_offset.item()
            else:
                sola_offset = torch.argmax(cor_nom[0, 0] / cor_den[0, 0])
            infer_wav = infer_wav[sola_offset:]
            infer_wav[: self.sola_buffer_frame] *= self.fade_in_window
            infer_wav[: self.sola_buffer_frame] += (
                self.sola_buffer * self.fade_out_window
            )
            self.sola_buffer[:] = infer_wav[
                self.block_frame : self.block_frame + self.sola_buffer_frame
            ]
            out = infer_wav[: self.block_frame].cpu().numpy()
            # 고음 살리고(먹먹함) → 치찰음(ㅅ·ㅆ·ㅊ) 눌러 주기 — 내보내기 바로 전
            out = self.bright.process(out, gc.bright)
            out = self.deesser.process(out, gc.deess_amount / 100.0)
            return np.asarray(out, np.float32)

        def update_devices(self, hostapi_name=None):
            """获取设备列表"""
            global flag_vc
            flag_vc = False
            sd._terminate()
            sd._initialize()
            devices = sd.query_devices()
            hostapis = sd.query_hostapis()
            for hostapi in hostapis:
                for device_idx in hostapi["devices"]:
                    devices[device_idx]["hostapi_name"] = hostapi["name"]
            self.hostapis = [hostapi["name"] for hostapi in hostapis]
            if hostapi_name not in self.hostapis:
                hostapi_name = self.hostapis[0]
            self.input_devices = [
                d["name"]
                for d in devices
                if d["max_input_channels"] > 0 and d["hostapi_name"] == hostapi_name
            ]
            self.output_devices = [
                d["name"]
                for d in devices
                if d["max_output_channels"] > 0 and d["hostapi_name"] == hostapi_name
            ]
            self.input_devices_indices = [
                d["index"] if "index" in d else d["name"]
                for d in devices
                if d["max_input_channels"] > 0 and d["hostapi_name"] == hostapi_name
            ]
            self.output_devices_indices = [
                d["index"] if "index" in d else d["name"]
                for d in devices
                if d["max_output_channels"] > 0 and d["hostapi_name"] == hostapi_name
            ]

        def set_devices(self, input_device, output_device):
            """设置输出设备"""
            sd.default.device[0] = self.input_devices_indices[
                self.input_devices.index(input_device)
            ]
            sd.default.device[1] = self.output_devices_indices[
                self.output_devices.index(output_device)
            ]
            printt(i18n("输入设备：%s:%s"), str(sd.default.device[0]), input_device)
            printt(i18n("输出设备：%s:%s"), str(sd.default.device[1]), output_device)

        def get_device_samplerate(self):
            return int(
                sd.query_devices(device=sd.default.device[0])["default_samplerate"]
            )

        def get_device_channels(self):
            max_input_channels = sd.query_devices(device=sd.default.device[0])[
                "max_input_channels"
            ]
            max_output_channels = sd.query_devices(device=sd.default.device[1])[
                "max_output_channels"
            ]
            return min(max_input_channels, max_output_channels, 2)

    try:    # 소리 처리가 다른 프로그램에 밀리지 않게 우선순위 높임
        import ctypes
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x80)
    except Exception:
        pass
    gui = GUI()
