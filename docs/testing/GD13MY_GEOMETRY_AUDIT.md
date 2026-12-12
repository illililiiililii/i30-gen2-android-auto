# .061 저장소 배치와 FAT 불일치 원인

2026-12-12, renew-27 / 63987c7. 원본 ARM 함수의 분리 실행, 보존된 저널과 직렬 로그, PC 대조 이미지의 오프라인 시험이다. 아래 섹터 번호는 MMC의 오프셋 131070을 제외한 장치 상대 LBA다.

## P0. 정상 설치의 FAT0 일부가 갱신되지 않았다

기존 벤치에서 파일 125개 일치와 설치기 완료를 확인했어도 파일시스템은 정상으로 승인할 수 없다. **PC 합성 볼륨의 첫 FAT 일부가 moviDisk 쓰기 검사와 겹친다.** 정상 TFAT 커밋 지연으로 설명할 수 없는 손상이다. 실기에서 같은 배치를 사용한다는 근거는 없다.

1. 순정 APP을 넣은 PC용 stock-diska.img와 적용본의 BPB는 FAT32, 512B/섹터, 클러스터 1섹터, 예약 32섹터, FAT 2개 각각 4065섹터, 확장 플래그 0이다. 미러링이 활성화돼 있으며 하나만 갱신하도록 지정한 비활성 FAT는 없다. 응급 복구 때의 TFAT16과 구분한다.
2. MBR 시작 2048에서 FAT0은 2080, FAT1은 6145다. 4바이트 엔트리는 섹터당 128개다. 258304 ÷ 128 = 2018이므로 258304–260351번은 FAT0의 4098–4113, FAT1의 8163–8178에 정확히 대응한다.
3. 원래 이 2048개는 /Application/NAVI/nfdNaviGui_lit.gcf의 파일 체인이었다. 파일 크기는 48440320B에서 49280201B로 바뀌었고, 적용 후 파일과 디렉터리의 체인을 순회하면 해당 범위의 소유자는 0개다. FAT1은 2048개를 해제했다. FAT0은 모든 항목에 이전 다음 클러스터 번호가 남아 1MiB가 소유자 없이 할당돼 있다.
4. apply/oem.serial.log는 4098–4113에서 각각 단일 섹터 기록 오류 0x800003ec를 두 번씩 기록했다. 32건 모두 복구 매체 판독 이후 게스트 드라이버 단계에서 발생했다. ARM 검사에서 같은 결정을 재현했다. MMC의 시작·완료는 11863/11863이다. 이 하위 계층 카운터만 보면 드라이버가 상위에서 이미 거부한 요청이 빠진다.
5. apply/progress.jsonl의 4914654틱에는 양쪽 모두 2048개 할당 상태였다. 5417720틱부터 마지막 6775417틱까지 2048/0이다. 마커 삭제 성공은 6747853틱이며 해당 구간의 불일치가 이후에도 남았다. 6995432틱의 설치기 성공 반환 뒤 보존된 저널에서도 같았다. cold-candidate/report.json은 갱신 저널 343192개 섹터를 입력받고 DiskA 기록은 0건이었다. 그 콜드 부팅에서 디스크에 동기화됐다는 증거는 없다.

### 기존 복원 시험의 PC 부작용

| 보존 자료 | FAT0 해당 16섹터 기록 | FAT1 대응 16섹터 기록 | 결과 |
|---|---:|---:|---|
| fresh-prepare/writes.bin | 0 | 0 | 기존 할당 유지 |
| apply/writes.bin.gz | 0 | 16 | 불일치 2048개 |
| rollback-marker.bin | 0 | 16 | FAT1이 이전 FAT0과 일치, 양쪽에 미소유 2048개 |
| rollback-apply/writes.bin.gz | 0 | 0 | 순정 파일 내용 확인과 별개로 미소유 2048개 잔존 |

기존 Ops/run-renew27-oem.py가 PyFatBytesIOFS로 install.a를 만드는 동안 원래 20개 마커 저널 섹터 중 16개는 FAT1을 오래된 FAT0 바이트로 되돌렸다. 공식 복원 실행 전에 PC에서 이미 테이블을 같게 만든 것이다. 이 부작용을 복구 방법으로 사용하지 않는다. 원래 두 구간의 SHA-256은 `539594dacbc449c0ea0dd8ed756b19b427d5f8c1d696c2f5c4f6a5ef4db419f4`다. 적용 직후 FAT1의 8192B 영 영역은 `9f1dcbc35c350d6027f98be0f5c8b43b42ca52b7604459c0c42be3aa88913d47`이고, 마커를 재생하면 첫 해시가 된다. 두 압축 저널은 풀린 바이트의 저장된 SHA-256을 각각 확인했다. 준비와 적용 저널 재생본 전체 SHA-256이 installed.img의 `5569ef102cdcb7208742dc8ede52750691b7e773c122e5614145bc11e965e0b4`와 일치했다.

ReadOnlyHsMmc는 쓰기 요청 전체를 모두 받은 뒤 섹터별 최신 값을 overlay에 반영하며 읽을 때 overlay, initial_sectors, 원본 순으로 우선한다. 정렬 저장한 저널은 동일 섹터의 중간 쓰기와 물리 쓰기 순서를 보존하지 않는다. 정전 시 카드 캐시, 불완전한 물리 섹터와 내구성을 검증할 수 없다.

### 검사 코드의 변경

- gd13my_mmio.py의 UART가 직렬 출력 보관 한도를 넘어도 완전한 DoDiskWrite 오류 줄을 센다. verify_gd13my_oem_media.py는 그 카운터와 기존 보고서의 직렬 오류를 설치 단계 실패에 반영한다. 이전 보고서에서 잘린 부분은 복원할 수 없다. 기존 apply는 실패로 정정되며 rollback-apply 단독의 설치기 완료 조건은 여전히 성립한다.
- audit_gd13my_oem_app.py는 미러링 전제와 용량, FAT 전체 일치, 체인별 소유권 및 할당 누락을 검사한다. 불일치는 디렉터리 탐색 전에 거부한다. --diagnose도 오류 시 종료 코드 1을 내며 사본을 강제로 동기화하지 않는다. 마커만 더한 사본과 복원까지 적용한 사본 모두 미소유 2048개로 거부됐다.
- test_gd13my_oem_media.py 17개와 test_gd13my_peripherals.py 51개가 통과했다. 후자는 기존 검증된 gd13my-block-clock.dll을 지정해 네이티브 MMC FIFO 시험도 포함했다.

## 순정 ARM 배치 계산

커널 SHA-256 `272b17f49f8c3dd9854755b25a7e6f0173bffb9b53798126c1ecb3f025f7c91e`. mspart.dll은 ROM 모듈 주소 0xc0340000 기준 RVA 0x1000에서 ARM 코드가 시작한다. 코드 섹션 해시와 재배치 주소를 고정했다. Capstone과 GNU arm-none-eabi-objdump의 명령 및 Unicorn 반환값을 대조했다. 추출한 moviDisk.dll은 PE 기준 주소 0x10000000이고 SHA-256은 `36b3f76a8b92e37404e77a598f9821ed5461e002ca40d829b672878dec9eed38`이다.

probe_gd13my_geometry.py가 mspart.dll의 RVA 0x2e44 함수 시작부터 LR 반환까지 실행한다. 타입 0, 합성 저장소 구조체와 DiskA 제거 후 남은 주 파티션 두 개를 공급한다. 메모리 MBR 읽기, 버퍼 해제, 오류 전달, 정수 나눗셈과 나머지 연산만 모의한다. 21개 분리 실행에서 확인한 일부 결과는 다음과 같다.

| 조건 | 요청 | 결과 |
|---|---:|---|
| 기본 1헤드, 1섹터/트랙, 다음 시작 526336 | 524288부터 524284까지 | 시작 1, 길이 524287부터 524283까지, EBR 없음 |
| 같은 조건, SkipSector1 비트 추가 | 524288 | 시작 1, 길이 524287 |
| 다음 시작과 같은 요청 | 526336 | 시작 1, 길이 526335 |
| 다음 시작 초과 | 526337 | 실패, 오류 112 |
| 1섹터 요청 | 1 | 내부 함수 성공, 길이 0. 실제 파티션 생성 가능성을 뜻하지 않는다 |
| 남은 항목이 없는 모의 저장소 | 524288 | 시작 1, 길이 524288. 실제로 다른 파티션을 삭제할 수 없다 |
| 16헤드, 63섹터/트랙, 시작 CHS 헤드 254 유지 | 500000 | 시작 63, 길이 499968. 정렬 비트가 추가되면 500913 |

0x2e80에서 시작 후보가 0이고 남은 파티션이 있어 0x318c에서 MBR 재평가로 들어간다. 0x344c의 첫 남은 항목 CHS 실린더 하위 바이트가 1보다 크고 헤드 수가 1인 경우 0x34c4가 시작을 1로 정한다. 0x34c8–34cc가 64비트 요청에서 그 값을 뺀다. 앞 빈 공간이 충분하면 0x34f0–34f8에서 차감값을 채택하고 0x3694–3698에서 길이를 반환한다. 다음 시도는 이미 줄어든 길이를 전달한다. 여러 헤드의 실험은 한 변수씩 바꾼 분기 시험이며 실제 저장소 형상은 미확인이다.

moviDisk RVA 0x119f0의 단일 요청 시작 검사 뒤 0x11a60과 0x11ad0의 두 검사가 이어진다. 예전 분리 시험은 첫 검사 뒤 바로 정지했다. 이제 세 검사가 끝나는 0x11b40까지 실행하며 디스크 I/O는 하지 않는다. 0으로 채운 512바이트 버퍼로 4098–4113, 528386–528401, 839682–839745 전체에서 0x800003ec를 재현하고 각 범위의 양옆은 검사 통과를 확인했다. 이는 쓰기 검사 결과다. 모든 읽기 권한이나 이후 장치 성공을 보장하지 않는다. 기존 [TFAT16 데이터 충돌](GD13MY_ASTRA_DISK.md)은 클러스터 238과 239가 같은 첫 구간에 겹치는 별도 위험이다.

ROM exfat.dll의 내보내기 테이블에서 FSD_MountDisk 0x21dc → 0x5840, FSD_UnmountDisk 0x2210 → 0x4d68, FSD_FlushFileBuffers 0x2aac → 0x8284, FSD_Notify 0x3450의 비트 2 경로 → 0x89e0을 확인했다. Flush는 쓰기 권한을 검사하고 내부 반환 오류를 전달한다. Notify 경로는 0x94의 수만큼 캐시 후보 객체를 순회한다. 해당 설치 요청마다 이 함수들이 호출됐는지와 실제 TFAT 커밋 순서는 이 정적 증거로 알 수 없다. 일반 FAT32에서 확인한 오류를 TFAT16의 전원 차단 복구 보증으로 확장하지 않는다.

## PC 전용 대조군

모델의 실제 저장소를 모르는 상태에서 실기에 사용할 배치를 정하지 않았다. 합성 PC 대조군은 같은 2048–526335 경계, 같은 1섹터 클러스터를 유지한다. 실험 입력으로 예약 3072섹터를 지정했다. k.fatutil.dll의 별도 메타데이터 계산은 시작 인자 0에서 FAT당 4608섹터, 총 메타데이터 12288섹터를 반환했다. 실제 시작 2048이 적용된 전체 포맷터의 선택을 입증하지 않는다.

새 .img에서 FAT0과 FAT1은 각각 별도로 원본 내용을 유지해 5120과 9728로 옮겼다. 데이터의 클러스터 번호를 보존하고 잘리는 꼬리의 비할당·영 데이터 여부를 검사했다. 4098–4113은 FAT와 데이터가 사용하지 않는 예약 공간에 남기고 기존 바이트를 대조했다. 두 FSInfo의 예전 여유 공간 힌트는 미상으로 설정했다. 원본과 MBR은 변경하지 않았다. ARM exfat.dll의 RVA 0x3a30 판별은 정상 BPB를 수락하고 서명 없는 대조군을 거부했다. 오프라인에서 공식 119개, 양쪽 FAT, 소유 클러스터 322418개를 확인했다. PC 대조군 SHA-256은 `a975ae598b23b0d9071b303fe5c323e4fc13816d4a08597c63badb1cfc1aa197`이다. 이 결과는 신규 설치·복구 실행이나 실기 배포 승인이 아니다.

새 대조군은 기존 섹터 저널과 호환되지 않는다. 신규 WinCE 시험은 준비부터 시작하고 같은 배치의 새 저널만 사용한다. 로컬 geometry/control.ps1은 단일 WinCE 세션을 위한 별도 실행 스크립트다. 공식 일반 복원 경로는 포맷 없는 적용이 가능하지만 재생 마커를 이용하면 독립적인 복원 준비·승인은 여전히 미검증이다. 재생성 감소를 해결하지 못했으므로 5회 전체 복구를 달성하지 않았다. 드라이버와 요청 길이는 건드리지 않았다.

### 재현

```powershell
$env:PYTHONPATH='tools;src'
$env:GD13MY_CLOCK_DLL='D:/gd13my-h264-neon/build/gd13my-block-clock.dll'
$py="$env:LOCALAPPDATA/i30-phase2-venv/Scripts/python.exe"
$rom='D:/gd13my-h264-neon/firmware/extracted/GD13MY/BSP/0002dfc7_kernel'
$m='D:/gd13my-h264-neon/build/recovery/media'
$w='../Workspace/work/renew-27-oem-native'
$a='C:/Users/Admin/astra27'
& $py tools/probe_gd13my_geometry.py $rom
# 새 PC 대조군이 필요할 때만 비어 있는 출력 경로를 사용한다.
& $py tools/probe_gd13my_geometry.py $rom --stock "$m/stock-diska.img" --control "$a/geometry/second-control.img"
& $py tools/audit_gd13my_oem_app.py "$m/gd13my-media-v2.img" "$a/geometry/stock-guarded.img" D:/i30_2013/GD13MY
# 다음 두 명령은 각각 FAT 불일치와 미소유 할당으로 실패해야 한다.
& $py tools/audit_gd13my_oem_app.py "$m/gd13my-media-v2.img" "$a/installed.img" ../Workspace/work/renew-27-oem-preflight/USB/GD13MY --diagnose
& $py tools/audit_gd13my_oem_app.py "$m/gd13my-media-v2.img" "$a/installed.img" D:/i30_2013/GD13MY --journal "$w/rollback-marker.bin" --journal "$a/rollback-apply"
& $py -m unittest discover -s tests -p test_gd13my_oem_media.py
& $py -m unittest discover -s tests -p test_gd13my_peripherals.py
```
