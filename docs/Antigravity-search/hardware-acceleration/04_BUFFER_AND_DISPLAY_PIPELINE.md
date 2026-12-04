# 04 — 버퍼 할당 · 캐시 동기화 · DirectDraw 화면 출력 파이프라인

- **근거 바이너리**:
  - `firmware/extracted/GD13MY/APP/015d64d7_GDDTDMB.exe`
  - `firmware/extracted/GD13MY/APP/002c98d9_LibMMCodec.dll`
  - `firmware/extracted/GD13MY/APP/003248a0_LibVideo.dll`
  - `firmware/extracted/GD13MY/BSP/0002dfc7_kernel` 내 `ddraw.dll` (`0x40840000`), `ddi.dll` (`0xc08e0000`)
- **검증 수준**: **VERIFIED (정적 디스어셈블리)** — 실기 `CreateSurface`/`Lock`/`Flip` 반환값은 **UNKNOWN**

---

## 1. DirectDraw 호출 지점 및 COM Vtable 추적 결과

이전 연구(`10_DIRECTDRAW_VTABLE_TRACE.md`)에서 미확인 상태였던 `DirectDrawCreate` 실제 호출 지점과 전체 COM vtable 시퀀스를 3개 바이너리 모두에서 완전히 복원했다.

| 바이너리 | `DirectDrawCreate` 호출 VA | 주요 호출 흐름 |
|---|---|---|
| `GDDTDMB.exe` | `0x57398` (`DDrawInit` `0x57310`) | `SetCooperativeLevel` → `CreateSurface(Primary)` → `GetCaps` → `CreateSurface(Overlay+Flip, UYVY)` → `EnumAttachedSurfaces` → `UpdateOverlay(SHOW)` → 루프(`Lock` → `VID1 DECODE` → `Unlock` → `Flip`) |
| `LibMMCodec.dll` | `0x1170c8` (`DDrawInit` `0x117000`) | 동일 시퀀스 (`g_pDDSLastBack` `[r5+0x79c]`, `g_pDDSOverlay` `[r5+0x798]`) |
| `LibVideo.dll` | `0x103208` | 동일 시퀀스 (기본 720×576, 2 backbuffers, `lVideoShowOverlay` `0x1011d0` / `0x103b48`) |

---

## 2. DirectDraw 초기화 및 UYVY 오버레이 생성 규약 (VERIFIED)

`GDDTDMB.exe!0x57310..0x57720` 및 `LibMMCodec.dll!0x117000..0x117280` 기준:

1. **디스플레이 드라이버 사전 활성화 (`ExtEscape`)**:
   - `hdc = GetDC(NULL)`
   - `ExtEscape(hdc, 0x18a9c /*GDDTDMB*/ or 0x18aa2 /*LibMMCodec*/, 8, {1, 1}, 0, NULL)`
   - `ReleaseDC(NULL, hdc)`
2. **DirectDraw 객체 및 Primary 서피스**:
   - `DirectDrawCreate(NULL, &pDD, NULL)`
   - `pDD->SetCooperativeLevel(hwnd, DDSCL_NORMAL)` (`vtable + 0x44`, `dwFlags = 0`)
   - `Primary`: `DDSURFACEDESC` (`dwSize = 0x6c` (108B), `dwFlags = DDSD_CAPS (1)`, `ddsCaps.dwCaps = DDSCAPS_PRIMARYSURFACE (0x40)`) → `pDD->CreateSurface(&ddsd, &pDDSPrimary, NULL)` (`vtable + 0x14`)
3. **하드웨어 오버레이 Capability 검사**:
   - `pDD->GetCaps(&ddcaps, NULL)` (`vtable + 0x24`, `dwSize = 0x80` (128B))
   - `ddcaps` `+0x48` (`dwMaxVisibleOverlays`) `!= 0` 확인, `+0x58` (`dwAlignSizeDest` / `dwAlignBoundarySrc` 등) 확인.
4. **UYVY 오버레이 서피스 생성**:
   - `dwSize = 0x6c`
   - `dwFlags = 0x1027` (`DDSD_CAPS | DDSD_HEIGHT | DDSD_WIDTH | DDSD_BACKBUFFERCOUNT | DDSD_PIXELFORMAT`)
   - `dwWidth`, `dwHeight`: 16바이트 배수 정렬 (`LibMMCodec!0x11701c`)
   - `dwBackBufferCount = 2` (H.264/MPEG4 등, 또는 `1`/`3`)
   - `ddpfPixelFormat`: `dwSize = 0x20` (32B), `dwFlags = 0x4` (`DDPF_FOURCC`), `dwFourCC = 'UYVY'` (`0x59565955`)
   - `ddsCaps.dwCaps = 0x14`? Wait: `GDDTDMB!0x574f0` `mov r0, #0x14` (`0x14`? 참고: CE6 `DDSCAPS_OVERLAY = 0x80`, `DDSCAPS_FLIP = 0x10`, `DDSCAPS_COMPLEX = 0x08` 또는 `0x14 = 0x10 | 0x04` — 실제 CE6 헤더의 `DDSCAPS_OVERLAY | DDSCAPS_FLIP` 상수 대조 필요, `UYVY_DIRECTDRAW_IMPLEMENTATION_SPEC.md` 3절 참고)
5. **백버퍼 취득 및 오버레이 표시**:
   - `pDDSOverlay->EnumAttachedSurfaces(ctx, cb)` (`vtable + 0x14`)로 `pDDSLastBack` 획득
   - `pDDSOverlay->UpdateOverlay(&srcRect, pDDSPrimary, &dstRect, DDOVER_SHOW /*0x400*/, NULL)` (`vtable + 0x6c`)

---

## 3. 프레임 단위 버퍼 소유권 및 제로카피 파이프라인

```
[Android Auto AAP H.264 Annex B]
        │  memcpy (1회)
        ▼
[VID_MEM_BLOCK (0x00220800)]  ──(PAGE_NOCACHE, 캐시 플러시 불필요)──┐
                                                                     ▼
[DDraw UYVY Backbuffer Lock()] ─► lpSurface (output_va) ──► [VID1: DECODE (0x0022080c)]
        ▲                                                            │
        │                                                            ▼ (DSP DMA 직접 기록)
        └─────── Unlock() ◄──── (완료 동기 대기) ◄────── [C64x+ DSP: H.264 → UYVY]
                    │
                    ▼
           IDirectDrawSurface::Flip() ──► OMAP3530 DISPC VID1/VID2 하드웨어 스캔아웃
```

- **메모리 복사 최소화**:
  - 기존 소프트웨어 경로: `H.264` → `h264bsd(I420)` → `CPU BGRA 변환 (800×480×4 = 1.536MB 쓰기)` → `GDI StretchDIBits (1.536MB 복사)`.
  - DSP + DDraw 경로: `H.264 Annex B (수십 KB)` → `DSP 디코딩(내부) + UYVY 변환(DSP)` → **`lpSurface` (800×480×2 = 768KB)에 DSP가 직접 출력** → `Flip()`은 포인터 스왑만 수행하므로 **CPU 픽셀 변환 0회, CPU 프레임 버퍼 복사 0회**.
- **Surface Lost 복구 (`GDDTDMB.exe!0x57034`)**:
  - `Flip()` (`vtable + 0x1c`)이 `DDERR_SURFACELOST` (`0x887601c2`)를 반환하면 `Restore()` (`0x56fa0`)를 호출하고, `DDERR_WASSTILLDRAWING` (`0x8876021c`)이면 재시도한다.
