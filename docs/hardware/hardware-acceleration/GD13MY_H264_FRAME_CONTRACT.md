# GD13MY 순정 H.264 프레임 완료와 버퍼 수명

`f2604fb`의 .061 순정 분석에서 이어졌다. DSP의 선정된 픽셀 전송 분기는 EDMA 완료 비트와 추가 하드웨어 상태를 기다린 뒤 명령 응답을 보낸다. 순정 DMB는 정상 응답 뒤 대상 UYVY 표면의 잠금을 푼다. 독립 호출에 필요한 ARM CPU의 픽셀 가시성과 타임아웃 뒤 버퍼 회수 조건은 아직 확인되지 않았다.

## P0. 순정 C64x+ 처리 계약

아래 주소는 [이전 순정·TI 대조](TI_GD13MY_CODEC_COMPARISON.md)의 메모리 맵 기준이다. 순정 래퍼와 알고리즘의 실제 레지스터·메모리 접근을 추적했다.

| 경계 | 순정 코드에서 확인한 동작 |
| --- | --- |
| 알고리즘 호출 | `0x83d90b84–0x83d90ba0`에서 처리 래퍼 `0x83f07fa0`에 비트스트림 포인터, 남은 길이 포인터, 누적 소비량 포인터, 결과 블록을 넘긴다. `0x83f08218 → 0x83f225e8 → table+0x30 → 0x83e28e60`으로 프레임 처리에 들어간다. |
| 비트스트림 및 프로파일 | `0x83e28f78–0x83e28fc4`에서 3바이트·4바이트 Annex B 시작 코드를 찾는다. `0x83e298e4–0x83e298f8`에서 NAL 종류 7, 1, 5를 분기한다. SPS 파서 `0x83e0e360`은 `0x83e0e3a4`에서 `profile_idc`를 저장하고 제약 바이트를 건너뛴 뒤 `0x83e0e3fc`에서 다음 바이트를 저장한다. 필드 순서상 `level_idc`다. `0x83e29adc`는 프로파일 100에 별도 인자를 선택한다. `0x83e29d20–0x83e29d48`에서 77과 100을 만나는 한 경로는 내부 결과에 2를 쓰고 반환한다. 이 값만으로 지원 프로파일·레벨 전체를 판정할 수 없다. |
| 치수 | `0x83e29d6c–0x83e29de4`에서 SPS 유래 워드 인덱스 270·271의 값을 `16 × (값 + 1)`로 환산하고, 컨텍스트 바이트 오프셋 `+72/+74`의 구성 상한과 비교한다. 상한 초과 분기는 2를 반환한다. `0x83e265e4–0x83e2660c`의 별도 높이 계산에는 필드 계수 `2 − flag`가 있다. 레벨 상한 강제와 모든 모드의 크롭 단위는 미확인이다. |
| 입력 소비 | `0x83e2914c`, `0x83e297a4`, `0x83e2a9a8`에서 소비 바이트를 결과 `+12`에 기록한다. `0x83f08504–0x83f08564`가 포인터를 전진시키고 남은 바이트를 빼며 누적량을 더한다. `0x83d90be2`가 누적량을 DSP 응답 본문 `+20`에 복사한다. 소비 위치는 입력 반환 판단에 쓰이는 값이다. |
| 프레임과 평면 | 처리 엔진 `0x83e28f24` 및 `0x83e2a968` 부근에서 `0x83e26524`, `0x83e25e40`으로 이어진다. 출력 경로 `0x83f08844`가 프레임 디스크립터를 고르고 `0x83f089a8–0x83f08a28`가 `P`, `P + stride × height`, `P + stride × height + (stride/2) × (height/2)`를 계산한다. 내부 planar 4:2:0 배치와 맞는다. 색차 순서, DPB 참조 수명, 재정렬·플러시 규약은 미확인이다. |
| DSP 캐시 | 내부 경로 `0x83e269ac/0x83e269e0/0x83e26a04 → 0x83da8f34 → 0x83d9b740`에서 주소와 워드 수를 `0x01844000/0x01844004`에 써 L2 블록 writeback을 요청한다. 메일박스 전송 `0x83d995e4 → 0x83d9b820`의 L2 writeback/invalidate는 응답 버퍼 범위에 적용된다. ARM 목적지 매핑의 캐시 속성 및 invalidate 책임은 미확인이다. [TI C64x+ 캐시 레지스터](https://www.ti.com/lit/ds/sprs344c/sprs344c.pdf) |

### 픽셀 전송부터 응답까지

1. `0x83da6308–0x83da6330`에서 PID에 따라 EDMA CC `0x01c00000` 또는 `0x02a00000`을 골라 `0x83d35464`에 저장한다. `0x83d8b890 → 0x83da61b4`가 OPT, 소스, ACNT/BCNT, 목적지, 인덱스, 링크 등을 만들고 `0x83d8ba92–0x83d8bb56`가 PaRAM 슬롯에 8워드를 쓴다. 이 OPT 생성기는 `0x80000404`에 TCC를 비트 17:12에 넣고 비트 3·20을 조건부로 조합한다. 이 템플릿의 비트 11은 0이며 TI의 `TCCMODE=0` 일반 완료에 해당한다. `0x83d8ba20`과 관련 경로 `0x83d8bd94`는 shadow ICR에 완료 비트 마스크를 쓴다. [TI EDMA3 가이드 §2.5.1](https://www.ti.com/lit/ug/spru966c/spru966c.pdf#page=46)
2. 출력 도우미 `0x83d9e640`의 전송 분기가 `0x83d9e844`, `0x83d9e894/0x83d9e8c0/0x83d9e8f0`에서 2차원 전송을 제출한다. `0x83d9e998`는 `A4=-1`로 대기 루틴을 호출한다. `0x83d8af80`부터 EDMA shadow IPR 값을 활성 마스크 및 예상 채널 마스크와 비교한다. `0x83d8aff8–0x83d8b014`는 예상 비트가 모두 설 때까지 폴링하고 루프 안에서 시간 제한을 검사하지 않는다. 도우미가 비활성화된 경우에는 이 대기를 건너뛴다. 이후 `0x83d9e9ac–0x83d9e9b8`는 `0x01ccfd0c`가 0이 될 때까지 폴링한다. DM6446 레지스터 맵상 VICP 범위에 있지만, 이 레지스터의 용도와 대상 SoC SKU는 미확인이다. [TI DM6446 데이터시트](https://www.ti.com/lit/ds/symlink/tms320dm6446.pdf)
3. 래퍼 `0x83f08adc`에서 위 출력 도우미로 연결된다. 해당 전송 분기가 반환한 뒤 공통 응답 경로 `0x83d912a8–0x83d912ec`가 응답의 bit 14를 설정하고 `0x83d995e4`로 보낸다. 같은 경로의 `0x83d912c4`에는 별도 pending 상태 검사가 있다. 이 순서는 정적으로 확인한 선정 분기에 적용된다. 전체 출력 분기의 실제 PaRAM 선택과 최종 쓰기 시점, ARM CPU 가시성은 추가 증거가 필요하다.

## P1. 순정 DMB와 ARM 드라이버

`GDDTDMB.exe`의 PE VA `0x000a1114`에 `UYVY` FourCC가 있다. `0x57534–0x5756c`는 이를 포함한 `DDPIXELFORMAT`을 `CreateSurface`에 넘길 디스크립터에 복사한다. `0x576a4–0x576c0`에서 소스·목적지 `RECT`를 `UpdateOverlay`에 넘긴다. 모드별 실제 크롭은 미확인이다.

| 단계 | ARM 코드의 관측 근거 |
| --- | --- |
| 초기화 | `0x57e28–0x57e78`의 DirectDraw Lock 뒤 표면 너비·높이·pitch를 요청 `+0x14/+0x18/+0x1c`에 저장한다. `0x57fa4 → 0x5587c`가 `0x220808`을 보낸다. |
| 프레임 제출 | `0x5b8c4 → 0x570ec`가 `DDLOCK_WAITNOTBUSY`로 잠근다. `lpSurface`는 요청 `+0x2c`, `lPitch`는 `+0x1c`, 입력 포인터·길이는 `+0x20/+0x28`로 들어간다. `0x5b940`에서 임계 구역에 들어가 `0x5b974 → 0x55958`에서 `0x22080c`를 호출하고 `0x5b994`에서 나온다. `videodev` `0x1000b1fc–0x1000b214`는 주소 해석 경로로 연결되고 `0x10009af8`에서 마샬링한다. |
| 정상 출력 | `0x5ba44 → 0x571d0`에서 DirectDraw `Unlock`으로 연결된다. 정상 overlay 경로는 잠금 해제로 표면을 넘기며 이 코드 구간에 ARM 픽셀 복사는 없다. 별도 `0x57158–0x571b0` 분기는 `0x25800`바이트와 pitch `0x280`의 임시 버퍼를 확보하며 이후 `Unlock` 분기를 건너뛴다. 실제 표시 완료와 표면 재사용의 하드웨어 시점은 미확인이다. |
| 입력 반환 | `videodev` `0x10009b80–0x10009b84`가 응답의 소비량을 요청 `+0x38`로 전달한다. DMB `0x5c130–0x5c148`가 이를 입력 변위와 남은 길이에 적용한다. `0x5c1a4–0x5c1d4`에는 `00 00 01 b6` 검사 뒤 남은 입력을 재큐잉하는 분기가 있고, `0x5c324–0x5c348`은 `0x8000` 태그의 입력 큐 메시지를 돌려준다. 요청 `+0x3c`에는 응답 본문 `+16`의 상태가 들어오며 DMB `0x5bca8–0x5bcb0`에서 1을 검사한다. |
| 오류·종료 | `0x5b9d8–0x5b9f8`에서 `0x80004001`, `0x8007000e`, `0x80004005`는 정상 `Unlock` 앞에서 복구 경로 `0x5c0ec`로 간다. 이후의 표면 반환은 미확인이다. `videodev`의 전송 실패 경로 `0x1000b27c → 0x1000abd0 → 0x1000daa4`는 0을 돌려주는 보조 함수를 거친 뒤 원래 오류를 유지한다. Bridge의 10초 대기 실패와 EDMA 정지 사이 연결은 미확인이다. 종료 `0x524c8`의 `0x220810`은 `0x1000b2a4 → 0x100090ac → 0x10008d9c`에서 ARM 슬롯·메모리 블록을 반환한다. 이 체인에 DSP 전송은 없다. `0x524d0`의 `0x22081c`는 별도 슬롯을 정리한다. |

순정 DMB ARM 명령을 Unicorn에서 실행하고 DirectDraw·WinCE 호출을 대역으로 교체했다. 요청의 pitch `704`, 입력 포인터·길이 및 출력 표면 포인터를 검증했다. 모의 성공 응답에서 `Lock → Enter → Decode 반환 → Leave → Unlock`을, `0x80004001`에서 `Lock → Enter → Decode 반환 → Leave → 오류 분기`를 관측했다. 대역 경계는 성공 `0x5ba48`, 오류 `0x5c0ec`다.

### DirectDraw 표면 주소와 ARM 캐시

- `videodev` `0x1000b1fc–0x1000b214`는 `Lock`에서 받은 목적지 VA(`+0x2c`)와 입력 VA(`+0x20`)를 각각 `0x1000a8f8`로 전달한다. `0x1000a92c → 0x1000e164 → IAT 0x1000f040`은 순정 COREDLL ordinal 1161 `LockPages`다. 도우미는 전역 페이지 크기와 옵션 `2`를 전달하고, 첫 PFN을 전역 시프트 값만큼 옮겨 VA의 페이지 내 오프셋을 더한다. 호출 성공값이나 표면 전체의 물리 연속성을 이 도우미에서 검사하는 경로는 보이지 않는다. `0x10009af8`이 변환 결과를 DSP 전송 버퍼 `+0x04`(출력), `+0x0c`(입력)에 기록한다.
- 순정 COREDLL export와 대조한 `GDDTDMB.exe`, `videodev.dll`, `dsp_bridge.dll`의 직접 import에는 `CacheRangeFlush`(1765) 및 `CacheSync`(577)가 없다. 표면 매핑 정책과 DirectDraw HAL 내부 또는 동적·간접 호출 여부는 별도 확인이 필요하다.
- `videodev!0x1000d7a0`의 별도 버퍼 할당은 페이지 경계로 정렬한 물리 주소로 `VirtualCopyEx`를 호출한다. `0x1000d884–0x1000d8a4 → 0x1000e1c4 → IAT 0x1000f058`에서 물리 주소를 8비트 우측 시프트하고 보호 플래그 `0x604`를 넘긴다. 로컬 CE6 SDK `winnt.h`에서 이는 `PAGE_READWRITE | PAGE_NOCACHE | PAGE_PHYSICAL`이다. 위 DMB 표면 주소 변환은 `LockPages` 경로이므로 이 할당의 보호 플래그를 DirectDraw 표면에 적용할 근거는 아직 없다. [CE 물리 주소와 VirtualCopy 플래그](https://learn.microsoft.com/en-us/previous-versions/windows/embedded/ms891349%28v%3Dmsdn.10%29)
- .061 ROM `ddi.dll`(base `0xc08e0000`)에도 비캐시 물리 매핑이 있다. RVA `0xfcdc → 0x2d0f8 → IAT 0x310c0`에서 `VirtualCopy`에 물리 주소 `>>8`과 `0x604`를 전달한다. 같은 코드의 RVA `0xfd18 → 0x2d0e8 → IAT 0x310bc`는 조건부 `VirtualSetAttributes` 호출이다. 이 메모리 객체가 DMB의 overlay `lpSurface`와 같은지는 미확인이다.
- `ddi.dll`의 `CacheRangeFlush` thunk는 RVA `0x2d1c8`, IAT는 `0x310f4`다. ARM 직접 호출의 쌍은 `0x243a4/0x243d8`, `0x24668/0x24698`, `0x246c4/0x246f4`, `0x24748/0x24778`, `0x25768/0x25798`이다. 각 쌍은 동일한 포인터에 길이 `0x1000`, 플래그 `2`와 `4`를 각각 넘긴다. 포인터의 용도와 DMB 표면과의 연결은 미확인이다. 재개 시 `ddi.dll`의 DirectDraw Lock/Unlock 콜백에서 이 호출자들과 `0xfcdc` 매핑 객체까지 연결한다. 현재 DMB에서 확인된 표시 인계 시점은 정상 응답 뒤 `Unlock`이며, CPU 픽셀 읽기와 실제 scanout 완료 시점은 미확인이다.
- `0xfcdc`의 대상은 프레임별 주소가 아니라 `0x11014`에서 고정한 물리 `0x84000000`, 크기 `0x00800000`의 영역이다. VA는 객체 `+0x10`에 보존된다(`0xfcc0`). 매핑 성공 뒤 동일한 VA와 길이에 `VirtualSetAttributes(…, 8, 8, NULL)`가 실행되며 실패 시 VA가 해제된다(`0xfd04–0xfd70`). 따라서 초기 `0x604`와 후속 속성 변경까지 함께 고려해야 한다. `0x243a4/0x243d8` 쌍은 엔트리를 새로 채우는 분기에서 엔트리 `+0x0c` 포인터를 처리하며 중간 간접 호출의 결과를 엔트리 `+0x10`에 넣는다. 같은 계열의 `0x25768/0x25798`은 사용 횟수가 단계별 한계를 넘고 단계가 4 미만인 경우에 진입하며, 두 번째 flush는 중간 간접 호출 성공 뒤에만 실행된다.
- `HALInit → 0x2f338`이 등록하는 표면 콜백 테이블은 `0x3e944`다. RVA `0x2fe28 → 0x305c8`이 Lock이며, 플래그 `8`에서 표시 드라이버의 가상 메서드로 사용 중인 표면을 기다린 뒤 `0x14910`에서 표면 객체 `+4`의 VA에 좌표 오프셋을 더해 Lock 데이터 `+0x20`으로 돌려준다. Unlock `0x2fe44 → 0x306d4`는 결과 필드 `+8`에 성공을 기록하고 반환한다. 이 Unlock 콜백에는 캐시 호출이 없으며, DDraw/GWES 상위 계층의 처리와 Lock에서 호출하는 가상 메서드는 별도 추적 대상이다.
- `0x257bc`는 앞서 간접 호출이 만든 엔트리 `+0x10` 값을 명령 주소로 사용한다. `0x25768/0x25798`의 `+0x0c` 4 KiB 대상은 이 실행 엔트리를 준비하는 경로에 속하며, 픽셀 DMA 뒤 Unlock에서 그 쌍을 실행한다는 근거는 없다. `0x2fa10`은 UYVY FourCC를 비교하고 `0x2fa48`에서 내부 포맷 `0x0a`로 바꾼다. `0x2fbac`의 할당 가상 슬롯 `+0xf4`에서 Lock이 반환하는 표면 `+4`의 원본을 더 추적해야 한다. 매핑 메서드 `0xfc88`의 실제 vtable은 `0x26a8`의 슬롯 `+0x54`이며, `0x43658`은 함수 범위 테이블 항목이다.
- UYVY 할당의 `+0xf4`는 `0x2e610`이 설치한 vtable `0x3140`에서 `0x7e04`로 해석된다. `0x7e40`은 GPE 객체 `+0xb4`의 메모리 공급자에서 슬롯 `+0x24`를 호출한다. `0x6ec8`의 공급자 선택값은 ROM RVA `0x3e990`에서 초기값 0이다. 선택값 0에서는 공급자 vtable `0x26f8`의 초기화 `+4 → 0xfc88`이 8 MiB 매핑을 만들고 `+0x24 → 0xfe38 → 0xf574 → 0x10d84`가 그 영역의 블록 목록에서 연속 범위를 할당한다. `0xf768`은 블록 VA와 오프셋을 합쳐 반환한다. `0x7bbc`의 공급자 표면 `+4` 호출 결과가 `0x11fe0 → 0x1465c`에서 GPE 표면 `+4`에 저장되어 Lock 반환값으로 이어진다. 따라서 **공급자 0 경로에서는 UYVY 표면의 물리 연속성과 초기 `PAGE_NOCACHE` 매핑을 코드로 연결**했다. 실행 중 실제 공급자 선택과 `0xfd18` 이후 최종 PTE 속성은 미확인이다. 선택값 1은 초기화 `0x10960`, 할당 `0x10b44`로 이어진다. [WinCE ARM 캐시 속성](https://learn.microsoft.com/en-us/previous-versions/windows/embedded/ms904877%28v%3Dmsdn.10%29)

#### .061 공급자 선택 초기화

`DisplayInit` RVA `0x38c0–0x38e0`은 호출자로부터 키 경로를 받으며, NULL이면 `System\GDI\Drivers`를 사용한다. 레지스트리 설정을 쓰는 출력 베이스는 RVA `0x3e978`이다. 테이블 첫 엔트리 `0x1230`은 `SurfaceMgr` DWORD를 오프셋 `+0x18`로 읽어 RVA `0x3e990`을 채우며, 엔트리의 기본값은 **1**이다. 따라서 ROM 슬롯의 초기 0과 레지스트리 로더의 기본값은 별개다. .061 ROM `default.hv`의 `0x223d2`에 `SurfaceMgr` UTF-16LE 이름과 4바이트 DWORD 값 **0**이 있다. 이 ROM 설정을 적용하면 `0x6ec8–0x6f1c`가 공급자 0을 생성한다. 실기 영속 하이브의 덮어쓰기 및 호출자가 넘긴 별도 키는 관측하지 않았다.

#### `VirtualSetAttributes` 이후 PTE

`COREDLL!VirtualSetAttributes` RVA `0x176e4`는 현재 프로세스 핸들 `0x42`로 PSL `0xf101f7f4`를 호출한다. .061 `kernel.dll`의 `PROC` API 레코드 RVA `0x1b70`과 메서드 테이블 `0x19f0`에서 슬롯 3은 `0x101e8`이다. `0x102c0`이 페이지 순회 도우미를 호출하고, 콜백 `0x101ac`은 `0x101cc–0x101d8`에서 각 PTE를 `(old & ~mask) | (flags & mask)`로 다시 쓴다. `ddi` 호출의 `flags=mask=8`은 ARM 작은 페이지 PTE의 **C 비트(bit 3)를 세우고 B 비트(bit 2)는 보존**한다. 따라서 공급자 0 풀의 매핑 변경이 성공하면 최종 PTE는 캐시 가능하다. B가 0이면 write-through, 1이면 write-back이다. 초기 `VirtualCopy`의 실제 B 비트와 DMB 프로세스가 받은 최종 표면 VA의 페이지 테이블은 아직 대조하지 않았다. [ARM926EJ-S MMU 및 캐시 레지스터](https://support.arm.com/documentation/ddi0198/e)

`df57a48` 이후 초기 B 비트를 확정했다. PROC 슬롯 14의 `0x0860c → 0x128d8`가 `PAGE_PHYSICAL`을 제거하고 `0x13684`에 `0x204`를 넘긴다. `0x1371c`의 `PAGE_NOCACHE` 검사로 OEM 캐시 비트 OR를 건너뛴다. 해당 읽기/쓰기 권한 템플릿(`0x4ccc` 초기화, `0x136f4–0x13718` 선택)에는 C/B 비트가 없다. `0x129e4 → 0xf4fc → 0xf4cc`는 매핑할 물리 페이지와 이 템플릿을 OR한다. Unicorn에서 순정 ARM 루틴 세 개를 실행한 ARMv5 예는 `0x84000ff2 → 0x84000ffa`였다. **공급자 0 풀은 최종 `C=1, B=0`, ARM926 write-through**다. 이 시험은 PTE 계산을 실행했으며 실제 WinCE 페이지 테이블이나 DMA는 관측하지 않았다. DMB `lpSurface`가 이 커널 매핑을 그대로 받는지 또는 별도 매핑을 받는지는 아직 남아 있다.

#### 픽셀 출력 분기와 가시성

- 출력 래퍼의 `0x83f08adc/0x83f08c64/0x83f08d2c/0x83f08ddc`는 같은 `0x83d9e640` 전송 도우미를 호출한다. `0x83f08a98/0x83f08b60/0x83f08c08`은 CPU 커널 `0x83d94820`, `0x83f08d84`는 CPU 커널 `0x83d94ad8`을 호출한다. CPU 경로도 공통 후처리 `0x83f08de0`으로 합류한다.
- `0x83d9e640`은 전송 횟수 하위 3비트가 0인 분기(`0x83d9e7d0`)와 입력 비교 분기(`0x83d9e780`, 비교값 1920)에서 전송 시작 전 반환할 수 있다. 전송 루프의 선택적 대기 `0x83d9e870`과 공통 후반 대기 `0x83d9e998`를 구분한다. 전송 루프를 수행한 경우 후반 대기가 `0x01ccfd0c` 폴링 및 재반복 여부 검사보다 앞선다.
- 출력 래퍼 `0x83f08a3c`와 `0x83f08fc0`의 캐시 도우미는 `A4=1`로 `0x83da8ee0 → 0x83d9b900 → 0x83d9b910`을 타고 DSP L2 전체 writeback/invalidate 레지스터 `0x01845004`를 사용한다. 이는 픽셀 출력 전후의 DSP 캐시 처리다. ARM write-through는 CPU의 기존 캐시 라인을 DMA가 갱신한다는 증거가 아니므로 독립 CPU 소비자에는 ARM 가시성 근거가 별도로 필요하다.

#### DMB 프로세스의 표면 매핑

- `ddraw.dll` 표면 vtable RVA `0x1198`의 Lock `0x4308`과 Unlock `0x437c`는 DirectDraw API 세트 `0x5b`의 메서드 22·23을 사용한다. .061 `gwes.dll`의 등록 코드 `0x44d8c/0x44d94`가 각각 `0x76ec0/0x76f8c`를 설치한다. GWES Unlock `0x76ddc`는 표면의 Lock 플래그와 사각형을 검사하고 HAL Unlock을 호출한다. 성공 시 `0x76e98`에서 자체 잠금 비트도 내린다.
- GWES 표면 생성 `0x7144c → 0x6c120 → 0x6c054 → 0x6bd2c`에 별도 주소 매핑이 있다. `0x6bd88`은 `GetCallerProcess`의 결과를 대상으로, GWES 현재 프로세스의 원본 범위를 `VirtualAllocCopyEx(..., 0x204)`로 복사 매핑한다. `0x204`는 `PAGE_READWRITE | PAGE_NOCACHE`다. 성공 후 `0x6bdb8`에서 `KernelLibIoControl(1, 0xc, alias, size, NULL, 0x400, NULL)`도 호출한다. `0x76d5c → 0x6c0f0 → 0x6c08c`는 원본 포인터가 매핑 범위 안에 있을 때 호출자별 복사 매핑의 기준 주소 차이를 더하고 `0x76d70`에서 반환 디스크립터 `+0x20`에 쓴다. 따라서 GWES 원본 write-through PTE와 DMB 클라이언트 매핑을 구분할 근거가 있다. `KernelLibIoControl` 의미와 실제 호출자 PTE의 최종 비트는 후속 분석이 필요하다.
- 초기 클라이언트 별칭도 커널에서 C/B가 0이다. `VirtualAllocCopyEx` PROC 슬롯 30은 `0x086b4 → 0x122c8`로 간다. PFN 목록 경로 `0x123c4 → 0x11c80 → 0x11cd8`과 연속 물리 경로 `0x12474` 모두 `0x204`에서 PTE 속성을 다시 만든다. GWES가 이어서 요청하는 IOCTL `0x0c`는 커널 내부 `0x19de0 → 0x196fc → 0x19794 → 0x19640`의 OEM 속성 콜백 `+0xbc`를 호출할 수 있다. .061 `nk.exe`의 `0x0bab8`이 설치하는 `0x168ec`는 `0x400`을 받으면 `0x16954 → 0x0aff0`에 `flags=8`, `mask=12`를 전달한다. 이 요청은 C=1/B=0을 지정한다. 외부 syscall 검사 `0x19fe8 → 0x1a094`에서는 `(1,0x0c)`가 거부 분기 `0x1a190`으로 간다. GWES가 부팅 후 어느 진입 경로를 타는지, OEM 전달이 어떤 프로세스 PTE에 성공하는지 미확인이다. GWES `0x6bdbc`은 IOCTL 결과와 무관하게 이전 `VirtualAllocCopyEx`가 만든 별칭을 등록한다.

##### GWES 호출 모드와 DMB 표면 가시성

- **VERIFIED — 커널 진입.** .061 GWES `0x6bdb8 → 0xa0a54 → IAT 0xa3464`는 ROM의 `COREDLL!0x17420`(`0x40027420`)을 호출한다. 래퍼의 PSL 주소 `0xf101ff60`은 `kernel.dll!0x063f4–0x06404` 디코딩으로 Win32 슬롯 40에 해당한다. `0x06424–0x06450`은 예외 전 ARM 모드가 USR(`0x10`)일 때만 호출 컨텍스트 `+0x44`의 비트 0을 세운다. `0x22100–0x22144`는 그 비트에 따라 ROM Win32 API 레코드 `0x2468`의 `+0x08`(USR) 또는 `+0x0c`(특권)을 사용한다. 순정 ARM 선택기와 ROM 테이블을 Unicorn에서 실행해 사용자 진입 `0x19fe8`, 특권 진입 `0x19de0`을 확인했다. 사용자 진입의 `0x1a190`은 `(1, 0xc)`를 오류 5로 거부한다.
- **INFERRED — DMB에 대한 특권 호출.** ROM의 `gwes.dll`은 `0xc0150000`에 있으며 CE 6.0의 커널 모드 GWES에 해당한다. 따라서 그 안에서 실행되는 `0x6bdb8`은 특권 테이블을 선택할 것으로 판단한다. 내부 진입 `0x19de0`이 호출하는 `0x08c58`은 활성 프로세스 `+0x90`을 바꾸고 VM 프로세스 `+0x8c`를 유지한다. `0x08bb4`가 VM 프로세스를 바꾸는 별도 루틴이다. 그러므로 `0x19de0`의 활성 프로세스 전환만으로 DMB의 별칭 주소가 커널 VM에서 조회된다고 볼 수 없다. OEM의 `0xc` 처리기는 `nk.exe!0x16954 → 0x0aff0`으로 C/B 마스크 `0xc`와 값 `0x8`을 요청한다. [Microsoft의 CE 6.0 GWES 커널 모드 설명](https://learn.microsoft.com/en-us/archive/msdn-magazine/2006/december/mobilize-explore-the-new-features-in-windows-embedded-ce-6-0)
- **VERIFIED — OAL 콜백 등록.** 순정 .061 ROM을 부팅해 `nk.exe!0xae98`(VA `0x8400be98`)에서 `0x85512528`에 저장할 콜백 테이블 `0x85515018`을 관측했다. 게스트 TTBR0 `0x81500000`의 현재 페이지 테이블을 걸어 `+0x4c` 슬롯의 물리 주소 `0x81515064`와 값 `0x84021ef0`을 읽었다. 따라서 `nk.exe!0x0b008`은 `kernel.dll!0x05ef0`을 호출한다. `0x05f1c–0x05f20`은 `KData+0x8c`의 현재 VM 프로세스를 `0x101e8`에 넘긴다. 상위 사용자 VA에서 재개 시 이 VM 포인터와 DMB의 프로세스 객체가 같은지 대조할 수 있다.
- **UNKNOWN — 최종 DMB PTE.** 초기 별칭 정책은 C/B=`00`이다. OEM 후속 호출이 실제 DMB VM의 PTE에 성공하면 `10`(write-through)이며, 갱신이 적용되지 않으면 초기 비트가 유지된다. GWES는 OEM 호출의 반환값을 사용하지 않는다. 위 부팅 추적은 OAL 등록에 도달하며 DMB의 Lock을 실행하는 단계 이전에 종료한다. 부팅된 DMB 또는 기존 실행 기록에서 `0x05f1c`의 VM, Lock VA, 호출 전후 PTE와 OEM 성공값을 함께 읽어야 한다.
- **INFERRED — CPU 읽기에 필요한 조건.** 최종 픽셀 전송이 ARM이 읽는 물리 페이지에 도달하고 완료 관측이 뒤따르는 CPU 읽기보다 먼저 순서화되어야 한다. 비캐시 별칭에서 읽고 같은 물리 페이지의 캐시 가능한 다른 별칭에 미반영 CPU 쓰기가 없어야 한다. 캐시 가능한 별칭으로 읽으려면 소유권 인계 후 대상 범위의 오래된 ARM D-cache 라인이 제거됐다는 근거도 필요하다. 기존 출력 경로의 응답·Unlock과 위 조건의 연결은 **UNKNOWN**이다. 이번 ARM 시험은 PSL 테이블을 선택하는 명령까지 실행하며 GD13MY 에뮬레이터와 Unicorn 대역에는 EDMA·DSS 실동작 및 캐시 일관성 관측점이 없다.

#### 타임아웃과 자원 반환

- `videodev` 프레임 전송 `0x1000a68c`의 bridge IOCTL `0x228080`은 `0x10255ef0 → 0x1025590c`에 연결된다. Bridge는 `0x10255a24`에서 `WaitForMultipleObjects(2, …, FALSE, 10000)`을 호출한다. 결과 1만 응답 파서로 가며, `WAIT_TIMEOUT`을 포함한 다른 값은 공통 실패 경로에서 로그를 기록하고 `0x1025a188`을 1로 세운 뒤 `+0x548`을 0으로 복구하고 임계 구역을 나온다. 그 경로에 DMA 정지 명령, 장치 reset 또는 완료 대기는 없다. 다음 일반 명령은 `0x10255964–0x102559f8`의 게이트에서 실패한다. `0x0a00`만 이벤트를 초기화하고 게이트를 내린 뒤 전송을 재시도할 수 있다. 이 소프트웨어 재시도 경로가 이전 DMA의 종료를 증명하지는 않는다.
- Bridge IOCTL 실패는 `videodev!0x1000a68c`에서 `0x80004005`로 접히고, `0x1000b274–0x1000b290`이 이를 유지한다. DMB 래퍼 `0x55958`의 해당 실패 처리에서는 `GetTickCount`, 로그 및 오류 카운터 갱신을 수행한다. 이어 `0x5c0ec–0x5c114 → 0x5b490`는 정상 `Unlock`을 건너뛴다. `0x5b5b4–0x5b5d8`은 상태를 4로 바꾸고 별도 큐에 8바이트 메시지 `0x8003`을 쓴다. 상태 1과 2는 추가 큐 및 대기 경로가 있다. Unicorn에서 상태 0과 모의 IOCTL 실패를 주입해 원래 ARM 명령이 큐 메시지를 기록하고 `0x5c3e4`로 빠지는 것을 확인했다. 이후 표면 `Release` 및 큐 소비자와의 연결은 미확인이다. 별도 음수 오류 분기 `0x5ba0c–0x5ba40`에는 `Unlock`과 `0x57034`의 출력 복구 호출이 있다.
- 정상 DMB 종료 `0x524a0`은 큐를 닫고(`0x51d84`) 워커 핸들을 기다린 뒤(`0x522b4`) 입력 메모리 해제, `0x220810`, `0x22081c`, 영상 핸들 닫기를 진행한다. DEC_DEINIT `0x1000b2a4`가 정지·대기하는 건 `CVideoDev_PM::DisablePMThread`의 ARM 워커다. 그 다음 `0x100090ac`는 `(slot, type 2, codec tag)`가 같은 ARM 할당 블록을 회수한다. `0x1000976c`는 슬롯 내 핸들 두 개를 닫고 `0x1000b398`이 슬롯 엔트리를 비운다. 이 호출 체인에서 DSP로 디코더 종료나 참조 프레임 반환 명령을 보내는 지점은 확인되지 않았다. DSP `0x0802`/`0x0803` 인근의 미지원 명령 분기 `0x83d91180`에도 `0x0804`용 별도 H.264 종료 분기는 없다. DPB 자체의 해제 및 오류 후 DSP 재초기화 가능 여부는 미확인이다.
- 복구 큐 소비자까지 연결했다. `0x519a8–0x519e8`에서 읽기 핸들 `0x00101534`로 쓰기 핸들 `0x0010158c`를 연다. BSI `0x4bf18`이 읽은 `0x8003`은 `0x4c480`의 `Received STOP request from MAF thread`에 해당한다. `0x50874`는 정지 요청 플래그를 세우고, BSI 공통 종료 `0x4c7d0` 이후가 후속 정리 경로다. 여기까지 픽셀 DMA 정지·완료 확인과 해당 DMB 표면 Unlock/Release의 연결은 없다. 별칭 자체는 GWES에서 `0x6be88 → 0x6bc90 → 0x6bd10`의 호출자별 해제 경로가 있다.
- `--stock-bridge` 재현에서 순정 bridge ARM 코드를 실행했다. Wait 대역의 `WAIT_TIMEOUT`(258)이 명령 게이트를 잠갔고 다음 `0x0803`은 전송 도우미에 도달하지 않았다. `0x0a00`은 전송 도우미에 다시 도달했다. 실제 DSP/MMIO 동작은 전체 시험에서 대역 밖이다.

#### 순정 재시작과 표면 파기

- DMB `0x56e40`은 overlay가 있으면 `UpdateOverlay(…, DDOVER_HIDE)` 후 `Release`를 부르고 포인터를 0으로 만든다. 이어 기본 표면과 DirectDraw 객체도 `Release`한다. `0x5cf40–0x5cf68`의 기록 모드 종료가 조건부로 이 경로를 실행한다. `0x8003`을 받은 모든 H.264 타임아웃이 여기까지 오는지 및 이미 잠근 표면의 반환 시점은 미확인이다.
- 별도 `VideoReload` 경로가 있다. DMB `0x5af8c–0x5afd8`은 상태 4, 제어 메시지 2, `0x0077b3c0 != 0`에서 `0x554f8`로 들어가 IOCTL `0x2207fc`를 요청하고 플래그를 내린다. `videodev!0x10009e8c → 0x1000a96c → 0x1000a5fc`는 bridge 이벤트 ID `0x960`을 연결하고, `0x1000df8c`에서 bridge `0x228048`을 보낸다. `0x1000a658`은 이벤트를 최대 5초 기다린다. `0x1000a654`의 IOCTL 결과와 `0x1000a664`의 대기 결과를 검사하지 않고 마지막에 0을 반환하기 때문에 이 래퍼의 성공값으로 재시작 완료를 판정할 수 없다.
- Bridge `0x10255e28 → 0x102562b8 → 0x102578f4`는 기본값으로 기존 내장 이미지 테이블 `0x10254410`을 다시 읽는다. `0x1025784c`에서 `0x48306050/0x48306058`의 리셋 제어·상태에 쓰고, `0x10257530`의 메모리 초기화와 이미지 복사, MMU 구성, `0x102575e8`의 리셋 해제 및 부트 handshake까지 최대 세 번 순회한다. 마지막 성공값은 `0x102576a8–0x10257710`의 응답 `0x5a5a7c7c`에 근거한다. 일반 프레임 대기 실패 경로와 구별되는 전체 DSP 재시작이다. 이 경로에서 EDMA의 보류·실행 중 전송을 확인하거나 취소 완료를 기다리는 지점, 개별 DPB/참조 슬롯을 순서대로 반환하는 지점, 기존 영상 슬롯을 다시 써도 된다는 확인은 아직 확보하지 못했다. [TI IVA2 PRM 기준 주소](https://software-dl.ti.com/dsps/dsps_public_sw/sdo_sb/targetcontent/DSPLink/1_65_01_06/exports/dsplink_1_65_01_06/dsplink/doc/source_documentation/html/omap3530__phy__shmem_8h.html)
- 전체 재시작에서 `0x10257588`은 `0x102564a4–0x102564d8`이 매핑한 DSP 공유 메모리 `0x83c00000`부터 4 MiB를 지운다. H.264의 기존 핸들 배열 `0x83d213c0`(`0x83f09464–0x83f09470`)이 이 안에 있으므로 이전 DSP 핸들을 유지하는 재시작은 아니다. DMB ARM 출력 풀 `0x84000000`은 이 범위 밖에 있다. 여기에 접근하는 DMA의 정지는 별도로 검증해야 한다.
- `--stock-bridge`는 순정 ARM 재로드 루프도 실행한다. reset, 이미지 로드, MMU, 설정, handshake 호출을 대역으로 실행해 handshake가 계속 실패하면 3회 후 0을, 두 번째에 성공하면 2회 후 1을 반환함을 확인했다. 대역은 실제 하드웨어 초기화 결과를 보장하지 않는다. 보고서는 `build/dsp-frame-contract/reload-recovery/report.json`이다.

##### 타임아웃 뒤 STOP과 리셋 상태

- **VERIFIED — BSI에서 MAF로 정지 인계.** BSI의 공통 종료 `0x4c7d0`은 `0x4c840–0x4c860`에서 2바이트 STOP `2`를 쓰기 핸들 `0x00101574`로 보낸다. `0x51b70–0x51bb0`은 이 핸들을 읽기 핸들 `0x00101554`에서 연다. BSI의 `0x4c8c4–0x4c964`는 열린 BSI 객체의 핸들·메모리를 정리하고 `0x4c97c–0x4c9a8`에서 `0x00101534` 큐를 비운다. 이 구간은 BSI 자원 반환의 근거다. 프레임 디코더의 DSP 입력·출력·DPB 접근 종료 시점은 여기서 관측할 수 없다.
- **VERIFIED — 화면 자원 해제 조건.** MAF가 상태 4에서 STOP `2`를 읽으면 `0x5af8c → 0x5ac1c`가 선택적 재로드 뒤 0을 반환한다. 바깥 루프 `0x5cf2c` 또는 `0x5d014`에서 이 0은 `0x5d050 → 0x5916c → 0x5cf44`를 탄다. `0x5916c`는 정지 알림과 큐 소진을 처리한다. `0x5cf44–0x5cf54`에서 `[0x00272714] != 0`이고 상태 비트 `0x20`이 꺼져 있으면 `0x56e40`을 부른다. 상태 4에서는 후자가 충족된다. `0x56e40`은 Lock에 쓰인 포인터 슬롯 `0x00b12010`을 지우고 overlay를 숨긴 뒤 overlay·primary·DirectDraw의 `Release`를 호출한다. 이 함수에는 Lock 대상으로의 `Unlock` 호출이 없으며 COM 반환 참조 수도 사용하지 않는다. 이후 `[0x00272714]` 값이 10–14 밖이면 `0x5d4e4 → 0x55a64`의 `0x220810` 정리가 이어진다. 10–14는 `0x5950c → 0x55ed0`의 `0x220868` 경로다.
- **VERIFIED — 순정 ARM STOP 대역.** `0x5cf28`에서 상태 4를 주고 STOP `2`를 전달했다. 화면 상태 0과 1을 재로드 플래그 0과 1에 각각 조합했다. 네 경우 모두 순정 STOP 핸들러와 MAF 정지 꼬리를 실행했다. 화면 상태 0은 `0x56e40`을 건너뛰고, 상태 1은 hide 뒤 COM `Release` 세 번과 네 포인터 슬롯의 초기화를 수행했다. `Release` 대역은 참조가 남도록 1을 반환했다. 시험 결과는 DMB의 호출 순서와 슬롯 상태를 입증하며 실제 DirectDraw 객체 수명은 **UNKNOWN**이다.
- **VERIFIED — 리셋 상태와 부트 결과.** `0x1025784c`는 `RM_RSTST_IVA2`에 W1C 마스크 `0x700`을 쓰고 `RM_RSTCTRL_IVA2` bit 2를 세운다. 이어 제어값 `7`을 쓰고 bit 1을 내린다. `0x102575e8`은 나머지 리셋 비트를 해제하고 `0x10257684`에서 bit 8(`IVA2_SW_RST1`)을 검사한다. bit 8은 DSP 리셋 해제 상태다. 순정 ARM 코드를 모의 MMIO에서 실행해 이 쓰기 순서를 확인했다. bit 8을 끝까지 0으로 유지했을 때 `0x10257698`은 시간 초과를 기록한 뒤 계속 실행했다. 부트 공유 메모리에 `0x5a5a7c7c`를 주입하자 결과는 1이었다. [TI SPRUF98Y §4.5.9.4, 표 4-289 및 4-291](https://www.ti.com/lit/ug/spruf98y/spruf98y.pdf?ts=1732241181555#page=282)
- **UNKNOWN — 기존 입력·출력·DPB의 접근 종료.** IVA2.2의 리셋 범위에는 DSP, 비동기 브리지 일부, MMU 및 비디오 시퀀서가 포함된다. TI는 정상 소프트웨어 리셋 전에 시퀀서와 DSP를 idle 상태에 두는 순서를 제시한다. 분석한 bridge는 `0x1025784c`에서 IVA2 리셋을 직접 요청하며 영상 EDMA 채널 정지·대기나 L3에 이미 제출된 접근의 소진은 관측하지 않는다. 새 근거가 생기면 PID에 따라 선택된 CC의 `CCSTAT`(OMAP35x `0x01c00640`)과 대상 전송의 완료, 마지막 메모리 접근 및 화면 DMA의 표면 참조를 확인해야 한다. 리셋 후 `CCSTAT`의 초기값만으로 리셋 전에 발행된 외부 쓰기를 판정할 수 없다. 핸들 배열의 초기화는 기존 DPB 핸들의 무효화를 보여 주며 이전 DPB 메모리의 반환 시점과 접근 종료는 여전히 미확인이다. [TI SPRUF98Y 표 4-11, §4.5.9.4 및 표 14-327](https://www.ti.com/lit/ug/spruf98y/spruf98y.pdf?ts=1732241181555#page=1990)

## P2. 독립 ARM 테스트 골격

현재 독립 백엔드의 실행 조건은 충족되지 않았다. 공급자 0의 물리 버퍼와 DMB 별칭은 준비 경로가 확인되었으나, 완료 후 CPU 가시성과 실패 이후 DMA/DPB 접근 종료를 동시에 보장하는 순정 호출이 필요하다. 그 전에는 기존 `ce_dsp_frame_lease`의 이벤트 대역과 h264bsd 표시만 실행한다.

**VERIFIED — 구현 준비 판정.** 기존 `ce_dsp_frame_lease`는 응답, 입력 반환, 픽셀 완료, CPU 가시성, 격리 해제를 독립 이벤트로 받을 수 있다. 향후 공급자가 각 이벤트의 근거를 제공하면 이 구조를 확장할 수 있다. 이번에 확인한 STOP·COM `Release`·재시작 성공으로는 `i30_dsp_frame_quiesced`의 조건을 만족시킬 수 없다. 실제 독립 백엔드 구현은 보류했다. DSP UYVY를 연결하려면 검증된 stride·크롭·표면 수명과 함께 기존 I420 크기 검사를 우회하지 않는 명시적 출력 형식 계약이 필요하다.

`src/ce/experiments/ce_dsp_frame_lease.*`는 요청별로 입력과 출력 DMA의 종료를 각각 추적한다. 입력을 재사용하려면 응답·입력 반환·입력 DMA 종료가 모두 필요하다. 출력 DMA 종료와 픽셀 완료 후 CPU 가시성을 받아야 동기식 표시를 시도하며, 출력 없는 요청도 양방향 DMA 종료 전에는 끝낼 수 없다. 타임아웃으로 격리한 버퍼는 공급자가 모든 참조 반환과 두 방향의 전송 종료를 입증해야 해제한다. WinCE ARM 시험에서 순서 오류, 이전 요청 번호, 한쪽만 끝난 격리 해제를 거절하고 DirectDraw에서 GDI로의 표시 폴백을 확인했다. 실험용 계약은 배포 후보의 h264bsd 경로와 독립적이다. [시험과 후보 판정](../../testing/GD13MY_ACCEL_RECOVERY_RESUME.md)

[기존 프레임 비교기](DSP_H264_ADMISSION.md)의 h264bsd I420·UYVY 벡터를 실제 출력이 들어올 때 같은 프레임 순서·크롭·크기로 비교하는 데 쓸 수 있다. 기존 h264bsd의 ARM 표시 회귀에서 320×240, 480×272, 640×360, 800×480 각 3프레임의 BGRA·모의 UYVY·강제 GDI를 통과했다. 비교기 단위 시험 2개도 통과했다. 이번 P2 실행에서 순정 DSP 출력과 비교할 프레임은 얻지 못했다. 실질적인 다음 조건은 픽셀 전송 전체의 PaRAM 완료 모드와 ARM 목적지의 메모리 속성을 연결하고, 오류 뒤에 남은 전송 및 DPB를 정리하는 경로를 입증하는 것이다. 대상 SoC의 `0x01ccfd0c` 레지스터 정의와 .061 WinCE의 출력 표면 매핑·캐시 처리 자료가 이 두 조건을 좁힐 수 있다.

## 재현

기존 .061 사본 `build/recovery/media/stock-diska.img`를 읽기 전용으로 열었다. 순정 DMB SHA-256은 `ef49d83e77d0430510b85d38656550449b144383c1dfaca6faffeedb885d023f`다. Bridge SHA-256은 `4e70275cd88034a63710cf863b663fb29d863811bf717b35a9bd2e70b9f665ae`다. 기존 GNU C64x+ 전체 덤프는 `build/ti-codec-static/gnu-all.txt`, 조사 구간과 ARM 덤프·실행 보고서는 `build/dsp-frame-contract/`에 있다. 실제 차량, 펌웨어 및 DSP를 실행하지 않았다.

```powershell
& "$env:LOCALAPPDATA/i30-phase2-venv/Scripts/python.exe" tools/verify_ce_dsp_frame_lease.py `
  --compiler "$env:LOCALAPPDATA/i30-phase5-tools/arm-gnu-14.2/bin/arm-none-eabi-gcc.exe" `
  --stock-disk build/recovery/media/stock-diska.img `
  --stock-bridge build/ti-codec-static/rom/dsp_bridge.dll `
  --stock-kernel-text build/dsp-frame-contract/kernel.dll.1000.bin `
  --output build/dsp-frame-contract/cache-stop-reset-rerun
python -m unittest discover -s tests -p test_dsp_h264_vectors.py
```

이번 순정 ARM과 기존 lease 시험의 로컬 결과는 `build/dsp-frame-contract/cache-stop-reset/report.json`에 있다. MMIO·OS·COM의 대역과 실제 DSP·EDMA·DSS의 범위를 구분한다.

OAL 등록 추적은 `tools/emulate_gd13my.py --guest-exceptions --empty-mmc --virtual-timer --timer-irq --instructions 5000000 --seconds 13 --trace-oal-attributes`로 재현한다. 산출물은 `build/dsp-frame-contract/oal-callback-boot.json`이다. 에뮬레이터에는 DMB가 실행되는 경우 현재 TTBR/단축 PTE를 읽을 수 있는 `gd13my_arm.translate`가 있다. `IVA2_RAM`과 CM/PRM 레지스터 은행은 매핑되며 `OmapSdMa`는 MMC용이다. C64x+ 실행, IVA2 TPCC/TPTC, L3의 outstanding 접근 및 ARM D-cache 일관성은 모델링 범위 밖이다. 따라서 이 환경에서 리셋 전 실제 채널 상태와 버퍼 접근 종료는 **UNKNOWN**으로 유지한다. 신규 캡처나 해당 동작을 재현하는 모델이 확보되면 선택 CC의 `CCSTAT`, 대상 전송의 최종 완료 및 DDR 접근, 버퍼 재사용 사이의 순서를 확인한다.
