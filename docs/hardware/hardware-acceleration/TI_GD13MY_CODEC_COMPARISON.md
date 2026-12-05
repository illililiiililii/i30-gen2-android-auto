# GD13MY .061과 TI OMAP35x 코덱 대조

2026-12-05. 기준 커밋은 `f1605c0`이다. 순정 .061 ROM에서 추출한 `dsp_bridge.dll`의 SHA-256은 `4e70275cd88034a63710cf863b663fb29d863811bf717b35a9bd2e70b9f665ae`이다. 아래 DSP 주소는 로드 VA이고, TI 주소는 링크 전 COFF 주소다. 순정 DSP에서 H.264 핸들러, 알고리즘 함수 테이블, 기능 응답 생성 코드를 정적으로 확인했다. 런타임 디코딩, DMA 완료와 버퍼 재사용은 미확인이다.

## P0. 설치 래퍼와 실제 코덱

네 Linux `.bin`은 동일한 343,492바이트의 ELF32 little-endian i386(`e_machine=3`) 런처를 공유한다. 프로그램 헤더는 `0x34`부터 두 개이며 섹션 테이블 오프셋과 개수는 0이다. 첫 `PT_LOAD`는 파일 오프셋 0, VA와 PA `0x00c01000`, 파일 및 메모리 길이 `0x53dc4`, R/X, 정렬 `0x1000`이다. 두 번째는 오프셋 `0x410`, VA와 PA `0x080fb410`, 길이 0, R/W, 정렬 `0x1000`이다. 진입점 `0x00c545c0`은 첫 세그먼트 안에 있다. 파일 `0x78`에는 `UPX!` 표식이 있다. Windows `.exe`는 PE 런처다. 두 형식 모두 끝의 `CRAP0` 및 256바이트 `FILE` 레코드를 사용한다. H.264 디코더 Linux 파일의 연속 레코드는 `0x39a8a0`부터이며 끝 표식은 `0x3a42a0`이다.

각 설치본에서 raw DEFLATE로 `main.tcl`과 선언에 연결된 TAR를 읽었다. Windows와 Linux의 TAR 및 모든 내부 정규 파일 해시가 코덱별로 일치했다. 별도 배포 PDF 8개도 내부 사본과 각각 일치했다. [TI 배포 페이지](https://www.ti.com/tool/OMAP35XCODECS) · [InstallJammer 소스](https://github.com/damoncourtney/installjammer)

| 패키지 | 정규 파일 수 | TAR SHA-256 |
| --- | ---: | --- |
| H.264 Decoder 2.01.007 | 80 | `aeef7adb059f9df7d723a001f92afa52e4e452a69dca1d39cf8961c58bd76bed` |
| H.264 Encoder 2.01.013 | 76 | `f5e11968811ac6319b728b55059e9017b9e18a9448553596e31bae37a9ff3add` |
| MPEG4 Encoder 02.04.00.00 | 75 | `2e7b0895f0689b30439f0a815d870d6aa53a24fd4f8f851ae6c5caf6fe751316` |
| JPEG Encoder 02.01.01.00 | 78 | `909a45703241184e5cdf511835ebedd984652d78dabb6db0a1a4572a19e9ab76` |

실제 코덱은 각 TAR의 `packages/ti/sdo/codecs/*/lib/*.l64P`다. ar 안의 오브젝트에 COFF2 `0xc2`, C6000 대상 ID `0x99`, 코드·데이터·디버그 섹션, 심볼 및 재배치가 있다. H.264 디코더의 `h264vdec_ti_plink.l64P` 멤버는 35개 섹션과 5,387개 COFF 심볼 레코드를 가진다. Linux 런처와 독립된 링크 입력이다. TIFF·PNG 등을 포함한 순정 로드 이미지와 비교할 때는 ROM PE에서 50개 초기화 구간을 복원한다.

로컬 Python으로 ar/COFF2를 읽고 Capstone 5.0.7과 GNU tic6x를 사용했다. GNU 디스어셈블러는 upstream `f76de399e17da60954e3698d3a685db2fc8827e2` 소스를 Windows에서 로컬 빌드했다. C64x+ fetch-packet 헤더와 16비트 압축 명령을 처리한다. 예를 들어 Capstone의 `0x83d91218 → 0x83d8ffc0` 표기는 이 구간에서 틀리며, GNU가 복원한 조건 분기 목적지는 `0x83d908e0`이다. TI 검증 버전은 CGT 6.0.8이다. 공식 7.4.24 Windows 다운로드는 등록 경로에서 HTTP 404가 나왔고, v8 계열은 COFF 도구를 제거했다. [TI COFF 형식](https://www.ti.com/lit/an/spraao8/spraao8.pdf) · [TI 도구 아카이브](https://software-dl.ti.com/codegen/non-esd/downloads/download_archive.htm) · [GNU C6x 디스어셈블러](https://gnu.googlesource.com/binutils-gdb/+/master/opcodes/tic6x-dis.c)

## P1. TI H.264 Decoder 2.01.007 계약

외부 DataSheet·Release Notes 8개 총 35쪽과 내부 가이드 4개를 로컬에서 페이지 단위 텍스트로 추출했다. 디코더는 DataSheet 6쪽, Release Notes 2쪽, SPRUEU5A User Guide 95 PDF쪽이다. 각 비교용 릴리스는 입력 방향이 인코딩이다. H.264 인코더는 Baseline Level 3와 iME, MPEG4 인코더는 Simple Profile과 H.263 Baseline 및 WVGA, JPEG 인코더는 JFIF Baseline sequential을 설명한다. MPEG4·JPEG 릴리스 노트에는 이전 버전의 기록도 있다. 디코드 지원 범위에는 디코더 릴리스의 설명을 적용했다. [SPRS542A](https://software-dl.ti.com/dsps/dsps_public_sw/codecs/OMAP35xx/OMAP35xx_latest/H264_Decoder_OMAP3530_Datasheet_2_01_007.pdf) · [TI 가이드 SPRUEU5A](https://www.ti.com/lit/ug/sprueu5a/sprueu5a.pdf)

| 단계 | 원본 문서·예제 및 바이너리 근거 |
| --- | --- |
| 생성 | `H264VDEC_TI_IH264VDEC`와 `H264VDEC_TI_IALG`는 섹션 6의 `0xf070`을 공유한다. COFF `.cinit`의 `0x92fa8–0x92fd0` 재배치에서 IALG 수명주기와 decode/control 순서를 확인했다. 예제 `ALG_create`는 메모리 요구량을 질의하고 메모리 레코드를 할당한 뒤 초기화한다. `DMAN3_init`과 `DMAN3_grantDmaChannels`가 이어진다. 샘플 리소스 설정은 QDMA 6개, PaRAM 48개다. |
| 호출 | XDM 1.0 `IVIDDEC2`의 `process(handle,inBufs,outBufs,inArgs,outArgs)` 및 `control(handle,id,dynParams,status)`를 쓴다. `IH264VDEC_*` 확장형은 대응 `IVIDDEC2_*` 접두 구조 뒤에 필드를 붙인다. `size` 필드로 해당 ABI를 지정한다. 확장에는 `inputStreamFormat`, `maxDisplayDelay`, NAL 수, 오류 맵과 SEI/VUI 설정이 있다. C6000 COFF 규약에서 process의 다섯 인자는 A4/B4/A6/B6/A8, control의 네 인자는 A4/B4/A6/B6, 32비트 반환은 A4다. COFF의 process와 control은 각각 섹션 17 `0xc6c0` 및 섹션 18 `0xdce0`이다. |
| 입력 | Guide 1.2 및 3.3은 시작 코드가 있는 byte stream과 첫 IDR을 설명한다. 확장 구조체는 NAL 단위 모드도 구분한다. 테스트 앱의 `bytesConsumed`와 상태를 읽어 다음 입력 경계를 잡는다. DataSheet는 한 프레임 분량 또는 해당 레벨의 CPB 분량을 요구한다. |
| 출력과 수명 | `XDM_SETPARAMS`, `XDM_GETBUFINFO`로 모드와 최소 버퍼 요구량을 읽고, 해상도 변경 시 재질의한다. `inputID`로 버퍼를 추적한다. `displayBufs/outputID[]`는 표시 가능한 결과이고 `freeBufID[]`가 알고리즘의 반환을 알린다. 표시 사용을 끝낸 뒤에만 재사용한다. 출력은 YUV420 planar 또는 little-endian YUV422 interleaved다. |
| DMA 및 캐시 | Guide 3.3의 테스트 흐름은 입력 invalidate 및 출력 writeback/invalidate를 설명한다. 제공된 `TestAppDecoder.c:683`에는 전체 캐시 writeback/invalidate가 있다. 출력 구간별 호출은 샘플의 조건부 경로다. COFF decode 재배치에 `QDMA_open/close`와 iVLCD frame init/exit가 있고, 별도 IDMA3 테이블에 채널 등록 함수가 있다. Release Notes의 SDOCM00051482는 iLF가 릴리스에서 사용되지 않는다고 명시한다. 초기화 심볼만으로 실제 iLF 사용을 판정할 수 없다. 이 코덱 자료에는 GD13MY의 ARM 픽셀 완료 이벤트 계약이 없다. |
| 오류와 종료 | `process/control` 반환값 및 `extendedError`의 XDM 비트와 코덱 세부 코드를 함께 해석한다. `XDM_FLUSH` 경로로 출력 대기 프레임 및 반환 ID를 처리하고 DMA 채널을 release/exit한 뒤 ALG 자원을 반환한다. Release Notes의 SDOCM00056012는 720×576 한도로 구성했을 때 848×480 입력의 fatal 오류 누락을 수정했다. 1 MB 입력, 일부 인위적 스트림, 프레임 스킵에 알려진 문제가 있다. |

[C6000 COFF 호출 규약](https://www.ti.com/lit/ug/spru187u/spru187u.pdf#page=197) · [TI IVIDDEC2 인자 정의](https://software-dl.ti.com/dsps/dsps_public_sw/sdo_sb/targetcontent/ce/2_26_01_09/exports/codec_engine_2_26_01_09/docs/html/viddec2_8h.html)

## P2. 순정 .061의 H.264 등록 및 처리

| 확인 수준 | 근거 |
| --- | --- |
| **VERIFIED** 명령 디스패치 | `0x83d91380–0x83d91390`이 요청 첫 halfword를 읽어 분기 트리로 보낸다. `0x83d91210–0x83d91224`는 `0x0802`를 `0x83d908e0`, `0x0803`을 `0x83d90ac4`로 보낸다. 각 분기가 순정 H.264 초기화·디코드 로그를 직접 참조한다. 초기화는 `0x83f09d60`, 프레임은 `0x83d90b98 → 0x83f07fa0`을 호출한다. DMB의 ARM 타입 6 호출 경로와 일치한다. |
| **VERIFIED** ARM과 DSP가 공유하는 기능 응답 | `videodev!0x1000d9e4–0x1000d9f0`에서 전송용 명령 `0x0a00`과 길이 4를 넣는다. `0x1000ab90–0x1000abac`의 `0x3c`는 응답 버퍼 길이다. `dsp_bridge!0x10255990–0x10255998`도 실제 입력의 `0x0a00`을 검사한다. DSP `0x83d91ba4–0x83d91ba8`은 해당 요청을 `0x83d913c8`로 보낸다. 응답을 보내는 `0x83d9164c`의 포인터는 `SP+520`이다. 이 기준 `+4`에 버전 6.2.61(`SP+524`), `+12`에 비트 0, 3–8, 13, 15–17을 고정으로 세운 `0x0003a1f9`(`SP+532`)가 저장된다. ARM bridge `0x102563e0–0x1025640c`가 응답 본문을 복사한다. `videodev` 파서의 원본 객체에 8바이트 앞부분이 있어 서로 `+0x0c/+0x14`에 대응한다. 타입 6 마스크 `0x000c1001`과의 교집합은 `1`이다. |
| **VERIFIED** 알고리즘 등록 데이터 | DSP `0x83ed6bc0` 레코드가 초기화하는 런타임 테이블 `0x83d3509c`를 확인했다. `0x83f09450 → 0x83f22620`은 테이블의 `+0x20`/`+0x18` 수명주기 슬롯을 호출하고 성공 시 객체 첫 포인터에 이 테이블을 기록한다. `0x83f09470`이 핸들을 배열에 저장한다. 프레임 래퍼 `0x83f08218 → 0x83f225e8`의 테이블 `+0x30`은 로드 이미지의 실행 코드 `0x83e28e60`으로 해석된다. 이후 `0x83f08994`가 사용하는 `+0x38`은 `0x83e28e40`의 즉시 반환 슬롯이다. 공식 코덱의 process/control 슬롯은 `+0x24/+0x28`이므로 테이블과 호출 ABI를 직접 대체할 수 없다. |
| **VERIFIED** 반환·오류의 일부 | DSP `0x83f08288–0x83f08298`은 결과 `0x076d`를 쓰고, ARM `0x10009c10`이 H.264 프로파일 거부로 해석한다. 다른 실패 경로 `0x83f082bc–0x83f082e0`은 `0x076e`를 쓰고 출력 값 하나를 0으로 비운다. 실제 의미와 복구 조건까지 확인된 코드는 `0x076d`의 ARM 해석이다. 공통 응답 처리 `0x83d91258–0x83d912ec`은 보조 호출을 조건부 실행하고 응답 비트 14를 세운다. ARM bridge의 10초 대기 실패 분기는 별도로 존재한다. |
| **UNKNOWN** 픽셀 DMA·회수 | `0x83d90bb0`의 직접 대상 `0x83d8b030`은 즉시 반환한다. 이 호출을 픽셀 DMA 완료로 볼 수 없다. 공통 경로 `0x83d912c4–0x83d912e0`은 상태 halfword를 폴링한다. 응답 복사 경로 `0x83d995e4 → 0x83d9b820`은 L2 writeback/invalidate 블록 레지스터 `0x01844010/0x01844014`에 주소와 워드 수를 쓴다. 이 호출의 대상은 응답용 공유 버퍼이며 픽셀 DMA 완료·픽셀 캐시 가시성은 미확인이다. ARM DEC_DEINIT `0x220810`의 슬롯 정리는 기존 정적 근거가 있다. DSP 내부 해제 대상·DMA 중단 후 회수·타임아웃 뒤 수명은 계속 미확인이다. |

### 공식 COFF와 순정 바이너리 비교

각 COFF 코드 섹션에서 재배치가 걸친 워드와 서로 다른 바이트가 12개 미만인 창을 빼고, 4바이트 간격으로 32바이트 창을 검사했다. 순정 50개 구간에서 유일하게 나타난 바이트열의 연속 범위를 출력했다. 비교는 모든 순정 구간을 대상으로 하므로 데이터 오탐을 포함할 수 있다.

| TI 라이브러리 | 코드 바이트 | 검사 창 | 순정 단일 위치 일치 창 | 최장 연속 일치 |
| --- | ---: | ---: | ---: | ---: |
| `h264vdec_ti.l64P` | 580,512 | 69,152 | 26 | 40 B |
| `h264venc_ti.l64P` | 277,600 | 41,926 | 13 | 40 B |
| `mp4venc_ti.l64P` | 174,752 | 36,260 | 11 | 52 B |
| `dmjpge_tigem.l64P` | 45,664 | 9,465 | 0 | 0 B |

공식 디코더의 process/control 섹션에 순정 일치 창은 0개였다. 디코더의 40바이트 최대 일치는 서로 다른 TI 주소 세 곳에서 같은 순정 VA `0x83e2b130`을 가리키는 짧은 코드 조각이다. 인코더와 MPEG4에도 비슷한 크기의 일치가 있고, 표준 alpha/beta 테이블은 순정과 두 TI H.264 라이브러리에서 각각 52바이트 전부 일치한다. MPEG4/JPEG 인코더에서는 해당 테이블 바이트가 검출되지 않았다. 이 비교에서 확인한 공통 부분은 H.264 표준 데이터와 짧은 코드 조각이다. 순정 H.264 고유 실행 근거는 명령, 런타임 테이블 초기화, 간접 처리 함수의 연결에 있다. 컴파일러·링크 배치가 다른 빌드의 계보는 이 비교로 확정할 수 없다.

## 별도 확인. Google Android Auto 실폰 스트림

D: 프로젝트, Codex 작업 경로, 로컬 `i30-gd13my` 아래에서 비트스트림·캡처 후보를 검색했다. 30분 기준 세션의 `build/phone-retest-reference-20261205-105136-157/`에는 렌더링 패킷 카운터, 게스트 틱, USB·직렬 로그가 있다. 원본 영상 ES와 타임스탬프를 보존한 캡처는 찾지 못했다. 합성 벡터와 TI 샘플은 출처를 확인했다. 실폰의 SPS/PPS, 프로파일·레벨·코딩 및 표시 해상도·실제 FPS·비트레이트·참조 프레임 수는 미확인이다. 이전 렌더링 성공 시 프로젝트의 Baseline 및 크기 검사를 통과한 정황은 있지만, 정확한 값은 원본이 있어야 복원할 수 있다. 확보 시 Annex B 입력을 `ffprobe` 스트림·프레임·패킷 결과와 FFmpeg `trace_headers`의 SPS/PPS 필드로 대조한다. 비트레이트와 실제 FPS는 원래 수신 시각이나 컨테이너 타임스탬프를 사용한다. [실폰 관측 기록](../../testing/GD13MY_PHYSICAL_INTEGRATION_AA35886.md)

## 별도 확인. 영상 협상 및 레벨

- CE `src/ce/ce_aa_tls.c:1636`은 서비스 3에 H.264 Baseline(`available_type=3`), 해상도 enum 1(800×480), fps enum 2(30), density 160을 한 구성으로 광고한다. `ce_aa_projection.c:932`의 SETUP은 동일 코덱을 요구하며 구성 인덱스 0을 수락한다. Python `src/i30_receiver/protocol.py:276`도 800×480/30을 광고한다.
- 저장된 `aasdk.pb`의 `VideoConfiguration`에는 해상도, 30/60 fps, margins, density, 코덱 종류 필드가 있다. 이 스키마에서 800×480이 가장 작은 해상도이며 25fps, 720×480, H.264 level, 참조 프레임 수, 비트레이트를 직접 광고할 필드는 없다. margins는 SPS의 코딩 크기를 바꾸는 계약이 확인되지 않았다. 현재 수신기는 800×480/30 Baseline을 요청할 수 있다. TI 또는 순정 DSP에 맞는 비트스트림을 강제하는 기능은 확인되지 않았다.
- H.264 Annex A Level 3.0의 MaxFS는 1,620 MB/frame, MaxMBPS는 40,500 MB/s, MaxDpbMbs는 8,100이다. 800×480은 1,500 MB/frame이며 초당 30프레임이면 45,000 MB/s, 27프레임이면 40,500 MB/s다. 864×480/30은 1,620 MB/frame 및 48,600 MB/s다. 실제 SPS의 코딩 크기, 주기, DPB 소요량도 확인해야 한다. [ITU-T H.264 Annex A](https://www.itu.int/dms_pubrec/itu-t/rec/h/T-REC-H.264-201704-S%21%21TOC-HTM-E.htm) · [FFmpeg Annex A 한도 표](https://github.com/FFmpeg/FFmpeg/blob/master/libavcodec/h264_levels.c)
- SPRS542A 표 2–3은 OMAP3530 EVM 350 MHz 및 명시된 캐시 구성에서 `call_log.h264n` 864×480, 1.4 Mbps, 4MV의 프레임당 사이클을 30fps로 환산한다. 평균/피크는 422i 191/270 MCPS, 420p 192/272 MCPS다. 854×480 10 Mbps 샘플의 422i는 365/562 MCPS였다. WVGA 계측 범위와 Level 3.0 한도는 각각 적용하며 TI 샘플 값으로 GD13MY 처리량을 추정하지 않았다. [SPRS542A 표 2–3](https://software-dl.ti.com/dsps/dsps_public_sw/codecs/OMAP35xx/OMAP35xx_latest/H264_Decoder_OMAP3530_Datasheet_2_01_007.pdf#page=2)

## P3. 활용 판정

| 경로 | 이 연구에서 확인한 범위 | 남은 선행 조건 |
| --- | --- | --- |
| 순정 DSP 재사용 | 기능 비트, 타입 6 초기화 및 처리 코드, 정적 함수 테이블까지 확인 | 순정 스트림에서의 출력 포맷과 DMA 완료, 캐시 동기화, 참조·표시 버퍼 소유권 및 실패 후 반환. 현 단계에선 기존 승인 범위의 오프라인 정적 분석만 가능하다. |
| TI 공식 디코더 | 코덱 오브젝트, 헤더, 개별 동작 API, 테스트 앱과 골든 출력 확보 | 동일 ABI를 링크할 COFF 지원 CGT, 테스트 프로젝트가 참조하는 XDAIS/XDM 헤더, DSP/BIOS 5.32.02와 Framework Components 2.20.00.15의 DMAN3/IDMA3, `bcache.h` 및 대상 메모리 맵. 에뮬레이터에서 네이티브 라이브러리를 실행하려면 C64x+ 실행 및 iVLCD/QDMA와 캐시 모델이 필요하다. 순정 ARM 556바이트 IOCTL과는 바로 연결되지 않는다. |
| 기존 소프트웨어 | PC PyAV 디코더가 TI의 `davincieffect_qcif_192kbps.264`를 176×144 I420 30프레임으로 디코드했다. 행 패딩을 제외한 전체 1,140,480바이트가 TI 참조와 일치했다(SHA-256 `a310d7d1dfa5df4b59c341ba7b3741f60173d4a478fba88befdb1d51c2c7a340`). | 현재 Android Auto 경로를 유지할 수 있다. 골든 벡터 결과는 PC 소프트웨어 경로에 한정된다. |

현재의 독립 PC 디코딩은 기존 소프트웨어와 공개 API로 검증할 수 있다. 순정 DSP를 호출하는 독립 PC/WinCE 구현은 버퍼 및 종료 계약이 확인되기 전까지 보류한다. WinCE DVSDK/BSP 없이 추출과 정적 비교를 완료했다. 확인할 자료는 위 TI 링크 재현에 필요한 정확한 헤더·라이브러리, 순정 ARM→DSP 응답과 픽셀 완료가 함께 기록된 기존 트레이스, AAP 복호화 뒤의 실폰 영상과 시각 정보다. 실제 내비게이션이나 DSP를 실행하거나 변경하는 작업은 이번 검증에 포함되지 않았다.

[C64x+ Megamodule 캐시 레지스터](https://www.ti.com/lit/ug/spru871k/spru871k.pdf)

## 재현

프로젝트 루트에서 실행한다. 추출기의 출력 경로는 새 디렉터리를 사용한다. 모든 원본, 덤프, GNU 빌드와 PDF 전문 텍스트는 로컬 자료로만 관리한다.

```powershell
$py = "$env:LOCALAPPDATA/i30-phase2-venv/Scripts/python.exe"
$r = 'build/ti-codec-replay'
New-Item -ItemType Directory $r | Out-Null
foreach ($f in (Get-ChildItem D:/TI-DSP-Research -File | Where-Object Extension -in '.bin','.exe')) {
    $label = $f.BaseName + '-' + $f.Extension.Substring(1)
    & $py tools/extract_ti_omap35x_codecs.py $f.FullName "$r/$label" > "$r/$label.json"
    if ($LASTEXITCODE) { throw "Extraction failed for $label" }
}
& $py -c "import sys; from pathlib import Path; sys.path.insert(0,'tools'); from phase1_rom import collect; collect(Path('firmware/extracted/GD13MY/BSP/0002dfc7_kernel').read_bytes(),Path('build/ti-codec-replay/rom'))"
$libs = Get-ChildItem "$r/*-bin" -Recurse -Filter *.l64P | ForEach-Object FullName
& $py tools/compare_ti_gd13my_dsp.py "$r/rom/dsp_bridge.dll" $libs > "$r/compare.json"
```

새 폴더에서 8개 설치본의 추출과 4개 라이브러리의 비교를 재실행해 결과가 일치했다. 꼬리 잘림과 압축 본문 훼손도 거부했다. DSP 벡터 단위 시험 2개와 PC 영상 시험 3개가 통과했다. PC zipapp은 저장소의 기존 protobuf descriptor를 사용해 패키징했고 TLS·영상 디코드·터치 모의 세션을 검증했다.

로컬 검증 경로는 `build/ti-codec-static/`이며 비교 JSON과 GNU 명령 덤프 `oem-dispatch-gnu.txt`, `oem-decode-gnu.txt`, `gnu-all.txt`를 보관한다. Serena, Code Review Graph, RTK, Ponytail, Caveman은 이 세션의 CLI와 제공 도구에서 확인되지 않았다.
