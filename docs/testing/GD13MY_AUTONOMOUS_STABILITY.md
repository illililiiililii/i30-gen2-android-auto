# GD13MY 무인 안정화 기록

2026-12-07. 기준 PC 후보는 `build/gd13my-native-press-final/`이다. 독립 순정 복구가 미검증이므로 실기 설치는 HOLD다. 원시 결과는 로컬 `build/gd13my-autonomous-20261207/`에 저장한다.

## Windows USB 제어 요청 종료

- **가설과 확인** WinUSB 제어 요청의 대기 시간이 끝났을 때 `CancelIoEx` 반환만 확인하고 이벤트를 닫았다. 커널이 요청을 마치기 전에 ctypes 버퍼와 `OVERLAPPED`의 수명도 종료될 수 있었다. Windows는 취소 요청 이후에도 실제 I/O 완료까지 해당 구조체가 유효해야 한다고 명시한다. [Microsoft CancelIoEx 계약](https://learn.microsoft.com/en-us/windows/win32/api/ioapiset/nf-ioapiset-cancelioex)
- **변경** 시간 초과나 대기 실패 뒤 특정 요청을 취소하고 `GetOverlappedResult`로 완료가 반환된 뒤 이벤트를 닫는다. 취소 시점에 요청이 이미 완료된 경우에도 같은 정리 순서를 적용한다. 일반 완료와 분리 오류의 반환 경로는 유지했다.
- **검증** 제어 전송, 기존 WinUSB 시간 제한, 물리 USB 프로브와 투사 대역 시험 31건을 통과했다. 연결 상태가 AOA였던 스마트폰에서 기존 WinUSB 경로의 읽기 전용 `GET_CONFIGURATION` 8회와 핸들 반환을 확인했다. 취소 순서와 시간 초과·완료 경합은 PC 대역에서 검증했다. 실폰의 엄격 TLS와 투사에는 승인된 CA·핀이 여전히 필요하다.
