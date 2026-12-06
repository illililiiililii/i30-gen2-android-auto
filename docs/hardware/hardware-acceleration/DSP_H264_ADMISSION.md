# GD13MY DSP H.264 실행 조건

기준은 `c9fe165`와 GD13MY .061이다. 기존 연구의 [DMB 호출 규약](../../Antigravity-search/hardware-acceleration/03_DRIVER_CALL_CONTRACT.md), [ABI 상태](DSP_IOCTL_ABI.md), [DSP 펌웨어 판별](GD13MY_DSP_PAYLOAD.md)에서 미해결인 완료와 종료 구간을 좁혀 확인했다.

[후속 정적 대조](TI_GD13MY_CODEC_COMPARISON.md)에서 순정 `0x0a00`의 기능 비트 생성과 `0x0802/0x0803`의 H.264 알고리즘 경로를 확인했다. 아래 준비는 런타임 버퍼 계약 검증 전 상태를 기록한다.

## 정적 근거와 실행 제한

| 단계 | 원본에서 확인 | 미확인 |
| --- | --- | --- |
| 초기화 | DMB `0x57fa4` → `0x5587c`. `VID1:`의 DECINIT는 556바이트 요청과 4바이트 상태를 쓰고 드라이버는 일반 디코더 슬롯을 `+0x74`로 돌려준다. 타입 6의 진입 조건에는 실제 DSP 버전 응답의 기능 비트가 필요하다. | 이 단말의 실제 H.264 기능 응답, 지원 프로파일, 모든 요청 필드와 부분 실패 때의 상태 |
| 디코딩 | DMB `0x5b974` → `0x55958`. 드라이버는 입력 및 출력 주소를 변환하고 상태 DWORD와 요청 내부 응답 필드를 별도로 갱신한다. `dsp_bridge!0x10255a24`에서 대기 결과가 1일 때 응답을 읽으며 `0x1025639c`는 응답 플래그 `0x4000`을 검사하고 명령 응답을 복사한다. | 이 완료가 픽셀 DMA까지 보장하는지, 타임아웃 뒤 DMA가 멈추는지, 출력 형식·피치·가시 크롭·표시 순서 |
| 버퍼와 캐시 | 기존 정적 근거에는 특정 드라이버 할당 경로의 비캐시 매핑과 디코드 주소 변환이 있다. Bridge의 명령·응답 복사와 영상 픽셀은 별도 경계다. | 실제 H.264 입력의 재사용 시점, 출력 버퍼의 획득·반납 책임, 캐시/배리어와 잠금 해제 순서 |
| 종료 | DMB의 `0x524c0`–`0x524d4`에서 기존 메모리 해제 래퍼 → `0x220810` CLEANUP 래퍼 → `0x22081c` 래퍼 → 별도 종료 호출이 이어진다. `videodev!0x1000b2a4`는 `+0x74`로 디코더 테이블 `+0x4c`에 접근하고 정상 경로의 `0x1000b398`에서 슬롯을 비운다. `0x1000b6a8`은 별도 `+0x18c` / 테이블 `+0x10c`를 본다. | 활성 DMA, 초기화 도중 실패 및 타임아웃 이후 각각의 안전한 해제 순서. `VID_Close`의 확인 구간은 핸들 문맥을 정리하며 디코더 슬롯이나 DMA 반환을 보장할 근거가 없다. |

로컬 결과는 `build/dsp-contract-c9fe165/`에 있다. ROM에서 추출한 드라이버 두 파일의 SHA-256을 기존 근거와 일치시켰고 순정 APP 사본의 `/Application/Tdmb/GDDTDMB.exe` SHA-256은 `ef49d83e77d0430510b85d38656550449b144383c1dfaca6faffeedb885d023f`다. DMB에서 관측한 종료 순서를 Android Auto용 H.264 호출 계약에 적용하는 단계는 보류한다.

## 독립 CE ARM 진단과 영상 비교

`i30-dsp-sdk-probe.exe --admission`은 CE SDK Device Manager에서 `VID1:`과 `DSP1:` 등록을 확인하고 각 검색 핸들을 즉시 `FindClose`한다. 반환은 조회 실패 1, 검색 핸들 반환 실패 2, 두 등록이 확인됐으나 디코딩이 잠긴 상태 3, 잘못된 옵션 4다. 인자 없는 기존 모드는 `VID1:` 조회 성공 시 0이다. 독립 빌드의 import는 Device Manager와 필요한 CRT·로그 함수 허용 목록으로 검사한다. [Microsoft 장치 등록 조회](https://learn.microsoft.com/en-us/previous-versions/windows/embedded/aa447798(v=msdn.10))

```powershell
$py = "$env:LOCALAPPDATA/i30-phase2-venv/Scripts/python.exe"
& $py tools/build_ce_sdk_probes.py build --dsp-only --sdk build/integration-tools/ce6-sdk/Toradex_CE600 --ce-tools build/integration-tools/vs2008-tools/VC/ce --output build/dsp-admission-check
& $py tools/verify_ce_dsp_admission.py build/dsp-admission-check
& $py tools/verify_dsp_h264_vectors.py prepare --size 320x240 --output build/dsp-vector-320
& $py tools/verify_dsp_h264_vectors.py compare build/dsp-vector-320 build/dsp-vector-320/reference.i420 --format i420
```

벡터 폴더에는 Annex B H.264 입력, 소프트웨어 기준 `reference.i420`, 표시 순서별 SHA-256을 담은 `vector.json`이 생성된다. 320×240, 480×272, 640×360, 800×480에서 각각 네 프레임을 검증했다. 추후 승인된 캡처는 동일 순서의 촘촘한 I420을 비교하거나, 포맷·stride가 확인된 UYVY에 `--format uyvy --pitch <bytes>`를 사용한다. UYVY 비교는 I420 크로마를 두 행에 복제하는 기준으로 행 패딩을 제외한다. 출력 변환 방식이 다르면 픽셀 차이의 원인을 별도 확인한다.

`build/dsp-admission-ce/abi.json`에서 ARM/Thumb CE 6.0 및 ROM import를 확인했다. 링크 결과에 대한 ARM 호출 대역 7개에서 조회 및 반환 성공·실패, 두 장치가 등록된 경우에도 디코딩 거부를 검증했다. 프레임 비교 단위 시험 2개, 기준 I420·패딩 UYVY 각 16프레임과 순서·길이 오류 검출 시험을 통과했다. 하드웨어가 만든 프레임은 아직 확보되지 않았다.

## Android Auto 연결 및 재개

- 빌드 기본 `--video-decoder h264bsd`는 기존 수신 경로다. `--video-decoder dsp`로 순정 VID1을 실제 호출하는 별도 실험 후보를 빌드할 수 있다. 실험 후보의 장치 호출·실패 격리·h264bsd 전환 시험과 실기 제한을 기록했다. [DSP 실험 후보](../../testing/GD13MY_VID1_EXPERIMENT.md)
- 향후 소유권이 반환돼 CPU가 읽을 수 있는 프레임만 `I30VideoGeometry`와 함께 `ce_aa_video.c`의 기존 출력 경로에 전달한다. 촘촘한 I420은 Y·Cb·Cr 순서이며 크롭을 명시한다. GDI는 기존 변환 경로, DirectDraw는 기존 동기 `present_yuv` 경계로 전달한다. SDK Surface의 Lock 메모리를 DSP에 빌려주는 방식은 별도의 소유권과 완료 근거가 필요하다. 폴백 전환 시 새 h264bsd 상태에 SPS/PPS 및 IDR부터 공급한다.
- 재개 지점은 순정 지원 영상의 자연스러운 초기화에서 `videodev!0x1000da38`에 도달한 `0x0a00` 응답 객체의 앞 64바이트와 정상 슬롯 종료를 수동 관측하는 것이다. [기존 응답 수집과 해석 절차](GD13MY_DSP_PAYLOAD.md)를 재사용한다. 입력·출력 소유권 및 타임아웃 뒤 DMA 정지를 증명한 다음 독립 H.264 디코딩을 구현하고, 위 표준 벡터의 프레임 비교, 오류·종료, 소프트웨어 폴백 및 두 출력 연결 순으로 검증한다.
