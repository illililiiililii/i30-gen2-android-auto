# GD13MY .061 저장소 독립 감사

2026-12-12, renew-27 / bfb4715 기준. 보존된 PC 저널 재생과 원본 ROM 정적 분석이다. 새 WinCE 실행, 실기 기록 및 실제 강제 진입은 수행하지 않았다.

## P0 — 비상 복구의 경계 및 쓰기 단위

.061 커널 SHA-256은 `272b17f49f8c3dd9854755b25a7e6f0173bffb9b53798126c1ecb3f025f7c91e`이고 ROM에서 추출한 mspart.dll 코드 섹션은 `bf5b8faaea3facfec02185f8089f254f0c5551b9900a92c4533d82d38511e367`이다. inspect_ce의 inspect_rom 및 module_headers로 읽고 Capstone ARM 모드로 확인했다.

- mspart.dll RVA 0x3164–317c의 SkipSector1 분기는 기존 후보가 1인 경우에만 2로 바꾼다. 이 시점에 후보가 0이라는 [기존 추적](GD13MY_RECOVERY_WRITER_AND_VIDEO.md)과 일치한다.
- 0x33a0–33b8은 요청 길이와 저장소 형상을 읽는다. 0x344c에서 첫 남은 파티션의 CHS 시작 실린더 하위 바이트를 비교한다. 0x34a8–34c4 분기에서는 첫 남은 시작 LBA에서 1을 뺀 공간과 시작 1을 구한다. 0x34c8–34f8은 요청 길이에서 시작을 64비트 뺄셈으로 차감하고, 공간이 충분하면 그 결과를 길이로 채택한다. 0x3694–3698에서 길이를 쓰고, EBR 없는 경로는 0x36ec에서 시작을 반환한다. 다른 형상에는 다른 정렬 분기가 있다. 이 경로는 관측된 결과를 설명하며 명령별 실기 추적은 없다.
- preflight/fourth.geometry.jsonl 및 fifth.geometry.jsonl에서 기존 길이와 CreatePartition 인자는 각각 524285, 524284이고 성공 반환은 1이다. 아래 다섯 저널을 연속 재생했다. 최초 2048–526335에서 1–524287로 바뀐 뒤 마지막 LBA는 524286, 524285, 524284, 524283이다. 다음 파티션 시작은 526336으로 그대로다. 2560바이트 감소, 클러스터 32747개 유지, 잔여 15→11섹터다. 포맷 형상이 같다면 추가 12회에 한 클러스터가 사라진다. 첫 회차는 중단, 둘째는 재시도, 나머지의 저널 끝은 LBA 10140이다. 5회 전체 복원·콜드 부팅으로 계산하지 않는다.
- **새 발견**. moviDisk.dll RVA 0x119f0–11a48은 R6가 4098–4113일 때 버퍼 앞 6바이트를 확인한다. 0x11b40에서야 섹터 수에 따른 분기가 보인다. 0x11a60 및 0x11ad0에도 각각 0x81002부터 16섹터와 0xcd002부터 64섹터의 별도 비교가 있다. 합성 이미지에서 뒤의 두 범위는 지도 파티션이다.
- 별도 preflight/final.bin에서 TFAT16 고정 루트는 289–320이지만 일반 데이터가 321부터 시작한다. 복구한 ASR의 짧은 경로 `/APPLIC~1/ASR/MEDIAZEN/ASR/ESTKDB/KBDIGIT/COMMONKB/IAMH`의 클러스터 238과 239가 검사 범위 4098–4112와 4113을 각각 차지한다. 최종 저널에 4098, 4112, 4113의 일반 파일 바이트가 있다. 고정 루트만으로 모든 데이터 쓰기가 해당 구간을 피한다는 보장은 없다. 저널은 최종 섹터만 남기므로 실제 요청 시작과 길이, 전원 차단 이전 기록 순서는 알 수 없다. 실기 배치와 요청 분할 차이에 따른 거부 가능성이 남는다. 순정 보호 분기는 변경하지 않는다.

## P0 — 오판 방지 및 대응 경로

- 기존 저널 검사는 동일 시작으로 길이를 줄인 뒤에도 사라진 꼬리 섹터 쓰기를 허용했다. 원래 파티션이 겹치면 동일 섹터를 지도와 DiskA로 동시에 해석할 수도 있었다. 이제 원본·복구 MBR의 겹침과 이미지 초과, 복구 후 범위 밖 기록을 거부한다. 일반 업데이트도 겹침을 차단한다.
- 원래 TFAT16 검사에서는 두 FAT가 달라도 파일을 읽을 수 있으면 정상 종료했다. 이제 전체 테이블 차이는 오류이다. 짧은 디렉터리 엔트리의 체인을 먼저 순회해 교차 할당, 순환, 무효 번호, 파일 길이 불일치, 소유자 없는 할당을 거부하고 보호 범위와 만나는 할당을 보고한다. 이는 오프라인 판독 결과이며 쓰기 승인 기능이 없다. 별도 final.bin 재생에서 사용 클러스터 20235개와 공식 APP 119개, 양쪽 FAT 일치, 로더와 마커 상태를 확인했다. 재생에 사용한 missing.img가 당시 입력과 동일한 해시였는지는 보고서만으로 확인되지 않는다.
- 건강한 원래 볼륨에서는 순정 일반 APP 복원을 우선한다. [기존 적용 결과](GD13MY_RENEW27_BENCH.md)는 복원 마커를 주입했으므로 UI가 멈춘 기기에서의 독립 승인 경로 근거가 없다. 92MiB 가용 공간은 공식 APP 전체를 옆에 별도 보관하기에 부족하다. 임의 순차 교체는 정전 시 혼합 상태가 되므로 배포하지 않는다. 손상 볼륨은 승인된 독립 진입과 배치 확인 전 재생성 금지다. 드라이버와 요청 길이는 그대로이며 파티션 감소 해결 및 반복 5회 요건은 HOLD다.

## DiskA3 준비 저널 재생

prepared.bin의 DiskA3 10500개 섹터를 메모리에서 재생했다. SHA-256이 `b8b105aa8af07250645a2dd0c354f6ec6a6b16c7847ca092692f945f6083d971`에서 `e4e4e7a33be95b9b030793c9b9f51754913ef00b6741345cd20880af609bb22c`로 바뀌었다. 기존 파일 변경·삭제 0건, 추가 18개다. 용도는 경로와 관측 바이트에서 추정했다.

| 추가 파일 | 관측과 영향 |
|---|---|
| AV/dmem.bin, hamm.bak | 48B와 6044B. AV 상태 및 백업 후보. hamm의 소유 프로세스는 미확인 |
| Bluetooth/PBDB.dat, RCDB.dat | 둘 다 0B. 전화번호부·최근 통화 DB 후보이며 실제 사용자 데이터 보존을 증명하지 못한다 |
| DrFish/DRNV.bak, GPNV.bak, RTCT.bak, erGpsRes.log | 각 12B 백업과 84B GPS 로그. 측위와 시간 관련 상태 후보 |
| NAVI/BkupGoalCnt, BkupHcs, BkupRG, BkupRP | 8, 8118, 44, 11700B. 목적지 및 경로 재개 관련 후보 |
| System/calib.cgf | 82B. 보정 상태 후보이므로 재설치 때 삭제 금지 |
| TDMB/Ensemble.bin, TPEG/EnsembleTpg.bin, TPEG_CH/TPEG_CHANNEL.dat, TPEG_CH/TPEG_FREQ.dat | 24612, 6180, 4, 84B. 방송·교통 주파수 상태 후보 |
| DumpFiles/Ce010101-01/Ce010101-01.kdmp | 198384B. CEDS 스트림 0x800a의 문자열 참조에서 WinCE600Exception, NK.EXE, k.coredll.dll, btHAbigP.exe 확인 |

**P1**. 덤프 SHA-256은 `4e51b94137c24898313b44a95324ffeb9f0d7d773f6f9cb3e76370739b2289be`다. 별도의 preflight/final-cold.serial.log에도 btHAbigP.exe+0x23b60 복귀 주소와 Data Abort가 있다. 메뉴 도달로 전화 기능 정상 판정을 할 수 없다. DiskA만 복원하면 이미 생성된 DiskA3 상태는 남는다. 재설치 후 읽기·마이그레이션 및 덤프 누적에 따른 공간 소모는 실기와 동일하지 않을 수 있다. 원본 설정·덤프의 삭제나 초기화는 하지 않았다.

## 재현

프로젝트 Python 환경에서 아래 명령을 사용한다. $b는 기존 renew27-disposable 폴더, $media는 gd13my-media-v2.img이다. 파일명은 기존 로컬 증거 기준이다.

```powershell
python -m unittest discover -s tests -p test_gd13my_oem_media.py
python tools/audit_gd13my_fat16_recovery.py $media "$b/followup/missing-recovery-cut.bin" --geometry-only --next-recovery "$b/followup/missing-recovery-retry.bin" --next-recovery "$b/automatic-gates/third.bin" --next-recovery "$b/preflight/fourth.bin" --next-recovery "$b/preflight/fifth.bin"
python tools/audit_gd13my_fat16_recovery.py $media "$b/preflight/final.bin" "$b/preflight/final.json" --stock D:/i30_2013/GD13MY --disk "$b/followup/missing.img"
```

단위 시험 14개 통과. 코드와 시험만 수정했고 실제 장치에 기록하지 않았다.
