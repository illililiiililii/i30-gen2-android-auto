# 01 — 순정 지도(`GDdNavi.exe`) 그래픽 가속 역공학 분석

- **분석 대상**: `firmware/extracted/GD13MY/APP/00d12869_GDdNavi.exe` (ImageBase `0x00010000`, EntryPoint `0x00284438`)
- **연관 ROM 모듈** (`firmware/extracted/GD13MY/BSP/0002dfc7_kernel` 내장): `ddi.dll` (`0xc08e0000`), `libGLES_CM.dll`, `libimgegl.dll` (`0x40a00000`), `srvkm.dll` (`0xc0770000`), `srvclum.dll`
- **검증 수준**: **VERIFIED (정적 PE/디스어셈블리)** — 실기 성능/프레임 타임은 **UNKNOWN**

---

## 1. 핵심 결론

1. **순정 지도(`GDdNavi.exe`)는 실제로 PowerVR SGX 하드웨어 가속(OpenGL ES 1.1 CM + EGL)을 사용한다.**
   - `libGLES_CM.dll`에서 총 **53개** 함수를 ordinal로 임포트한다 (EGL 9개 + OpenGL ES 44개).
   - `DDRAW.dll`(`DirectDrawCreate`)이나 `VID1:`(`DeviceIoControl`)은 **전혀 임포트하지 않는다**.
2. **3D 지도 + 2D UI 하이브리드 구조**다.
   - 3D 지도 렌더링: `GDdNavi.exe` → `libGLES_CM.dll` → `libimgegl.dll` (`SGXCreateRenderContext`, `SGXAddRenderTarget`, `IMGeglSwapBuffers`) → `srvclum.dll` / `srvkm.dll` (`PVRSRVKM`, `SGX ISR`) → `ddi.dll` (`DC_OMAPSGXDDGPE`).
   - 2D UI/텍스트/비트맵 오버레이: `COREDLL.dll` GDI (`CreateDIBSection`, `BitBlt`, `SetDIBitsToDevice`, `ExtTextOutW`, `DrawTextW`) 사용.
3. **Android Auto 화면 출력 경로로의 재사용 가능성**:
   - **EGL/GLES 텍스처 쿼드 방식**(`glTexImage2D`/`glTexSubImage2D` + `eglSwapBuffers`)은 기술적으로 가능하나, 800×480 텍스처 업로드(512×512 또는 1024×512 패딩 필요, RGB565 기준)와 순정 지도가 이미 SGX 컨텍스트를 점유하는 동안의 **동시 SGX 컨텍스트/메모리 경합**이 미검증이다.
   - 영상 출력 전용으로는 순정 지도 경로(SGX)보다 순정 DMB/동영상 경로(`DDRAW.dll` UYVY 하드웨어 오버레이, [04_BUFFER_AND_DISPLAY_PIPELINE.md](04_BUFFER_AND_DISPLAY_PIPELINE.md))가 하드웨어 색공간 변환(UYVY→RGB)과 제로카피 측면에서 훨씬 유리하다.

---

## 2. Import 및 드라이버 계층 근거 (VERIFIED)

### 2.1 `GDdNavi.exe` 그래픽 관련 Import 요약

| DLL | 임포트 수 | 주요 심볼 / Ordinal | IAT 범위 |
|---|---:|---|---|
| `libGLES_CM.dll` | 53 | `eglGetDisplay`(14), `eglInitialize`(17), `eglGetConfigs`(10), `eglChooseConfig`(1), `eglCreateContext`(3), `eglCreateWindowSurface`(6), `eglMakeCurrent`(18), `eglSwapBuffers`(22), `eglGetError`(15) + `gl*` 44개 (`glTexImage2D`(124), `glTexSubImage2D`(127), `glCompressedTexImage2D`(42), `glReadPixels`(107), `glDrawArrays`(54), `glDrawElements`(55) 등) | `0x3274a4`–`0x327574` |
| `COREDLL.dll` (GDI/Win) | 246 중 GDI/Window 다수 | `GetDC`(262), `ReleaseDC`(263), `BeginPaint`(260), `EndPaint`(261), `CreateCompatibleDC`(910), `CreateDIBSection`(90), `BitBlt`(903), `SetDIBitsToDevice`(1726), `ExtTextOutW`(896), `DrawTextW`(945) | `0x327000`–`0x3273d4` |
| `DDRAW.dll` | 0 | 임포트 없음 | — |

### 2.2 ROM 디스플레이/SGX 드라이버 구조

`0002dfc7_kernel` 내부 모듈 추출 분석:
- **`ddi.dll`** (base `0xc08e0000`, entry `0x2ee1c`):
  - Exports: `DisplayInit` (`0x38c0`), `DrvEnableDriver` (`0x391c`), `HALInit` (`0x1116c`).
  - 내부 문자열: `DC_OMAPSGXDDGPE`, `PVRGetDisplayClassJTable`, `YV12`, `YUY2`, `UYVY`, `YUYV`.
  - TI OMAP3530 DSS/DISPC + PowerVR SGX DDGPE 통합 디스플레이 드라이버로 확인됨.
- **`libimgegl.dll`** (base `0x40a00000`, entry `0xa68c`):
  - Exports: `IMGegl*` 34개 + `KEGL*` 10개 (`KEGLGetDrawableParameters`, `KEGLCreateRenderSurface`, `KEGLDestroyRenderSurface` 등).
  - 내부 문자열: `SGXCreateTransferContext`, `SGXCreateRenderContext`, `SGXDestroyTransferContext`, `SGXAddRenderTarget`, `SGXRemoveRenderTarget`, `IMGeglSwapBuffers`, `IMGeglSwapInterval`.
- **`srvkm.dll`** (base `0xc0770000`, entry `0xfc38`):
  - 내부 문자열: `PVRSRVKM`, `SGX revision `, `SGX ISR`, `PVRGetBufferClassJTable`, `PVRSRV_GLOBAL_EVENTOBJECT`.

---

## 3. 하드웨어 가속 초기화 · 렌더링 · 종료 순서

### 3.1 EGL/GLES 초기화 함수 (`GDdNavi.exe!0x17e084`)

`0x17e084`에서 단일 함수 내에 전체 EGL 초기화가 구현되어 있다.

```arm
0x17e0a8: ldr  r0, [r3, #0xde8]   ; r0 = [r7 + 0x191de8] (HWND)
0x17e0ac: bl   #0x283fc8          ; COREDLL!GetDC(hwnd) (IAT 0x327068)
0x17e0b0: bl   #0x29c544          ; libGLES_CM!eglGetDisplay(hdc) (ord 14)
0x17e0d0: str  lr, [r3, #0x6f8]   ; [r7 + 0x1926f8] = EGLDisplay
0x17e0d4: bl   #0x29c4a4          ; libGLES_CM!eglInitialize(dpy, &major, &minor) (ord 17)
0x17e110: bl   #0x29c474          ; libGLES_CM!eglGetConfigs(dpy, NULL, 0, &num) (ord 10)
0x17e13c: ldr  r1, [pc, #0x178]   ; 0x2fe620 (attrib_list)
0x17e14c: bl   #0x29c4b4          ; libGLES_CM!eglChooseConfig(dpy, attrib_list, &cfg, 1, &num) (ord 1)
0x17e170: bl   #0x29c524          ; libGLES_CM!eglCreateContext(dpy, cfg, NULL, NULL) (ord 3)
0x17e178: str  r0, [r3, #0x700]   ; [r7 + 0x192700] = EGLContext
0x17e190: ldr  r2, [r3, #0xdf4]   ; hwnd2 = [r7 + 0x191df4]
0x17e1a0: bl   #0x29c504          ; libGLES_CM!eglCreateWindowSurface(dpy, cfg, hwnd2, NULL) (ord 6)
0x17e1ac: str  r1, [r3, #0x704]   ; [r7 + 0x192704] = EGLSurface
0x17e1c8: bl   #0x29c494          ; libGLES_CM!eglMakeCurrent(dpy, surf, surf, ctx) (ord 18)
0x17e1e0: mov  r2, #0x320         ; 800
0x17e1e4: mov  r3, #0x1e0         ; 480
```

`0x2fe620`의 `eglChooseConfig` 속성 배열 (VERIFIED):
- `0x3024` (`EGL_RED_SIZE`) = `5`
- `0x3023` (`EGL_GREEN_SIZE`) = `6`
- `0x3022` (`EGL_BLUE_SIZE`) = `5`
- `0x3021` (`EGL_ALPHA_SIZE`) = `-1` (`EGL_DONT_CARE`)
- `0x3032` (`EGL_SAMPLE_BUFFERS`) = `1`
- `0x3025` (`EGL_DEPTH_SIZE`) = `16` (`0x10`)
- `0x3026` (`EGL_STENCIL_SIZE`) = `-1`
- `0x3033` (`EGL_SURFACE_TYPE`) = `4` (`EGL_WINDOW_BIT`)

### 3.2 화면 버퍼 생성 · 출력 · 합성 방식

- **3D 지도 버퍼**: `eglCreateWindowSurface`로 `800×480` RGB565 윈도우 서피스를 생성하고, 프레임마다 `eglSwapBuffers(dpy, surf)` (`0x29c264`)를 호출한다. 호출 지점 4곳: `0x143084`, `0x1435c0`, `0x143854`, `0x143988`.
- **종료 순서**: `GDdNavi.exe`는 `eglDestroySurface` / `eglDestroyContext` / `eglTerminate`를 임포트하지 않는다(프로세스 종료 시까지 상주하거나 OS/드라이버 정리에 의존).
- **2D GDI 합성**: `CreateDIBSection`(`0x27930`, `0x29a2a8`), `BitBlt`(15곳), `SetDIBitsToDevice`(`0x169128`, `BI_BITFIELDS` 16비트 RGB565 DIB)로 GDI DC에 2D UI 요소를 그린다.

---

## 4. Android Auto 투사 화면 재사용 가능성 평가

| 평가 항목 | 내용 |
|---|---|
| **가능한 경로** | 별도 윈도우에 `eglGetDisplay` → `eglCreateWindowSurface` → `glTexSubImage2D`(RGB565) → `eglSwapBuffers`로 800×480 쿼드 출력 |
| **장점** | SGX 하드웨어 가속으로 윈도우 블릿/스왑 처리, GDI `StretchDIBits`의 CPU 메모리 복사 부담 감소 가능 |
| **단점 및 리스크** | 1) Android Auto H.264 출력(I420)을 여전히 CPU에서 RGB565로 변환해야 함 (SGX EGL/GLES1.1은 UYVY 텍스처 표준 미지원).<br>2) 순정 `GDdNavi.exe`가 백그라운드에서 SGX 컨텍스트를 유지한 채 실행되므로 **SGX 메모리/컨텍스트 경합 및 `HWND` 포커스 전환 시 서피스 손실** 위험이 있음.<br>3) `ddi.dll`과 `DDRAW.dll`이 이미 **하드웨어 UYVY 오버레이**를 직접 지원하므로, 영상 투사용으로는 SGX보다 DirectDraw UYVY 오버레이가 색변환·메모리 복사 모두에서 우월함. |
