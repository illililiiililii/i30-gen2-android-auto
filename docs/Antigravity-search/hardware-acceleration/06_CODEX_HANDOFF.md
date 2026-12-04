# 06 — Codex 구현 인계 문서 (Hardware Acceleration Handoff)

- **작성일**: 2026-12-04
- **목적**: Codex가 실제 구현 및 실기 검증 프로브를 작성할 때 바로 사용할 수 있는 호출 순서, 확인된 인터페이스, 의사코드 및 남은 검증 게이트 정리.
- **주의**: 본 문서는 정적 역공학 결과이며, **실기 검증 게이트 통과 전까지 기본 배포 경로(BGRA + GDI)를 변경해서는 안 된다.**

---

## 1. 확인된 핵심 인터페이스 요약 (VERIFIED Static)

```c
#define IOCTL_VDEV_MEM_ALLOC   0x00220800u  /* in: 12B VID_MEM_BLOCK, out: 4B status */
#define IOCTL_VDEV_MEM_FREE    0x00220804u  /* in: 12B VID_MEM_BLOCK, out: 4B status */
#define IOCTL_VDEV_VID_DECINIT 0x00220808u  /* in: 556B VID_DEC_REQUEST, out: 4B HRESULT */
#define IOCTL_VDEV_VID_DECODE  0x0022080cu  /* in: 556B VID_DEC_REQUEST, out: 4B HRESULT */
#define IOCTL_VDEV_VID_CLEANUP 0x00220810u  /* in: 556B VID_DEC_REQUEST, out: 4B HRESULT */
#define IOCTL_VDEV_VID_DEINIT  0x0022081cu  /* in: 556B VID_DEC_REQUEST, out: 4B HRESULT */

#define VDEV_CODEC_H264        6u           /* videodev!0x10008664/953c/97d0/9864/ce44 */
#define VDEV_REQ_SIZE          0x22cu       /* 556 bytes */
```

---

## 2. Codex 구현용 호출 순서 및 의사코드 (방식 C: DSP + DDraw UYVY)

### 2.1 초기화 시퀀스

```c
// 1. 디스플레이 드라이버 사전 알림 (필요성 실기 확인 대상)
HDC hdc = GetDC(NULL);
uint32_t esc_in[2] = {1, 1};
ExtEscape(hdc, 0x18a9c, sizeof(esc_in), (LPCSTR)esc_in, 0, NULL); // GDDTDMB: 0x18a9c, LibMMCodec: 0x18aa2
ReleaseDC(NULL, hdc);

// 2. DirectDraw UYVY 오버레이 생성 (800x480)
IDirectDraw *dd = NULL;
IDirectDrawSurface *primary = NULL, *overlay = NULL, *backbuf = NULL;
DirectDrawCreate(NULL, &dd, NULL);
dd->SetCooperativeLevel(hwnd, 0 /* DDSCL_NORMAL */);
// Primary 생성 -> GetCaps(&caps) -> Overlay(800x480, UYVY 'UYVY', BackBuffer=1 or 2) 생성
// EnumAttachedSurfaces로 backbuf 획득 (backbuf == NULL이면 single-buffer로 overlay 자체 Lock)

// 3. Overlay 초기 Lock으로 stride/size 확인 후 Unlock
DDSURFACEDESC ddsd = { .dwSize = sizeof(DDSURFACEDESC) };
overlay->Lock(NULL, &ddsd, DDLOCK_WAITNOTBUSY | DDLOCK_WRITEONLY, NULL);
uint32_t surf_w = ddsd.dwWidth;
uint32_t surf_h = ddsd.dwHeight;
int32_t  pitch  = ddsd.lPitch;
overlay->Unlock(NULL);

// 4. VID1: 오픈 및 입력 비트스트림용 물리 연속 버퍼 할당 (300KB)
HANDLE hVid = CreateFileW(L"VID1:", GENERIC_READ | GENERIC_WRITE, 0, NULL, OPEN_EXISTING, 0, NULL);
VID_MEM_BLOCK in_mem = { 0, 0, 300 * 1024 };
uint32_t io_status = 0x80004005u;
DeviceIoControl(hVid, IOCTL_VDEV_MEM_ALLOC, &in_mem, sizeof(in_mem), &io_status, 4, NULL, NULL);

// 5. VID_DEC_REQUEST 초기화 및 DECINIT 호출
VID_DEC_REQUEST req;
memset(&req, 0, sizeof(req));
req.codec_id      = VDEV_CODEC_H264; // 6
req.width         = 800;
req.height        = 480;
req.surf_width    = surf_w;
req.surf_height   = surf_h;
req.output_stride = (uint32_t)pitch;
DeviceIoControl(hVid, IOCTL_VDEV_VID_DECINIT, &req, sizeof(req), &io_status, 4, NULL, NULL);
// 성공 시 io_status == 0, req.dec_slot_1based (1..16)가 채워짐.
// 실패(예: 0x8007000e Invalid Dimension) 시 즉시 정리 후 h264bsd SW 디코더로 폴백!
```

### 2.2 프레임 디코딩 및 출력 루프

```c
// 입력: Android Auto AAP H.264 Annex B frame (bytes, len)
if (len > in_mem.size) return FALLBACK_OR_ERROR;
memcpy((void *)in_mem.virt_addr, bytes, len); // in_mem은 PAGE_NOCACHE -> 캐시 플러시 불필요

// 출력 서피스 Lock (backbuf 또는 overlay)
DDSURFACEDESC lock_desc = { .dwSize = sizeof(DDSURFACEDESC) };
HRESULT hr = target_surf->Lock(NULL, &lock_desc, DDLOCK_WAITNOTBUSY | DDLOCK_WRITEONLY, NULL);
if (hr == DDERR_SURFACELOST) { target_surf->Restore(); /* 재시도 또는 스킵 */ }

req.input_va      = in_mem.virt_addr;
req.input_len     = len;
req.output_va     = (uint32_t)lock_desc.lpSurface;
req.output_stride = (uint32_t)lock_desc.lPitch;

io_status = 0x80004005u;
BOOL ok = DeviceIoControl(hVid, IOCTL_VDEV_VID_DECODE, &req, sizeof(req), &io_status, 4, NULL, NULL);
target_surf->Unlock(NULL);

if (!ok || (int32_t)io_status < 0) {
    // io_status == 0x80004001 -> Unsupported H.264 Profile
    // io_status == 0x8007000e -> Invalid Dimension
    // 필요 시 SW 폴백
}

// 첫 프레임 또는 표시 시 UpdateOverlay(DDOVER_SHOW), 이후 Flip(NULL, 0)
```

### 2.3 종료 시퀀스

```c
// 1. 오버레이 숨김 및 DirectDraw 해제
overlay->UpdateOverlay(NULL, primary, NULL, DDOVER_HIDE, NULL);
if (backbuf) backbuf->Release();
overlay->Release();
primary->Release();
dd->Release();

// 2. VID1 정리
req.enc_slot_1based = req.dec_slot_1based; // videodev!0x1000b6a8 +0x18c 참조 주의
DeviceIoControl(hVid, IOCTL_VDEV_VID_DEINIT, &req, sizeof(req), &io_status, 4, NULL, NULL);
DeviceIoControl(hVid, IOCTL_VDEV_MEM_FREE, &in_mem, sizeof(in_mem), &io_status, 4, NULL, NULL);
CloseHandle(hVid);
```

---

## 3. 남은 실기 검증 항목 (Codex 첫 번째 실행 과제)

구현 적용 전, 기존 프로젝트 코드와 분리된 **진단 전용 프로브(또는 opt-in 테스트)**로 실기(GD13MY)에서 아래 5가지를 반드시 순서대로 확인해야 한다.

1. **`VID1:` `DECINIT(codec=6, 800, 480)` 성공 여부**:
   - `io_status == 0` 및 `req.dec_slot_1based` 반환 확인 (`0x8007000e` Invalid Dimension 또는 기능 비트 거부 여부 판별).
2. **`DirectDrawCreate` + 800×480 `UYVY` Overlay 생성**:
   - `GetCaps` 결과(`dwMaxVisibleOverlays`), `CreateSurface(800×480, UYVY, backbuffer=0/1/2)` 성공 여부, `Lock`의 `lPitch`·방향(top-down) 확인.
3. **실제 H.264 Baseline Annex B 스트림 1프레임 `DECODE` 검증**:
   - SPS+PPS+IDR 패킷을 `VID1:` `DECODE`에 전달했을 때 `io_status == 0` 반환 및 UYVY 버퍼에 정상 영상이 출력되는지 확인.
4. **30 FPS 처리량 및 안정성 측정**:
   - 실기에서 연속 30fps 입력 시 프레임 타임, 드랍률, 메모리 누수(반복 Open/Close) 측정.
5. **후방카메라(`CAM1:`) 선점 및 복구 검증**:
   - 투사 중 후진 기어 입력 시 `DDOVER_HIDE` / `Release` 후 순정 후방카메라가 정상 표시되고, 후진 해제 후 Android Auto 화면이 복구되는지 확인.
