<div align="center">

# mohwp-studio-win

**한글의 달인 Studio — Windows 전용 패치 및 설치 도구**

[![Original](https://img.shields.io/badge/Original-master--of--hwp-blue?style=for-the-badge&logo=github)](https://github.com/reallygood83/master-of-hwp)
[![Windows](https://img.shields.io/badge/Windows-✅-0078D4?style=for-the-badge&logo=windows&logoColor=white)](.)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg?style=for-the-badge)](LICENSE)

</div>

---

## 왜 이 저장소인가

[master-of-hwp](https://github.com/reallygood83/master-of-hwp)의 Studio GUI는 macOS/Linux에서 잘 작동하지만, **Windows 환경에서는 다음 문제들이 발생**합니다:

| 문제 | 원인 | 이 저장소의 해결 |
|------|------|-----------------|
| `UnicodeDecodeError` (cp949 vs UTF-8) | Windows 터미널이 cp949 인코딩 사용 | `subprocess.run`에 `errors="replace"` 추가 |
| Claude Code CLI 실행 실패 | `shlex.join()`이 POSIX 따옴표 사용 | `subprocess.list2cmdline()` (Windows 호환)으로 교체 |
| AI "Understood" 응답만 반복 | 시스템+유저 이중 프롬프트 구조 | 단일 직접 프롬프트로 통합 |
| 마크다운 출력 문제 | HWP 에디터에 #, **, \| 등 삽입 | HWP 전용 서식 규칙 프롬프트 추가 |
| `mohwp` 명령어 PATH 미등록 | pip user install 시 Scripts 미등록 | 자동 PATH 설정 + .bat 실행 파일 |

---

## 30초 설치

### 방법 1: 자동 설치 (권장)

```powershell
# PowerShell (관리자 권한 추천)
git clone https://github.com/reallygood83/mohwp-studio-win.git
cd mohwp-studio-win
powershell -ExecutionPolicy Bypass -File install.ps1
```

설치 완료 후 바탕화면의 **`mohwp_studio.bat`** 를 더블클릭하면 Studio가 실행됩니다.

### 방법 2: 수동 설치

```powershell
# 1. 기본 패키지 설치
pip install master-of-hwp-studio
npm install -g @anthropic-ai/claude-code

# 2. Windows 패치 적용
# patches/ 폴더의 파일들을 site-packages에 덮어쓰기
```

---

## 패치 파일 목록

```
patches/
├── master_of_hwp/
│   └── ai/
│       └── providers.py    # subprocess 인코딩 + CLI 실행 수정
└── master_of_hwp_studio/
    └── server.py           # 프롬프트 + HWP 서식 규칙 수정
```

### providers.py 주요 변경

1. **`errors="replace"` 추가** — 모든 `subprocess.run(text=True)` 호출에 적용하여 cp949 디코딩 오류 방지
2. **`subprocess.list2cmdline()` 사용** — Windows에서 `.cmd/.bat` 스크립트 실행 시 POSIX `shlex.join()` 대신 Windows 호환 명령어 생성

### server.py 주요 변경

1. **단일 프롬프트 구조** — `system_prompt`를 제거하고 `user_prompt`에 모든 지시를 통합하여 Claude Code CLI `-p` 모드 호환
2. **HWP 서식 규칙** — 마크다운(#, **, |, --- 등) 대신 한글 문서 호환 서식(【】, ◎, · 등) 사용 지시
3. **빈 문서 모드 개선** — 원문이 없는 새 문서 생성 시 직접적인 작성 프롬프트 사용

---

## 사전 요구사항

- **Windows 10/11**
- **Python 3.11+** — [python.org](https://www.python.org/downloads/) (설치 시 "Add to PATH" 체크)
- **Node.js LTS** — [nodejs.org](https://nodejs.org/) (Claude Code CLI용)
- **Git** — [git-scm.com](https://git-scm.com/)

---

## AI 제공자 설정

### Claude Code CLI (권장 — 구독 그대로 사용)

```powershell
claude login   # 브라우저에서 Anthropic 계정 로그인
```

### API 키 방식

```powershell
setx ANTHROPIC_API_KEY "sk-ant-..."
# 또는
setx OPENAI_API_KEY "sk-..."
```

---

## 알려진 제한사항

- **"대치 실패: char_offset 범위 초과"** — rhwp WASM 엔진 한계. 빈 문단에 긴 텍스트 대치 시 발생. **"+ 커서 삽입"** 버튼 사용 권장.
- **Pretendard 폰트 404** — rhwp 에디터 번들에 웹폰트 누락. 기능에 영향 없음 (시스템 폰트 사용).

---

## 원본 프로젝트

이 저장소는 [reallygood83/master-of-hwp](https://github.com/reallygood83/master-of-hwp)의 Windows 호환 패치입니다. 원본 프로젝트에 ⭐ 부탁드립니다.

---

## 라이선스

MIT — 원본 프로젝트와 동일
