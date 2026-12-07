# GD13MY 에뮬레이터 하드웨어 후속 검증

2026-12-08, 기준 `d0e9752`. 순정 .061 ROM과 기존 APP 후보는 보존했다. 실폰용 APP과 SQLite는 별도의 로컬 사본으로 검증했다. 실기 설치는 HOLD다.

## DirectDraw에서 표시되지 않은 두 원인

실폰 UART에 `DirectDraw UYVY output presented`가 기록됐다. H.264 디코딩과 표면 생성·Lock·Unlock·UpdateOverlay가 완료되고 DISPC VID2에 UYVY 표면과 1600바이트 피치가 들어갔다. PC LCD 모델에는 VID2 합성이 없었고, 기존 시험에서는 최종 LCD 대신 VID2의 원시 픽셀을 읽어 이 차이를 잡지 못했다.

합성을 추가한 뒤에도 이전 공급자의 LCD는 적색으로 바뀌지 않았다. 실제 WinCE가 `DISPC_CONFIG=0x41408`, `GLOBAL_ALPHA=0x00ff00ff`, GFX destination key `0xf818`을 설정했다. `DDOVER_SHOW`는 성공했지만 Android Auto 창의 GFX가 검은 연결 화면을 유지해 VID2를 가렸다. 새 공급자는 표시권을 확인하고 첫 `UpdateOverlay` 성공 뒤 자기 창의 클리핑된 DC에 순정 키를 한 번 칠한다. 출력을 시작할 수 없으면 표면을 숨기고 기존 GDI 폴백으로 넘긴다. [TI OMAP35x LCD 계층과 색상 키](https://software-dl.ti.com/dsps/dsps_public_sw/sdo_tii/psp/LinuxPSP/OMAP_03_00/03_00_00_02/omap_03000002/OMAP3530-UserGuide-03.00.00.02.pdf#page=93)

**VERIFIED.** WinCE에서 800×480 최종 LCD의 세 좌표가 `[252,0,0]`에서 `[0,254,0]`으로 갱신됐다. 64 MHz 가상 USB에서 영상 ACK 14/14, 터치 순서, 후진 선점 41 ms, 해제 뒤 투사 픽셀 복귀 682 ms, 순정 메뉴 복귀를 확인했다. 영상 구간의 호스트 경과 9.588초, 프로세스 CPU 9.219초를 기록했다. SDK ARM 대역은 표면 수명, 키 페인트 실패 후 자원 반환, I420·UYVY 송신 및 폴백을 검증했다. 새 공급자와 실행 PNG는 로컬 시험 자료이며 실차 검증은 남았다.
