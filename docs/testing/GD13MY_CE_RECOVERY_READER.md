# GD13MY .061 비상 매체 네이티브 검사기

## 판정과 적용 범위

독립 진단 실험이며 설치 승인은 **HOLD**다. ARM 실행 파일을 APP이나 복구 패키지에 넣지 않았다. 순정 AutoStartUp, AVNRecovery, install.exe, 인증·서명 검사와 수동 진입 경로를 변경하지 않았다. 이 검사기가 순정 설치기보다 먼저 실행된다는 보장이 없다. 순정 강제 진입 자체에는 이 검사기의 보호가 적용되지 않는다.

[검사기](../../src/ce/experiments/ce_recovery_reader.c)는 시작할 때 `\DiskA\Model.bin` 첫 줄에서 `GD13MY.KOR.SOP.00.061`과 CRLF를 요구한다. 이는 독립적인 HW 식별이 아니다. DiskA가 비었거나 모델 파일을 잃었으면 거부한다. 이 파일과 독립된 신뢰 가능한 모델·버전 공급원, 승인된 독립 실행 경로, 실제 화면 응답 판정, 전원 차단 내구성이 있는 재시도 정책이 더 필요하다.

## 신뢰 경계와 자원

- [빌드 도구](../../tools/build_ce_recovery_reader.py)는 `independent_recovery` 매니페스트 SHA-256 `a20699142efc22b8765c793bcd1ed49ee49bccbfa5ea7e5824705e0319fa7fcc`를 고정한다. 해당 파일과 대조한 버전 목록, 두 install.crc, install.md5, APP 헤더와 순정 압축 파일을 이용해 검증 상수를 생성한다. 매체의 경로 문자열을 동적으로 해석하지 않는다.
- WinCE에서 `\DiskB` 파일 목록을 전후 두 번 확인한다. TFAT16.EXE를 포함한 57개 파일 모두 필수이며 실행하지 않는다. TFAT16.EXE를 제외한 기존 56개 PC 시험 이미지는 거부한다. 시스템이 숨김 폴더를 추가해도 거부할 수 있다.
- 파일마다 GENERIC_READ, FILE_SHARE_READ, OPEN_EXISTING으로 열어 검사 종료까지 보유한다. 전체 크기·SHA-256, 버전 목록의 CRC32, 두 설치 목록의 32 MiB 블록 CRC32, 설치기 MD5를 비교한다. 두 목록 본문 CRC는 빌드 시 검사하고 실행 중에는 각 목록의 바이트 전체를 SHA-256으로 확인한다. OEM 전자서명의 별도 재검증은 수행하지 않는다.
- 순정 헤더와 페이로드 해시 일치 후 헤더 식별자·길이·119개 선언·MD5, 고정된 122개 zlib 스트림의 오프셋·입출력 크기·종료·MD5를 검사한다. 두 번째 읽기에서도 압축 페이로드 전체 SHA-256을 계산한다. 파일별 스트림 묶음은 빌드 시 순정 헤더에서 검증한다.
- ARM 고정 작업 공간은 109,808 B다. 입력 64 KiB, 출력 32 KiB, 헤더 10,192 B를 포함한다. zlib에는 스트림 하나씩 각 요청 64 KiB 이하만 허용한다. 임시 파일은 없다. 전체 CE 메모리 소비량, 파일 핸들 한도와 처리 시간은 실측이 필요하다.
- 57개 열린 핸들로 검사 중 일반 파일 변경을 제한해도 직접 섹터 변경, 매체 교체, 재마운트, 검사 종료 뒤 재읽기 실패가 가능하다. 설치기는 기존 경로로 파일을 다시 연다. 진단 종료 코드 0을 자동 설치 승인으로 사용하면 안 된다. OEM 기록 직전까지 동일 데이터가 보장되는 통합 설계가 필요하다.

## 재현

Windows x64 Visual Studio 개발자 PowerShell에서 실행한다. 출력은 존재하지 않는 새 디렉터리를 사용한다. 로컬 BearSSL 0.6, Ghidra 배포본에 포함된 zlib 1.3.1, ARM GNU 14.2, Unicorn 2.1.4를 사용했다.

```powershell
$i = (Get-Content ../Reports/renew-27-media-index.json | ConvertFrom-Json).independent_recovery
$common = @('--manifest', $i.manifest, '--tree', $i.tree,
    '--bearssl', "$env:LOCALAPPDATA/i30-gd13my/aare-build/bearssl-0.6",
    '--zlib', "$env:LOCALAPPDATA/i30-phase0-tools/ghidra_12.2_PUBLIC/Ghidra/Features/Decompiler/src/decompile/zlib")
python tools/build_ce_recovery_reader.py @common --gcc "$env:LOCALAPPDATA/i30-phase5-tools/arm-gnu-14.2/bin/arm-none-eabi-gcc.exe" --rom ../Tools/phase1-rom.json --output build/reader-arm2
python tests/ce_recovery_reader_arm.py build/reader-arm2/ce-reader.exe ../Tools/phase1-rom.json $i.tree --archive
python tools/build_ce_recovery_reader.py @common --host --output build/reader-host2
python tests/ce_recovery_reader_host.py build/reader-host2/host-reader.exe $i.tree
```

## 검증 기록

- `build/reader-arm2/ce-reader.exe`는 35,840 B, SHA-256 `969bafa5e8c0cbe953db70122f29089544f167e12ca87c2cd8c9f07ef94a8972`다. `abi.json`에서 CE 6.0 ARM PE, COREDLL 서수 14개를 ROM 자료와 대조했다. 링크 시 newlib의 memcmp, memset, memcpy에 wchar_t 폭 차이 경고가 있었다. 이 세 함수는 바이트 단위 호출이며 CE 경로는 16비트다.
- [ARM 시험](../../tests/ce_recovery_reader_arm.py)은 Unicorn에서 실제 PE를 실행하고 COREDLL을 대역으로 대체한다. 모델 파일 부재와 GD14MY는 코드 1, 필수 파일 누락은 2, 헤더 손상과 USB 읽기 오류는 4로 거부했다. `build/reader-arm2/faults.json`에 5건을 기록했다. 모든 CreateFileW 호출 인자를 검사하고 남은 핸들·할당이 없음을 확인했다. 쓰기·장치 제어·설치기 실행 API를 가져오지 않으며 대역에서 저장장치 쓰기 요청은 0건이다. 실제 파일시스템이나 MBR의 쓰기 추적 결과는 아니다.
- [Windows x64 시험](../../tests/ce_recovery_reader_host.py)은 동일한 검사 로직으로 로컬 트리 57개, 2,678,807,408 B를 모두 통과했다. 헤더 손상, 페이로드 손상, 필수 파일 열기 실패, 잘못된 읽기 핸들, GD14MY 모델, 두 번째 읽기 때 페이로드 변경은 차례대로 4, 4, 3, 4, 1, 5로 거부했다. 모델 입력은 시험 자료다. 실제 USB, CE 커널과 FAT 드라이버의 동작은 미검증이다.
- ARM 확장 시험 `build/reader-arm2/faults-archive.json`은 앞의 다섯 조건과 페이로드 손상, APP 전체 검사 후 install.exe 읽기 오류까지 7건을 거부했다. 마지막 조건은 순정 APP의 두 번째 SHA-256과 122개 스트림 압축 해제를 모두 통과한 뒤 다음 파일에서 실패하도록 했다. 이때 대역의 최대 동시 힙 요청량은 149,696 B, 할당·해제 각각 176회, 파일 열기·닫기 각각 58회였다. ARM에서 지도까지 57개 전체 정상 완료를 시험한 것은 아니다.
