# RVC 실시간 목소리 (방송용)

RVC 실시간 변환 화면(realtime_gui)을 방송용으로 고친 판입니다.
이 저장소에는 **바꾼 파일만** 있습니다. RVC 본체·파이썬 런타임·목소리 모델은 들어 있지 않습니다.

## 쓰는 법
RVC 실시간 패키지(RVC20260718Nvidia50x0 등) 폴더에 아래 파일을 같은 자리로 덮어씁니다.

| 파일 | 하는 일 |
|---|---|
| `realtime_gui.py` | 변환 화면(노브·끊김 표시·맑게·가볍게) |
| `infer/rtrvc.py` | 변환 엔진(인덱스 섞기 고침) |
| `tools/voice_clean.py` | 소음 문·입소리·치찰음·맑게 |
| `start.py` | 처음 켤 때 기본 장치·모델로 자동 설정하고 창 없이 띄움 |
| `launcher/launcher.cs` | 검은 창 없는 실행 파일(`RVC 실시간 목소리.exe`) 소스 |

실행 파일 만들기(Windows 기본 .NET Framework):
`C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe /target:winexe /out:"RVC 실시간 목소리.exe" launcher\launcher.cs`

바뀐 이력은 [Releases](../../releases)에 버전별로 있습니다.
