# Bluetooth BLE 테스트 프로그램

회사용 블루투스 Low Energy (BLE) 디바이스 테스트를 위한 GUI 애플리케이션입니다.

## 주요 기능

- **디바이스 스캔**: 주변 BLE 디바이스 자동 검색
- **RSSI 확인**: 신호 강도 실시간 표시
- **연결 관리**: 디바이스 연결 및 해제
- **Read**: Characteristic 값 읽기
- **Write**: Header + Payload 조합하여 데이터 전송
- **Notify**: 디바이스로부터 실시간 알림 수신
- **프로파일 관리**: Service UUID, Characteristic UUID, Header, Payload 저장/불러오기
- **로그 기록**: 모든 작업 내역 실시간 표시

## 설치 방법

### 1. Python 환경 설정 (개발용)

```bash
# 필요한 패키지 설치
pip install -r requirements.txt
```

### 2. 프로그램 실행

```bash
python bluetooth_tester.py
```

### 3. EXE 파일로 빌드

PyInstaller를 사용하여 독립 실행 가능한 exe 파일을 만들 수 있습니다:

```bash
# PyInstaller 설치
pip install pyinstaller

# EXE 파일 생성 (단일 파일로)
pyinstaller --onefile --windowed --name "BluetoothTester" bluetooth_tester.py

# EXE 파일 생성 (폴더로, 더 빠름)
pyinstaller --onedir --windowed --name "BluetoothTester" bluetooth_tester.py
```

생성된 exe 파일은 `dist` 폴더에 있습니다.

## Nordic UART Service (기본 설정)

프로그램을 시작하면 Nordic UART Service UUID가 기본값으로 설정되어 있습니다:

```
Service UUID:        6e400001-b5a3-f393-e0a9-e50e24dcca9e
TX Characteristic:   6e400002-b5a3-f393-e0a9-e50e24dcca9e (Client to Server - Write)
RX Characteristic:   6e400003-b5a3-f393-e0a9-e50e24dcca9e (Server to Client - Read/Notify)
CCCD Descriptor:     00002902-0000-1000-8000-00805f9b34fb (자동 처리됨)
```

대부분의 BLE UART 디바이스(Arduino, ESP32, nRF 등)가 이 표준 UUID를 사용합니다.

## 사용 방법

### 1. 디바이스 연결

1. **스캔 시작** 버튼 클릭 (연속 스캔 시작)
2. 검색된 디바이스 목록에서 원하는 디바이스 선택
   - 이름 있는 디바이스가 상단에 표시됨
   - RSSI 값 실시간 업데이트
3. **스캔 정지** 버튼 클릭
4. **연결** 버튼 클릭

### 2. 테스트 설정

- **Service UUID**: BLE Service의 UUID (기본: Nordic UART Service)
- **TX Characteristic**: Write용 UUID (Client → Server)
- **RX Characteristic**: Read/Notify용 UUID (Server → Client)
- **Header (Hex)**: 전송할 헤더 데이터 (예: `AA BB CC`)
- **Payload (Hex)**: 전송할 페이로드 데이터 (예: `01 02 03 04`)

### 3. 프로파일 저장

자주 사용하는 설정을 프로파일로 저장할 수 있습니다:

1. Service UUID, Characteristic UUID, Header, Payload 입력
2. **프로파일 이름** 입력
3. **저장** 버튼 클릭

프로파일은 `bluetooth_configs.json` 파일에 저장됩니다.

### 4. 프로파일 불러오기

1. **불러오기** 버튼 클릭
2. 저장된 프로파일 목록에서 선택
3. 자동으로 설정값이 입력됨

### 5. 테스트 실행

#### Read (읽기)
- **Read** 버튼 클릭
- Characteristic의 현재 값을 읽어옴
- 결과는 로그 창에 Hex 형식으로 표시

#### Write (쓰기)
- Header와 Payload를 Hex 형식으로 입력
- **Write** 버튼 클릭
- Header + Payload가 조합되어 Characteristic에 전송됨

#### Notify (알림)
- **Notify 시작** 버튼 클릭
- 디바이스로부터 오는 알림을 실시간으로 수신
- **Notify 중지** 버튼으로 중지

## Hex 데이터 입력 형식

Hex 데이터는 공백으로 구분하여 입력합니다:

```
올바른 예:
AA BB CC DD
01 02 03 04
FF

틀린 예:
0xAA 0xBB  (0x 접두사 불필요)
AABBCCDD   (공백으로 구분 권장)
```

## 프로파일 JSON 형식

`bluetooth_configs.json` 파일 예시:

```json
{
    "테스트프로파일1": {
        "service_uuid": "0000180f-0000-1000-8000-00805f9b34fb",
        "characteristic_uuid": "00002a19-0000-1000-8000-00805f9b34fb",
        "header": "AA BB",
        "payload": "01 02 03 04"
    },
    "온도센서": {
        "service_uuid": "0000181a-0000-1000-8000-00805f9b34fb",
        "characteristic_uuid": "00002a6e-0000-1000-8000-00805f9b34fb",
        "header": "FF",
        "payload": "00"
    }
}
```

## 시스템 요구사항

- Windows 10/11
- Python 3.8 이상 (개발용)
- Bluetooth 4.0 이상 지원 어댑터

## 트러블슈팅

### "디바이스를 찾을 수 없습니다"
- Bluetooth가 켜져 있는지 확인
- 디바이스가 페어링 모드인지 확인
- 관리자 권한으로 실행

### "연결 실패"
- 디바이스가 연결 가능한 상태인지 확인
- 다른 애플리케이션에서 연결되어 있지 않은지 확인
- 디바이스를 재시작하고 다시 시도

### "Write/Read 오류"
- UUID가 정확한지 확인
- 디바이스가 해당 작업을 지원하는지 확인
- Hex 형식이 올바른지 확인

## 라이선스

이 프로그램은 회사 내부용으로 제작되었습니다.

## 기술 스택

- Python 3.x
- tkinter (GUI)
- bleak (BLE 통신)
- asyncio (비동기 처리)
- PyInstaller (EXE 빌드)
