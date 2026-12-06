# GD13MY .061 독립 복구와 선택형 가속 후보

**실기 HOLD.** 첫 실기 후보는 기존 GDI 125개다. 별도 NEON 후보의 사용 범위는 PC 벤치다. 순정 119개 파일 내용이 복원 이미지에 모두 있었지만, USB 분리 후 순정 로더가 오류 2로 시작에 실패했다.

## P0 · 순정 외부 복구

기존 순정 UI의 도움 없이 복구를 시작하도록 폐기용 DiskA에서 `Application/UComH_New.exe`를 제거했다. 기존 가상 복구 입력과 순정 AVNRecovery를 사용했다. 대조군인 공식 44파일 USB에서는 순정 설치기가 `/DiskB/install.ini`에서 멈췄다. 이번 사본에는 기존 공식 트리를 보존하고 GD13MY 디렉터리의 모델 파일 12개를 루트에도 배치했다. 순정 APP.hdr와 APP.spd.000을 그대로 사용했다. 루트·모델 INI와 CRC 및 루트 .ver의 재고 목록은 APP 단독 선택에 맞춰 검증했다. 이 배치는 벤치에서 통과한 조합이며, 12개 모두가 필수인지는 미확인이다.

INI는 섹션별 키·값 형식이다. `[app]`에 `install=1`, `format=0`, `backup=1`, `back01=/DiskA/model.bin`이 있다. bsp·acc·map·micom·bluetooth는 install=0이며 option의 partitioning도 0이다. 복구 로그는 `/emergency`, `mode: APP`, `source folder: /DiskB`, `recreate the partition`, `upgrade: completed... 00:02:29` 순서다. 일반 설치의 format 설정을 강제 복구 시의 파티션 보호 수단으로 사용할 수 없다.

| 저널 대조 | 관측 |
| --- | --- |
| 기존 APP 범위 | 324,711개 고유 섹터에 쓰기 |
| 기존 MAP / 설정 범위 | 각각 0개 |
| 기존 파티션 밖 | MBR을 포함한 2,048개 섹터 |
| 첫 파티션 시작 / 길이 / 유형 | 상대 LBA 2048 / 524288 / 0x0c에서 1 / 524287 / 0x06으로 변경 |
| 순정 내용 대조 | 관측한 Application 디렉터리 클러스터 6의 111개, Shared의 20194에서 7개, 클러스터 5의 Model.bin이 순정 APP와 길이·SHA-256 일치 |

완료 상태를 관측한 뒤 벤치를 종료하고 RAM 저널을 사본에 재생했다. 바뀐 MBR과 이전 APP 범위의 섹터를 하나의 전체 이미지로 합쳤다. BPB의 루트 클러스터 2에는 TFAT 보호 항목이 있었다. 일반 FAT 도구의 정상 루트 순회는 실패했다. 하위 클러스터를 직접 연 119개 내용 대조는 루트에서의 접근 가능성을 입증하지 않는다. 같은 전체 이미지로 USB와 강제 복구 입력 없이 새 WinCE를 부팅한 결과 `Not Exec \DiskA\Application\UComH_New.EXE(2)`를 기록했다. 실제 MICOM 리셋과 TFAT 쓰기 완료·재마운트는 재현되지 않았다. 재개 지점은 순정 재시작 직전의 TFAT 커밋과 다음 부팅의 DiskA 마운트 결과를 연결하는 것이다.

로컬 증거는 `build/accel-recovery-report.json`, `build/accel-recovery-trial/recovery.serial.log`, `contents.json`, `restored/boot/stock.serial.log`에 있다. 다음은 이미 재생한 사본의 읽기 전용 대조 명령이다.

```powershell
python tools/audit_gd13my_recovery_clusters.py build/accel-recovery-trial/restored/merged.img D:/i30_2013/GD13MY 6 20194 5
```

## P1 · CE 배포 바이너리의 NEON

기존 CE 빌드에 `--neon-bgra --h264-neon-chroma` 두 옵션을 명시해 순정 창, 오디오, 기존 상호 TLS가 있는 조합을 빌드했다. 기본 빌드는 스칼라다. 두 DLL의 ABI 목록과 SHA-256을 맞춘 뒤, 최종 링크된 ARM 코드를 Cortex-A8 Unicorn에서 호출했다. 8×2, 24×6, 320×240, 800×480의 모든 BGRA 바이트가 스칼라와 일치했다. 두 색차 평면을 3개 크기·스트라이드와 64개 보간 위상으로 검사한 192건이 정수 기준식과 일치했다. 입력 보존, 출력 경계 및 미사용 행도 검사했다.

| BGRA 크기 | 스칼라 ARM 명령 | NEON ARM 명령 |
| --- | ---: | ---: |
| 320×240 | 3,457,461 | 646,348 |
| 800×480 | 17,282,901 | 3,222,268 |

800×480의 변환 커널에서 실행 명령 수가 81.4% 감소했다. 실기 프레임 시간에는 디코드, 메모리 대역폭, WinCE 표시와 스케줄링이 포함된다. 출력 폭이 8의 배수가 아니면 기존 BGRA 함수를 사용한다.

```powershell
python tools/verify_gd13my_linked_neon.py build/accel-handoff build/accel-handoff-neon-bgra-bench-neon-chroma-bench
```

## P2 · 후방카메라와 DirectDraw

기존 코드는 포커스 반환 메시지를 보내기 전에 UI 스레드의 동기식 오버레이 해제 응답을 최대 100 ms 기다렸다. 이제 먼저 휴대폰에 포커스 반환을 보내고 성공·실패 양쪽에서 오버레이 해제를 시도한다. 순정 창 소유자의 독립적인 숨김 경로를 유지하며, 입력을 기다리는 동안 영상 포커스 검사도 오디오·센서 빌드 옵션과 독립적으로 실행한다. ARM 회귀 시험은 UI 해제 타임아웃 및 포커스 송신 성공·실패에서 호출 순서와 상태를 검사했다.

64 MHz DirectDraw의 과거 10 게스트 초 타임아웃은 원본 대조 재시험에서도 매번 발생하지 않았다. 같은 클록에서 이번 원본 대조군 49.1 ms, 순서 수정 스칼라 28.7 ms, 순서 수정 NEON 34.8 ms에 후진 포커스 응답을 관측했다. 세 실행 모두 14 ACK, 후진 중 터치 억제, 포커스 복귀 및 순정 UI 복원까지 확인했다. 수치는 게스트 32768 Hz 타이머로 측정한 각 1회 관측값이다. 100 ms 대기 하나로 과거 10초 타임아웃 전체를 설명할 근거는 없다. DirectDraw는 선택형으로 유지한다.

## P3 · DSP 완료와 소프트웨어 경로

순정 DMB/bridge 분석에서 요청 응답, 입력 반환, EDMA 완료와 ARM에서 읽을 수 있는 시점은 각각 다른 증거가 필요하다. bridge의 대기 타임아웃과 재시작 성공만으로 이전 전송 종료를 확인할 수 없다. 실험용 프레임 계약은 입력 반환과 입력 DMA 종료를 모두 확인해야 입력을 재사용한다. 출력 DMA 종료 및 픽셀 완료 후 CPU 가시성을 받아야 표시하며, 출력 없는 프레임도 두 DMA 종료 전에 반환하지 않는다. 격리한 요청은 같은 요청 번호와 양방향 DMA 종료 근거가 필요하다. 이 신호들은 공급자가 입증해야 한다.

WinCE ARM 시험에서 조기 재사용·표시, 이전 요청의 완료, 한쪽만 종료된 격리 해제를 거절했고 DirectDraw 실패 시 GDI에 표시했다. 순정 DMB, bridge 및 kernel ARM 시험 결과는 `build/accel-dsp-lease-stock/report.json`에 있다. 독립 DSP 공급자는 아직 실기에서 EDMA 및 DPB 접근 종료, 캐시 별칭과 마지막 참조 반환을 관측하지 못했다. 실제 후보는 첫 프레임부터 h264bsd로 디코딩한다. DSP 동작 중 소프트웨어 디코더로 전환하는 경로는 검증 범위 밖이다.

## P4 · 후보 식별과 판정

| 용도 | 저장소 기준 로컬 경로 | 확인한 내용 |
| --- | --- | --- |
| 기존 GDI 기준 | `build/oem-first-gdi/app-only`, `build/oem-first-gdi/final-media/USB` | APP 쌍과 USB 44개 전체의 기존 SHA-256 재확인 |
| NEON 선택 후보 | `build/accel-opt-candidate/app-only` | 125개 경로 동일. 기존 GDI 대비 i30usb.dll만 변경. DirectDraw 공급자는 비활성 .bak |
| 후보 메타데이터 | `build/accel-opt-candidate/metadata`, `arm.json` | 전체 배포 인벤토리와 APP 왕복 검증. 순정 ARM 헤더·페이로드 CRC, 손상 거절 및 APP 단독 디스패치 검사 |

선택 후보 APP.hdr SHA-256은 `1d6cde9a4ec0b9ac511f4b3268a3187e0ffc44c6220880d11305d40243a7afd0`, APP.spd.000은 `8077b3005479b1aa998455aad9af5dec824efe01dc45dc0d4039ad59b244cb2d`다. 인증 자료를 포함한 아카이브, USB 이미지, 원본 펌웨어는 로컬에만 둔다.

### 저장 보정이 같은 가상 폰 비교

부팅 4.5 MHz, USB 64 MHz, 동일한 설치 후 내부 이미지의 저장 보정, 같은 가상 폰·스트림·순정 메뉴, 후진과 지도 복귀 시나리오를 사용했다. 시간은 프레임 송신에서 ACK까지의 게스트 타이머 중앙값이며, 양쪽 모두 14개 응답을 포함한다.

| GDI 후보 | 프레임 ACK 중앙값 | 후진 포커스 응답 | 순정 UI / PCM 재획득 |
| --- | ---: | ---: | --- |
| 기존 125개 스칼라 | 1,404.3 ms | 30.7 ms | 통과 / 통과 |
| 별도 125개 NEON | 1,182.1 ms | 26.6 ms | 통과 / 통과 |

이 한 쌍에서 GDI 프레임 ACK 중앙값은 15.8% 줄었다. 두 후보 모두 지정 클라이언트의 상호 TLS를 확인했다. 동일 클록의 DirectDraw 스칼라 수정판과 NEON의 ACK 중앙값은 각각 153.0 ms와 152.6 ms였다. 이 조합의 표시 경로는 I420에서 시작하므로 GDI BGRA 커널의 명령 감소를 그대로 기대할 수 없다. 최초 보정을 사용하는 별도 GDI 12/64 MHz 시도는 순정 UI에서 투영 시작 전 멈췄고 ACK는 0이었다. 저장 보정을 쓴 최종 GDI는 12 MHz에서도 14 ACK와 지도 복귀를 확인했다. 초기 설정부터의 무인 성공률과 장시간 안정성은 미확인이다.

로컬 결과는 `build/accel-saved-scalar64/`, `build/accel-saved-gdi64/`, `build/accel-handback-dd64/`, `build/accel-final-neon-dd64/`의 virtual-phone.json이다. 같은 조건으로 재현하려면 기존 가상 폰 검사기의 `--stock-ui --auto-preferences off --usb-clock-mhz 64 --stream-frames 12 --camera --restore-map --gearhead-startup request --gearhead-av playback`에 해당 CE 빌드와 승인된 로컬 신원을 지정한다. GDI 비교의 전체 디스크는 `build/oem-first-gdi/post-reset/installed-internal.img`다. 전체 Python 회귀 177건 중 174건 통과, 3건 건너뜀이다.

## 실기 확인 항목

- 독립 복구 진입 조건 및 순정 매체 출처, 정상 종료 후 TFAT 커밋·보호 속성·재마운트, USB 없는 순정 UI와 지도·오디오·설정까지 예비 장치에서 확인해야 HOLD 해제를 검토할 수 있다.
- NEON 명령 지원 및 WinCE 스레드 전환 때 레지스터 보존, 장시간 디코딩, 실측 프레임 간격·온도·전력, 실제 폰의 상호 TLS를 확인해야 한다.
- 반복 후진 및 빠른 전후진 전환의 **실제 카메라 첫 화면**과 오버레이 해제, 터치 억제, 순정 라디오 감쇠·BT 통화·물리 볼륨 복원은 실측 대상이다.
- DSP는 입력·출력 DMA 및 DPB 참조 종료와 CPU 캐시 가시성을 입증하기 전까지 비활성이다.
