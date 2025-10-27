# Bluetooth BLE 테스트 프로그램 (안드로이드 프로토콜)

안드로이드 BLE 통신 프로토콜을 완벽하게 구현한 Windows용 테스트 프로그램입니다.

## 주요 특징

### 안드로이드 BLEController 완전 구현
- **패킷 프로토콜**: 안드로이드와 동일한 헤더/페이로드 구조
- **연결 시퀀스**: Password 인증 → Processor Info → Status 확인
- **타임아웃 관리**: CCCD, Password, Status, PacketResponse 타임아웃
- **자동 재연결**: 배터리 상태 주기적 업데이트

### 지원하는 기능

#### 1. 기본 연결
- BLE 디바이스 스캔 (연속 스캔, 이름 있는 것 우선 표시)
- Password 기반 인증 (Hex 형식: `31 32 33 34` = "1234")
- 자동 서비스/Characteristic 검색
- CCCD(Notify) 자동 활성화

#### 2. 상태 모니터링
- 펌웨어 버전 표시
- 배터리 레벨 (자동 업데이트)
- 현재 볼륨
- 프로그램 번호 (맵)
- 최대출력
- LED 상태
- 텔레코일 상태
- 자극알림 상태

#### 3. 디바이스 제어
- **볼륨 조절**: 슬라이더로 0-15 범위 조절
- **프로그램 변경**: 맵 번호 0-15 선택
- **최대출력 조절**: 0-15 범위 조절
- **LED ON/OFF**
- **텔레코일 ON/OFF**
- **자극알림 ON/OFF**

#### 4. 사용자 패킷 전송
- Header와 Payload를 Hex로 직접 입력하여 전송
- 모든 패킷 송수신 로그 실시간 표시

## 파일 구조

```
todoc_exe/
├── bluetooth_tester.py         # 메인 GUI 애플리케이션
├── ble_controller.py            # BLE 컨트롤러 (안드로이드 BLEController 구현)
├── packet_info.py               # 패킷 정의 (안드로이드 PacketInfo 구현)
├── requirements.txt             # Python 패키지 의존성
├── bluetooth_configs.json       # 설정 저장
└── dist/
    └── BluetoothTester.exe      # 실행 파일
```

## UUID 구성 (Nordic UART Service)

```
Service UUID:        6e400001-b5a3-f393-e0a9-e50e24dcca9e
TX Characteristic:   6e400002-b5a3-f393-e0a9-e50e24dcca9e (Client → Server - Write)
RX Characteristic:   6e400003-b5a3-f393-e0a9-e50e24dcca9e (Server → Client - Notify)
CCCD Descriptor:     00002902-0000-1000-8000-00805f9b34fb (자동 처리)
```

## 연결 시퀀스 (안드로이드와 동일)

```
1. BLE 연결 (connectGatt)
   ↓
2. 서비스 검색 (discoverServices)
   ↓
3. Characteristic 확인
   ↓
4. Notification 활성화 (start_notify)
   ↓
5. CCCD Descriptor 쓰기
   ↓ (타임아웃: 10초)
6. Password 패킷 전송 (0x00)
   ↓ (타임아웃: 10초)
7. Password 응답 확인
   ↓
8. Processor Info 요청 (0x01)
   ↓ (타임아웃: 10초)
9. Processor Info 응답 (펌웨어 버전)
   ↓
10. Status 요청 (0x02)
   ↓ (타임아웃: 10초)
11. Status 응답 (배터리, 볼륨 등)
   ↓
12. 연결 완료 ✓
   ↓
13. 배터리 체크 루프 시작 (30초마다)
```

## 패킷 프로토콜

### 기본 패킷 구조
```
[Header(1byte)] [Payload(0-N bytes)]
```

### 주요 헤더 코드

| 헤더 | 이름 | 방향 | 설명 |
|------|------|------|------|
| 0x00 | PASSWORD | → | 패스워드 인증 |
| 0x01 | PROCESSOR_INFO | → | 프로세서 정보 요청 |
| 0x02 | PROCESSOR_STATUS | ↔ | 상태 정보 |
| 0x03 | NOTIFICATION | ↔ | 자극알림 |
| 0x04 | LED | ↔ | LED |
| 0x05 | TELECOIL | ↔ | 텔레코일 |
| 0x06 | PROGRAM | ↔ | 프로그램(맵) |
| 0x07 | MAX_OUTPUT | ↔ | 최대출력 |
| 0x08 | VOLUME | ↔ | 볼륨 |
| 0xFF | ERROR | ← | 에러 |

## 설치 및 실행

### 방법 1: EXE 파일 실행 (권장)
```bash
cd dist
.\BluetoothTester.exe
```

### 방법 2: Python으로 실행
```bash
# 패키지 설치
pip install -r requirements.txt

# 실행
python bluetooth_tester.py
```

## 사용 방법

### 1. 디바이스 연결

1. **스캔 시작** 버튼 클릭
2. 검색된 디바이스 목록에서 선택
   - 이름 있는 디바이스가 상단에 표시됨
   - RSSI 값 확인 가능
3. **스캔 정지** 버튼 클릭
4. Password 입력 (Hex 형식, 예: `31 32 33 34`)
5. **연결** 버튼 클릭
6. 자동으로 인증 및 상태 확인 진행
7. 연결 완료 시 상태 정보 표시 및 제어 활성화

### 2. 디바이스 제어

연결 후 각 컨트롤을 조작하면 실시간으로 디바이스에 반영됩니다:

- **볼륨**: 슬라이더 드래그
- **프로그램**: 스핀박스에서 숫자 선택
- **최대출력**: 슬라이더 드래그
- **LED/텔레코일/자극알림**: 체크박스 클릭

### 3. 사용자 패킷 전송

1. Header (Hex) 입력 (예: `03`)
2. Payload (Hex) 입력 (예: `01` - Notification ON)
3. **사용자 패킷 전송** 버튼 클릭
4. 로그 창에서 송수신 확인

## 패킷 예시

### Password 인증
```
→ 00 31 32 33 34      # Password "1234" 전송
← 00 01               # Password OK
```

### 볼륨 변경
```
→ 08 0A               # Volume 10으로 설정
← 08 0A               # Volume 10 확인
```

### 상태 조회
```
→ 02                  # Status 요청
← 02 64 03 0C 08 01 00 01  # Battery=100, Program=3, MaxOut=12, Vol=8, LED=1, Telecoil=0, Notification=1
```

## 타임아웃 설정

| 타임아웃 | 시간 | 설명 |
|---------|------|------|
| CCCD | 10초 | Notify 활성화 |
| Password | 10초 | 패스워드 인증 |
| DeviceInfo | 10초 | 프로세서 정보 |
| Status | 10초 | 상태 정보 |
| PacketResponse | 10초 | 패킷 응답 대기 |
| BatteryCheck | 30초 | 배터리 주기 체크 |

## 에러 처리

### 연결 실패 원인
- Bluetooth OFF
- 디바이스 범위 이탈
- 잘못된 Password
- 타임아웃 발생

### 에러 코드 (0xFF 패킷)
- `01, 02`: 패킷 위반
- `03`: Busy (이전 명령 처리 중)
- `04`: 보안코드 미적용
- `05, 06, 07`: 내부 에러

## 로그 분석

로그 창에서 실시간으로 모든 BLE 이벤트를 확인할 수 있습니다:

```
[14:32:15] [INFO] 디바이스 스캔 시작...
[14:32:17] [INFO] 디바이스 연결 시작: AA:BB:CC:DD:EE:FF
[14:32:18] [SUCCESS] BLE 연결 성공
[14:32:18] [INFO] 서비스 및 Characteristic 검색 완료
[14:32:18] [INFO] Notification 활성화 성공
[14:32:18] [INFO] 패킷 전송: 00 31 32 33 34
[14:32:18] [SUCCESS] 패스워드 인증 성공
[14:32:18] [INFO] 패킷 전송: 01
[14:32:19] [INFO] 펌웨어 버전: 1.0
[14:32:19] [INFO] 패킷 전송: 02
[14:32:19] [SUCCESS] 상태 정보: Battery=85, Program=3, Volume=8...
[14:32:19] [SUCCESS] 디바이스 연결 완료
```

## 빌드 방법

### EXE 빌드
```bash
pip install pyinstaller
python -m PyInstaller --onefile --windowed --name "BluetoothTester" ^
    --hidden-import=packet_info --hidden-import=ble_controller ^
    bluetooth_tester.py
```

### 빌드 결과
- 위치: `dist\BluetoothTester.exe`
- 크기: 약 12.5 MB
- 단일 파일, 별도 설치 불필요

## 시스템 요구사항

- Windows 10/11
- Bluetooth 4.0 (BLE) 이상
- Python 3.8+ (소스 실행 시)

## 안드로이드 코드와의 호환성

이 프로그램은 안드로이드 BLEController 클래스를 Python으로 완전히 재구현했습니다:

### 구현된 기능
- ✅ connectGatt / disconnect
- ✅ onServicesDiscovered
- ✅ onDescriptorWrite (CCCD)
- ✅ onCharacteristicChanged (Notify)
- ✅ sendPacket / packetMaker
- ✅ Password 인증 시퀀스
- ✅ Processor Info / Status 요청
- ✅ 모든 타임아웃 관리
- ✅ 배터리 체크 루프
- ✅ 값 변경 함수들

### 패킷 호환성
안드로이드 앱과 100% 호환되는 패킷 형식을 사용합니다.

## 트러블슈팅

### "디바이스를 찾을 수 없습니다"
- Bluetooth 활성화 확인
- 디바이스 페어링 모드 확인
- 관리자 권한으로 실행

### "패스워드 인증 실패"
- Password Hex 값 확인
- 디바이스 설정 확인

### "타임아웃 발생"
- 디바이스가 응답 가능한 상태인지 확인
- 신호 세기(RSSI) 확인

## 라이선스

회사 내부용

## 기술 스택

- Python 3.12
- tkinter (GUI)
- bleak (BLE 통신)
- asyncio (비동기 처리)
- PyInstaller (EXE 빌드)
