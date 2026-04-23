# 중첩 표가 한글 정식 프로그램에서 이탈하는 문제 — 원인과 수정

**작성일**: 2026-04-23
**관련 컴포넌트**: `master_of_hwp_studio/hwp5_postprocess.py` (신규), `master_of_hwp_studio/server.py` (save 훅)

## 증상

Studio의 AI 편집 기능으로 기존 표의 셀 안에 새 표(중첩 표)를 삽입한 뒤 `.hwp`로 저장 → 한글(HWP) 정식 프로그램에서 열면, **안쪽 표가 바깥 셀을 뚫고 나와 별도 표로 렌더링**됩니다. rhwp 웹 에디터 자체에서는 정상으로 보입니다.

## 원인 — 확정

HWP5 바이너리에서 컨트롤 객체의 앵커 속성을 결정하는 **`HWPTAG_CTRL_HEADER`의 `flags` UINT32 필드 bit 0 (`inline` / "글자처럼 취급")** 이 0으로 저장되기 때문입니다.

### 실측 데이터

사용자가 생성한 샘플(`새 문서.hwp`, 14336 bytes)의 `BodyText/Section0` 스트림을 디컴프레스해서 레코드 단위로 덤프한 결과:

| 위치 | 레벨 | 종류 | chid | flags |
|------|------|------|------|-------|
| @713  | L1 | CTRL_HEADER (외부 표) | `tbl ` | `0x082a2210` |
| @1367 | L3 | CTRL_HEADER (중첩 표) | `tbl ` | `0x082a2210` |

`flags = 0x082a2210`을 [pyhwp `CommonControlFlags`](https://github.com/mete0r/pyhwp/blob/master/pyhwp/hwp5/binmodel/controls/common_controls.py) 레이아웃으로 해석하면:

- **bit 0 `inline` = 0** ← 문제의 플래그, "글자처럼 취급" 꺼짐
- bit 2 `affect_line_spacing` = 0
- bit 3-4 `vrelto` = 2 (PARAGRAPH)
- bit 5-7 `valign` = 0 (TOP)
- bit 8-9 `hrelto` = 2 (COLUMN)
- bit 10-12 `halign` = 0 (LEFT)
- **bit 13 `restrict_in_page` = 1** ← "쪽 영역 안으로 제한" 이미 켜져 있음
- bit 14 `overlap_others` = 0

처음 추측한 `restrict_in_page`는 이미 true입니다. 실제 이탈 원인은 `inline=0` — 한글 정식에서 floating 앵커 객체를 셀 경계를 넘어 재배치하기 때문입니다.

## 수정 — 구현

`patches/master_of_hwp_studio/hwp5_postprocess.py` 신규 모듈 (`fix_table_flags`):

- 저장된 HWP5 바이트를 받아 OLE 컴파운드 컨테이너에서 `BodyText/SectionN` 스트림을 각각 열고
- zlib(`wbits=-15`)로 디컴프레스 후 레코드를 순회하며
- `HWPTAG_CTRL_HEADER (0x47)` 이고 `chid=='tbl '`인 엔트리의 `flags`에:
  - **모든 표**: `flags |= (1 << 13)` — bit 13 `restrict_in_page` ("쪽 영역 안으로 제한")
  - **중첩 표** (record level > 1, 셀 내부): `flags |= (1 << 0)` 추가 — bit 0 `inline` ("글자처럼 취급")
- 수정된 스트림을 **정확히 원본과 같은 바이트 수**로 재압축해 `olefile.write_stream`으로 되씀

두 비트를 모두 기본값으로 적용하는 이유:

| 케이스 | 원래 문제 | 적용 비트 |
|--------|-----------|-----------|
| 본문 표 | rhwp가 종종 `restrict_in_page=0`으로 생성 → 한글에서 페이지 경계를 넘나드는 이상 배치 가능 | bit 13 |
| 중첩 표 | `inline=0` 이면 셀 밖으로 이탈 (bit 13만으로는 부족, 실측 확인) | bit 13 + bit 0 |

`server.py`의 `_handle_save`에서 파일 확장자가 `.hwp`일 때만 호출합니다 (`.hwpx`, 기타 포맷은 건드리지 않음).

### 왜 크기 맞춤이 필요한가 / 어떻게 해결했는가

olefile 0.47의 `write_stream`은 기존 스트림을 **완전히 같은 크기의 바이트열**로만 교체할 수 있습니다. 비트 플립이라 디컴프레스된 길이는 동일하지만 재압축 길이는 zlib 파라미터에 따라 ±바이트가 튑니다. 따라서:

1. **Round 1**: `(level × strategy × memLevel)` 모든 조합(10×5×9=450종)을 `Z_FINISH`로 시도해서 정확히 target 크기가 나오는 조합 탐색
2. **Round 2**: 그래도 안 되면 `Z_SYNC_FLUSH` 베이스 + `(target - base_len)`이 5의 배수일 때 empty-stored 블록 패딩 + final-stored 블록으로 정확 크기 달성
3. **최종**: 어느 조합도 맞지 않으면 `None` 반환 → 원본 바이트 보존 (파일 손상 방지)

샘플 파일(560 byte 섹션)에서는 Round 1 `level=7 strategy=DEFAULT memLevel={4,5,9}` 조합이 정확히 일치했습니다.

### 안전망

`fix_nested_tables_inline()`은 모든 예외를 삼켜 원본 바이트를 반환합니다. 잘못된 OLE 파일, 파싱 실패, 재압축 불가 등 모든 실패 경로에서 파일은 불변.

## 부수 발견 — upstream 버그

`master_of_hwp/adapters/hwp5_reader.py` 17행:

```python
_TABLE_TAG_ID = 0x5B
```

실제 `HWPTAG_TABLE = HWPTAG_BEGIN + 61 = 0x4D`. `0x5B`은 존재하지 않는 태그입니다 (HWPTAG_BEGIN+75은 `FORM_OBJECT`, HWPTAG_BEGIN+91은 정의 없음). 이 저장소는 Windows 호환 패치 전용이고 reader 코드는 직접 건드리지 않으므로 본 패치에서는 손대지 않았습니다. 업스트림 이슈를 남기는 것이 적절합니다.

## 왼쪽 UI에서 중첩 표 속성 확인 불가 이슈

여전히 별개 문제입니다. rhwp iframe의 RPC 표면이 `setObjectProperties` / `getObjectProperties`를 외부로 노출하지 않아, Studio의 왼쪽 패널에서 중첩 표의 속성 패널을 띄울 방법이 없습니다. 이 항목은 rhwp WASM 쪽 개선(업스트림)이 필요해 본 패치의 범위를 벗어납니다.

## 검증 방법

1. Studio 재시작 (`mohwp studio`) — 현재 실행 중인 인스턴스는 이미 패치 적용
2. AI로 기존 표의 셀 안에 새 표 삽입 → 저장
3. 저장된 파일을 한글 정식에서 열고, 중첩 표가 바깥 셀 안에 머무는지 확인
4. 바로 확인용으로 기존 샘플을 변환한 파일이 이미 있음:
   `C:\Users\starhunter\Downloads\새 문서.fixed.hwp`
