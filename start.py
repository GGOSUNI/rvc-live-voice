# -*- coding: utf-8 -*-
"""RVC 실시간 목소리 실행기.
처음 켤 때(설정 파일이 없을 때) 윈도우 기본 마이크·기본 출력 장치와 models 폴더의 목소리 모델로 설정을 채운 뒤
realtime_gui.py 를 콘솔 창 없이 띄운다. 설정이 이미 있으면 그대로 띄운다."""
import glob
import json
import os
import subprocess
import sys

APP = os.path.dirname(os.path.abspath(__file__))
CFG = os.path.join(APP, "configs", "config.json")
RUNTIME = os.path.join(APP, "runtime")


def first(pattern):
    found = sorted(glob.glob(os.path.join(APP, "models", "**", pattern), recursive=True))
    return found[0] if found else ""


def write_default():
    import sounddevice as sd
    api = "Windows DirectSound"
    names = [h["name"] for h in sd.query_hostapis()]
    if api not in names:
        api = names[0]
    hid = names.index(api)
    devs = [d for d in sd.query_devices() if d["hostapi"] == hid]
    ins = [d["name"] for d in devs if d["max_input_channels"] > 0]
    outs = [d["name"] for d in devs if d["max_output_channels"] > 0]
    pth = first("*.pth")
    idx = first("*.index")
    pitch, index_rate = 8, 0.4
    params = os.path.join(os.path.dirname(pth), "params.json") if pth else ""
    if params and os.path.exists(params):
        try:
            p = json.load(open(params, encoding="utf-8"))
            pitch = int(p.get("defaultTune", pitch))
            index_rate = float(p.get("defaultIndexRatio", index_rate))
        except Exception:
            pass
    cfg = {
        "pth_path": pth, "index_path": idx,
        "sg_hostapi": api, "sg_wasapi_exclusive": False,
        # 첫 장치 = 주 사운드 캡처/주 사운드 드라이버(윈도우 기본 장치를 따라감)
        "sg_input_device": ins[0] if ins else "", "sg_output_device": outs[0] if outs else "",
        "sr_type": "sr_model", "pitch": pitch, "formant": 0.0, "rms_mix_rate": 0.0,
        "index_rate": index_rate, "block_time": 0.25, "crossfade_length": 0.05,
        "extra_time": 2.5, "f0method": "rmvpe",
        # 노이즈 게이트·입소리·치찰음
        "gate_on": True, "gate_open_db": -50, "gate_hyst": 6, "gate_hold": 200,
        "gate_release": 120, "gate_floor": -60, "mouth_amount": 40, "deess_amount": 50,
        "bright": 3.0, "out_latency": 120, "I_noise_reduce": False, "O_noise_reduce": False,
    }
    os.makedirs(os.path.dirname(CFG), exist_ok=True)
    with open(CFG, "w", encoding="utf8") as f:
        json.dump(cfg, f, ensure_ascii=False)


if __name__ == "__main__":
    if any(ord(c) > 127 for c in APP):
        import ctypes
        ctypes.windll.user32.MessageBoxW(
            0, "폴더 경로에 한글 등 영어가 아닌 글자가 있으면 RVC 가 모델을 못 읽습니다.\n"
               "영어로만 된 곳(예: C:\\RVCLive)에 압축을 풀어 주세요.\n\n지금 위치: " + APP,
            "RVC 실시간 목소리", 0x10)
        sys.exit(1)
    if not os.path.exists(CFG):
        try:
            write_default()
        except Exception:
            pass
    os.makedirs(os.path.join(APP, "assets", "weights"), exist_ok=True)
    env = dict(os.environ)
    env["PATH"] = RUNTIME + os.pathsep + env.get("PATH", "")
    os.makedirs(os.path.join(APP, "logs"), exist_ok=True)
    log = open(os.path.join(APP, "logs", "realtime_gui.log"), "a", encoding="utf-8")
    subprocess.Popen([os.path.join(RUNTIME, "pythonw.exe"), "-I", "realtime_gui.py"], cwd=APP, env=env,
                     stdout=log, stderr=log, creationflags=0x08000000)
