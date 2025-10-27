"""
BLE Controller
안드로이드 BLEController를 Python으로 구현
"""

import asyncio
import logging
from typing import Optional, Callable
from bleak import BleakClient, BleakScanner
from bleak.backends.characteristic import BleakGATTCharacteristic
from datetime import datetime
import packet_info as PI
import sys

# WinRT imports (Windows only)
if sys.platform == 'win32':
    try:
        from winrt.windows.devices.bluetooth import BluetoothLEDevice
        from winrt.windows.devices.enumeration import DeviceInformation, DevicePairingKinds
        WINRT_AVAILABLE = True
    except ImportError:
        WINRT_AVAILABLE = False
else:
    WINRT_AVAILABLE = False

# UUID 상수
BLE_UUID_SERVICE = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
BLE_UUID_CHARACTERISTIC_CLIENT_TO_SERVER = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"  # TX (Write)
BLE_UUID_CHARACTERISTIC_SERVER_TO_CLIENT = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"  # RX (Notify)
BLE_UUID_DESCRIPTION_CCCD = "00002902-0000-1000-8000-00805f9b34fb"

# 연결 상태
CONNECTION_STATE_DISCONNECTED = 0
CONNECTION_STATE_CONNECTING = 1
CONNECTION_STATE_CONNECTED = 2
CONNECTION_STATE_DISCONNECTING = 3

# 전송 상태
TRANSFER_STATE_IDLE = 0
TRANSFER_STATE_BUSY = 1


class BLEController:
    """
    BLE 디바이스 컨트롤러
    안드로이드 BLEController와 동일한 기능 제공
    """

    def __init__(self):
        self.logger = logging.getLogger(__name__)

        # BLE 관련
        self.client: Optional[BleakClient] = None
        self.device_address: Optional[str] = None
        self.device_name: Optional[str] = None

        # 연결 상태
        self.connection_state = CONNECTION_STATE_DISCONNECTED
        self.transfer_state = TRANSFER_STATE_IDLE

        # 패킷 관련
        self.received_packets = asyncio.Queue()
        self.sending_packet: Optional[bytes] = None

        # 타임아웃 태스크
        self.cccd_timeout_task: Optional[asyncio.Task] = None
        self.password_timeout_task: Optional[asyncio.Task] = None
        self.device_info_timeout_task: Optional[asyncio.Task] = None
        self.status_timeout_task: Optional[asyncio.Task] = None
        self.packet_response_timeout_task: Optional[asyncio.Task] = None
        self.battery_check_task: Optional[asyncio.Task] = None

        # 상태 정보
        self.battery = PI.INIT_VALUE_BATTERY
        self.program = PI.INIT_VALUE_PROGRAM
        self.max_output = PI.INIT_VALUE_MAX_OUTPUT
        self.volume = PI.INIT_VALUE_VOLUME
        self.led = PI.INIT_VALUE_LED
        self.telecoil = PI.INIT_VALUE_TELECOIL
        self.notification = PI.INIT_VALUE_NOTIFICATION
        self.fw_version = "0.0"

        # 콜백 함수들
        self.on_connection_state_changed: Optional[Callable] = None
        self.on_packet_received: Optional[Callable] = None
        self.on_status_updated: Optional[Callable] = None
        self.on_log: Optional[Callable] = None

    def log(self, message: str, level: str = "INFO"):
        """로그 출력"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        log_msg = f"[{timestamp}] [{level}] {message}"

        if level == "DEBUG":
            self.logger.debug(log_msg)
        elif level == "INFO":
            self.logger.info(log_msg)
        elif level == "WARNING":
            self.logger.warning(log_msg)
        elif level == "ERROR":
            self.logger.error(log_msg)

        if self.on_log:
            self.on_log(log_msg, level)

    def cancel_all_timeouts(self):
        """모든 타임아웃 태스크 취소"""
        tasks = [
            self.cccd_timeout_task,
            self.password_timeout_task,
            self.device_info_timeout_task,
            self.status_timeout_task,
            self.packet_response_timeout_task,
            self.battery_check_task
        ]

        for task in tasks:
            if task and not task.done():
                task.cancel()

    async def _pair_with_winrt(self, address: str) -> bool:
        """
        WinRT를 사용한 명시적 페어링
        Windows PIN 다이얼로그가 자동으로 표시됨
        """
        if not WINRT_AVAILABLE:
            self.log("WinRT를 사용할 수 없습니다. bleak 기본 페어링 사용", "WARNING")
            return await self.client.pair()

        try:
            self.log("WinRT를 사용한 페어링 시작...", "INFO")

            # BluetoothLEDevice ID 생성
            device_id = f"BluetoothLE#{address.replace(':', '-')}"

            # DeviceInformation 가져오기
            device_info = await DeviceInformation.create_from_id_async(device_id)

            if device_info is None:
                self.log("DeviceInformation을 가져올 수 없습니다.", "ERROR")
                return False

            # 이미 페어링되어 있는지 확인
            pairing = device_info.pairing
            if pairing.is_paired:
                self.log("이미 페어링된 디바이스입니다.", "INFO")

                # 기존 페어링 제거 후 재페어링
                self.log("기존 페어링을 제거하고 다시 페어링합니다...", "INFO")
                unpair_result = await pairing.unpair_async()

                if unpair_result.status == 0:  # DeviceUnpairingResultStatus.Success
                    self.log("기존 페어링 제거 완료", "INFO")
                    await asyncio.sleep(1.0)
                else:
                    self.log(f"페어링 제거 실패: {unpair_result.status}", "WARNING")

            # 페어링 요청 (PIN 다이얼로그가 자동으로 표시됨)
            self.log("페어링 요청 중... (PIN 입력 다이얼로그가 표시됩니다)", "INFO")

            # DisplayPin 또는 ProvidePin 방식으로 페어링
            pair_result = await pairing.pair_async(DevicePairingKinds.PROVIDE_PIN)

            if pair_result.status == 0:  # DevicePairingResultStatus.Paired
                self.log("페어링 성공! Encryption 협상 대기 중...", "SUCCESS")
                # Encryption 협상을 위한 충분한 대기 시간
                await asyncio.sleep(5.0)
                return True
            elif pair_result.status == 1:  # AlreadyPaired
                self.log("이미 페어링되어 있습니다. Encryption 협상 대기 중...", "INFO")
                await asyncio.sleep(3.0)
                return True
            else:
                self.log(f"페어링 실패: Status={pair_result.status}", "ERROR")
                return False

        except Exception as e:
            self.log(f"WinRT 페어링 중 오류: {str(e)}", "ERROR")
            self.log("bleak 기본 페어링으로 재시도...", "WARNING")

            # WinRT 실패 시 bleak 기본 페어링 사용
            try:
                return await self.client.pair()
            except Exception as e2:
                self.log(f"bleak 페어링도 실패: {str(e2)}", "ERROR")
                return False

    async def connect(self, address: str, password: bytes) -> bool:
        """
        디바이스 연결
        안드로이드의 connectGatt와 onConnectionStateChange 통합
        """
        if self.connection_state != CONNECTION_STATE_DISCONNECTED:
            self.log("이미 연결 중이거나 연결되어 있습니다.", "WARNING")
            return False

        self.connection_state = CONNECTION_STATE_CONNECTING
        self.device_address = address

        if self.on_connection_state_changed:
            self.on_connection_state_changed(CONNECTION_STATE_CONNECTING)

        try:
            self.log(f"디바이스 연결 시작: {address}", "INFO")

            # Windows에서는 연결 전 디바이스를 다시 발견해야 함
            self.log("디바이스 재스캔 중...", "INFO")
            device = None
            devices = await BleakScanner.discover(timeout=5.0)
            for d in devices:
                if d.address.upper() == address.upper():
                    device = d
                    self.log(f"디바이스 발견: {d.name or 'Unknown'} ({d.address})", "INFO")
                    break

            if not device:
                self.log("디바이스를 찾을 수 없습니다. 디바이스가 범위 내에 있는지 확인하세요.", "ERROR")
                self.connection_state = CONNECTION_STATE_DISCONNECTED
                if self.on_connection_state_changed:
                    self.on_connection_state_changed(CONNECTION_STATE_DISCONNECTED)
                return False

            # BLE 연결 (타임아웃 20초)
            self.client = BleakClient(device, disconnected_callback=self._on_disconnected, timeout=20.0)
            await self.client.connect(timeout=20.0)

            self.log("BLE 연결 성공", "SUCCESS")

            # 연결 우선순위 설정 (안드로이드의 CONNECTION_PRIORITY_HIGH)
            # bleak에서는 자동으로 최적화됨
            # connect() 호출 시 자동으로 서비스 검색됨

            # Windows에서 서비스 검색 완료 대기
            self.log("GATT 서비스 검색 대기 중...", "INFO")
            await asyncio.sleep(2.0)

            # 서비스가 없으면 재시도
            if not self.client.services:
                self.log("서비스 재검색 시도...", "INFO")
                await asyncio.sleep(1.5)

            # Service 가져오기
            service = self.client.services.get_service(BLE_UUID_SERVICE)
            if not service:
                self.log("서비스를 찾을 수 없습니다.", "ERROR")
                await self.disconnect()
                return False

            self.log(f"서비스 발견: {BLE_UUID_SERVICE}", "INFO")

            # 페어링이 필요한 디바이스의 경우 페어링 시도
            try:
                if not self.client.is_connected:
                    self.log("연결이 끊어졌습니다.", "ERROR")
                    await self.disconnect()
                    return False

                # WinRT를 사용한 명시적 페어링 (PIN 다이얼로그 표시)
                pair_success = await self._pair_with_winrt(address)

                if not pair_success:
                    self.log("페어링 실패 - 연결을 계속 시도합니다...", "WARNING")
                    await asyncio.sleep(2.0)

            except Exception as e:
                self.log(f"페어링 처리 중 오류: {str(e)}", "WARNING")
                await asyncio.sleep(2.0)

            # 모든 Characteristic 출력 (디버깅용)
            self.log("=== 서비스의 모든 Characteristic ===", "INFO")
            for char in service.characteristics:
                props = ', '.join(char.properties)
                self.log(f"  UUID: {char.uuid}", "INFO")
                self.log(f"  Properties: {props}", "INFO")
            self.log("====================================", "INFO")

            # TX Characteristic (Client to Server - Write)
            tx_char = service.get_characteristic(BLE_UUID_CHARACTERISTIC_CLIENT_TO_SERVER)
            # RX Characteristic (Server to Client - Notify)
            rx_char = service.get_characteristic(BLE_UUID_CHARACTERISTIC_SERVER_TO_CLIENT)

            if not tx_char or not rx_char:
                self.log("Characteristic을 찾을 수 없습니다.", "ERROR")
                self.log("페어링이 필요한 디바이스인 경우, Windows 설정에서 먼저 페어링하세요.", "ERROR")
                await self.disconnect()
                return False

            self.log(f"TX Characteristic: {BLE_UUID_CHARACTERISTIC_CLIENT_TO_SERVER} (Properties: {', '.join(tx_char.properties)})", "INFO")
            self.log(f"RX Characteristic: {BLE_UUID_CHARACTERISTIC_SERVER_TO_CLIENT} (Properties: {', '.join(rx_char.properties)})", "INFO")
            self.log("서비스 및 Characteristic 검색 완료", "INFO")

            # Notification 활성화 (CCCD 설정)
            self.cccd_timeout_task = asyncio.create_task(self._cccd_timeout())

            await self.client.start_notify(rx_char, self._notification_handler)

            # CCCD 타임아웃 취소
            if self.cccd_timeout_task and not self.cccd_timeout_task.done():
                self.cccd_timeout_task.cancel()

            self.log("Notification 활성화 성공 (CCCD Descriptor Write 완료)", "INFO")

            # Descriptor write 완료 후 디바이스 준비 대기
            # 안드로이드의 onDescriptorWrite 콜백과 동일한 타이밍 보장
            self.log("디바이스 준비 대기 중...", "INFO")
            await asyncio.sleep(0.5)

            # 패스워드 인증 시작
            self.password_timeout_task = asyncio.create_task(
                self._password_timeout()
            )

            # 패스워드 패킷 전송
            self.log("Password 패킷 전송 시작", "INFO")
            await self.send_packet(PI.packet_maker(PI.HEADER_PASSWORD, password, 5))

            return True

        except Exception as e:
            self.log(f"연결 실패: {str(e)}", "ERROR")
            self.connection_state = CONNECTION_STATE_DISCONNECTED
            if self.on_connection_state_changed:
                self.on_connection_state_changed(CONNECTION_STATE_DISCONNECTED)
            return False

    async def disconnect(self):
        """디바이스 연결 해제"""
        if self.connection_state == CONNECTION_STATE_DISCONNECTED:
            return

        self.log("연결 해제 시작", "INFO")
        self.connection_state = CONNECTION_STATE_DISCONNECTING

        if self.on_connection_state_changed:
            self.on_connection_state_changed(CONNECTION_STATE_DISCONNECTING)

        # 모든 타임아웃 취소
        self.cancel_all_timeouts()

        # BLE 연결 해제
        if self.client and self.client.is_connected:
            try:
                await self.client.disconnect()
            except Exception as e:
                self.log(f"연결 해제 오류: {str(e)}", "ERROR")

        self.client = None
        self.connection_state = CONNECTION_STATE_DISCONNECTED

        if self.on_connection_state_changed:
            self.on_connection_state_changed(CONNECTION_STATE_DISCONNECTED)

        self.log("연결 해제 완료", "INFO")

    def _on_disconnected(self, client):
        """
        연결 해제 콜백
        안드로이드의 disconnectedState
        """
        self.log(f"BLE 연결 해제 이벤트 발생: {self.device_address}", "WARNING")

        # 모든 타임아웃 취소
        self.cancel_all_timeouts()

        # 상태 초기화
        self.connection_state = CONNECTION_STATE_DISCONNECTED
        self.transfer_state = TRANSFER_STATE_IDLE
        self.battery = PI.INIT_VALUE_BATTERY
        self.program = PI.INIT_VALUE_PROGRAM
        self.max_output = PI.INIT_VALUE_MAX_OUTPUT
        self.volume = PI.INIT_VALUE_VOLUME
        self.led = PI.INIT_VALUE_LED
        self.telecoil = PI.INIT_VALUE_TELECOIL
        self.notification = PI.INIT_VALUE_NOTIFICATION

        if self.on_connection_state_changed:
            self.on_connection_state_changed(CONNECTION_STATE_DISCONNECTED)

        if self.on_status_updated:
            self.on_status_updated()

    def _notification_handler(self, sender: BleakGATTCharacteristic, data: bytearray):
        """
        Notification 수신 핸들러
        안드로이드의 onCharacteristicChanged
        """
        packet = bytes(data)
        self.log(f"← 수신: {PI.bytes_to_hex_string(packet)}", "INFO")

        # 큐에 패킷 추가
        asyncio.create_task(self.received_packets.put(packet))

        # 패킷 처리
        asyncio.create_task(self._process_received_packet(packet))

    async def _process_received_packet(self, packet: bytes):
        """
        수신한 패킷 처리
        안드로이드의 characteristicChanged
        """
        if len(packet) < 1:
            self.log("사이즈가 1보다 작은 패킷 수신", "ERROR")
            return

        # 패킷 응답 타임아웃 취소
        if self.packet_response_timeout_task and not self.packet_response_timeout_task.done():
            self.packet_response_timeout_task.cancel()

        # 전송 상태 초기화
        self.transfer_state = TRANSFER_STATE_IDLE

        header = packet[0]
        packet_size = len(packet)

        self.log(f"패킷 처리 시작: Header={PI.get_header_name(header)}, Size={packet_size}", "INFO")

        # 헤더별 처리
        if header == PI.HEADER_PASSWORD:
            await self._handle_password_response(packet)

        elif header == PI.HEADER_SOUND_PROCESSOR_INFO:
            await self._handle_processor_info(packet)

        elif header == PI.HEADER_SOUND_PROCESSOR_STATUS:
            await self._handle_processor_status(packet)

        elif header == PI.HEADER_VALUE_NOTIFICATION:
            await self._handle_value_response(packet, "NOTIFICATION")

        elif header == PI.HEADER_VALUE_LED:
            await self._handle_value_response(packet, "LED")

        elif header == PI.HEADER_VALUE_TELECOIL:
            await self._handle_value_response(packet, "TELECOIL")

        elif header == PI.HEADER_VALUE_PROGRAM:
            await self._handle_value_response(packet, "PROGRAM")

        elif header == PI.HEADER_VALUE_MAX_OUTPUT:
            await self._handle_value_response(packet, "MAX_OUTPUT")

        elif header == PI.HEADER_VALUE_VOLUME:
            await self._handle_value_response(packet, "VOLUME")

        elif header == PI.HEADER_ERROR:
            await self._handle_error(packet)

        # 콜백 호출
        if self.on_packet_received:
            self.on_packet_received(header, packet)

    async def _handle_password_response(self, packet: bytes):
        """패스워드 응답 처리"""
        # 패스워드 타임아웃 취소
        if self.password_timeout_task and not self.password_timeout_task.done():
            self.password_timeout_task.cancel()

        if len(packet) < 2:
            self.log(f"패스워드 패킷이 너무 짧습니다: {len(packet)}바이트", "ERROR")
            await self.disconnect()
            return

        self.log(f"패스워드 응답 수신: {PI.bytes_to_hex_string(packet)}", "INFO")

        if packet[1] == PI.PASSWORD_PASS:
            self.log("패스워드 인증 성공", "SUCCESS")

            # 디바이스 정보 요청 타임아웃 설정
            self.device_info_timeout_task = asyncio.create_task(
                self._device_info_timeout()
            )

            # 디바이스 정보 요청
            await self.send_packet(PI.packet_maker(PI.HEADER_SOUND_PROCESSOR_INFO, None, 1))
        else:
            self.log("패스워드 인증 실패", "ERROR")
            await self.disconnect()

    async def _handle_processor_info(self, packet: bytes):
        """프로세서 정보 처리"""
        # 디바이스 정보 타임아웃 취소
        if self.device_info_timeout_task and not self.device_info_timeout_task.done():
            self.device_info_timeout_task.cancel()

        if len(packet) < 9:
            self.log(f"프로세서 정보 패킷이 너무 짧습니다: {len(packet)}바이트 (최소 9바이트 필요)", "WARNING")
            # 펌웨어 버전을 추출할 수 없지만 계속 진행
            self.fw_version = "Unknown"
        else:
            # 펌웨어 버전 추출
            fw_ver_lower = packet[7]
            fw_ver_upper = packet[8]
            self.fw_version = f"{fw_ver_upper}.{fw_ver_lower}"

        self.log(f"펌웨어 버전: {self.fw_version}", "INFO")

        # 상태 정보 요청 타임아웃 설정
        self.status_timeout_task = asyncio.create_task(
            self._status_timeout()
        )

        # 상태 정보 요청
        await self.send_packet(PI.packet_maker(PI.HEADER_SOUND_PROCESSOR_STATUS, None, 1))

    async def _handle_processor_status(self, packet: bytes):
        """프로세서 상태 처리"""
        # 상태 타임아웃 취소
        if self.status_timeout_task and not self.status_timeout_task.done():
            self.status_timeout_task.cancel()

        if len(packet) < 8:
            self.log(f"프로세서 상태 패킷이 너무 짧습니다: {len(packet)}바이트 (최소 8바이트 필요)", "WARNING")
            # 상태 정보를 추출할 수 없지만 계속 진행
        else:
            # 상태 정보 저장
            self.battery = packet[1]
            self.program = packet[2]
            self.max_output = packet[3]
            self.volume = packet[4]
            self.led = packet[5]
            self.telecoil = packet[6]
            self.notification = packet[7]

        self.log(
            f"상태 정보: Battery={self.battery}, Program={self.program}, "
            f"Volume={self.volume}, MaxOutput={self.max_output}, "
            f"LED={self.led}, Telecoil={self.telecoil}, Notification={self.notification}",
            "SUCCESS"
        )

        # 연결 완료 처리
        if self.connection_state == CONNECTION_STATE_CONNECTING:
            self.connection_state = CONNECTION_STATE_CONNECTED
            if self.on_connection_state_changed:
                self.on_connection_state_changed(CONNECTION_STATE_CONNECTED)

            self.log("디바이스 연결 완료", "SUCCESS")

            # 배터리 체크 시작
            self.battery_check_task = asyncio.create_task(self._battery_check_loop())

        # # 상태 업데이트 콜백
        # if self.on_status_updated:
        #     self.on_status_updated()

    async def _handle_value_response(self, packet: bytes, value_name: str):
        """값 변경 응답 처리"""
        if len(packet) < 2:
            self.log(f"{value_name} 패킷이 너무 짧습니다: {len(packet)}바이트", "WARNING")
            return

        value = packet[1]

        # 값 저장
        if value_name == "NOTIFICATION":
            self.notification = value
        elif value_name == "LED":
            self.led = value
        elif value_name == "TELECOIL":
            self.telecoil = value
        elif value_name == "PROGRAM":
            self.program = value
        elif value_name == "MAX_OUTPUT":
            self.max_output = value
        elif value_name == "VOLUME":
            self.volume = value

        self.log(f"{value_name} 변경: {value}", "INFO")

        # if self.on_status_updated:
            # self.on_status_updated()

    async def _handle_error(self, packet: bytes):
        """에러 패킷 처리"""
        if len(packet) < 3:
            self.log(f"에러 패킷이 너무 짧습니다: {len(packet)}바이트", "WARNING")
            self.log(f"에러 패킷 수신: {PI.bytes_to_hex_string(packet)}", "ERROR")
            return

        error_type = packet[2]

        if error_type in [1, 2]:
            self.log("패킷 위반 에러 수신", "ERROR")
        elif error_type == 3:
            self.log("Busy 에러 수신 (이전 명령 처리 중)", "WARNING")
        elif error_type == 4:
            self.log("보안코드 미적용 에러 수신", "ERROR")
        elif error_type in [5, 6, 7]:
            self.log("사운드처리기 내부 에러 발생", "ERROR")

    async def send_packet(self, packet: bytes):
        """
        패킷 전송
        안드로이드의 sendPacket
        """
        if self.transfer_state == TRANSFER_STATE_BUSY:
            self.log("패킷 전송 중입니다. 잠시 후 다시 시도하세요.", "WARNING")
            return False

        if not self.client or not self.client.is_connected:
            self.log("BLE 연결되지 않음", "ERROR")
            return False

        self.transfer_state = TRANSFER_STATE_BUSY
        self.sending_packet = packet

        try:
            self.log(f"→ 전송: {PI.bytes_to_hex_string(packet)}", "INFO")

            # 패킷 응답 타임아웃 설정
            self.packet_response_timeout_task = asyncio.create_task(
                self._packet_response_timeout()
            )

            # 패킷 전송 (안드로이드 WRITE_TYPE_DEFAULT와 동일)
            # Insufficient Authentication 에러 시 재시도
            max_retries = 2
            for attempt in range(max_retries):
                try:
                    await self.client.write_gatt_char(
                        BLE_UUID_CHARACTERISTIC_CLIENT_TO_SERVER,
                        packet,
                        response=True  # WRITE_TYPE_DEFAULT = response 필요
                    )
                    break  # 성공 시 루프 탈출
                except Exception as write_err:
                    if "Insufficient Authentication" in str(write_err) or "0x05" in str(write_err):
                        if attempt < max_retries - 1:
                            self.log(f"Authentication 에러 발생 - {attempt + 1}초 대기 후 재시도...", "WARNING")
                            await asyncio.sleep(1.0 + attempt)  # 1초, 2초 대기
                        else:
                            raise  # 마지막 시도에서도 실패하면 에러 발생
                    else:
                        raise  # 다른 에러는 즉시 발생

            # 전송 지연
            await asyncio.sleep(PI.SEND_PACKET_DELAY_MS / 1000.0)

            return True

        except Exception as e:
            self.log(f"패킷 전송 실패: {str(e)}", "ERROR")

            # Insufficient Authentication 에러일 경우 추가 안내
            if "Insufficient Authentication" in str(e) or "0x05" in str(e):
                self.log("BLE 보안 인증 실패: Windows 설정에서 디바이스를 제거하고 다시 페어링하세요.", "ERROR")

            self.transfer_state = TRANSFER_STATE_IDLE

            if self.packet_response_timeout_task and not self.packet_response_timeout_task.done():
                self.packet_response_timeout_task.cancel()

            return False
        finally:
            self.sending_packet = None

    # 타임아웃 핸들러들
    async def _cccd_timeout(self):
        """CCCD 설정 타임아웃"""
        await asyncio.sleep(PI.CCCD_TIMEOUT_MS / 1000.0)
        self.log("CCCD 설정 타임아웃", "ERROR")
        await self.disconnect()

    async def _password_timeout(self):
        """패스워드 인증 타임아웃"""
        await asyncio.sleep(PI.PASSWORD_TIMEOUT_MS / 1000.0)
        self.log("패스워드 인증 타임아웃", "ERROR")
        await self.disconnect()

    async def _device_info_timeout(self):
        """디바이스 정보 요청 타임아웃"""
        await asyncio.sleep(PI.PASSWORD_TIMEOUT_MS / 1000.0)
        self.log("디바이스 정보 요청 타임아웃", "ERROR")
        await self.disconnect()

    async def _status_timeout(self):
        """상태 정보 요청 타임아웃"""
        await asyncio.sleep(PI.STATUS_TIMEOUT_MS / 1000.0)
        self.log("상태 정보 요청 타임아웃", "ERROR")
        await self.disconnect()

    async def _packet_response_timeout(self):
        """패킷 응답 타임아웃"""
        await asyncio.sleep(PI.PACKET_RESPONSE_TIMEOUT_MS / 1000.0)
        self.log("패킷 응답 타임아웃", "ERROR")
        await self.disconnect()

    async def _battery_check_loop(self):
        """배터리 상태 주기적 확인"""
        try:
            while self.connection_state == CONNECTION_STATE_CONNECTED:
                await asyncio.sleep(PI.CHECK_BATTERY_DELAY_MS / 1000.0)

                if self.connection_state == CONNECTION_STATE_CONNECTED:
                    self.log("배터리 상태 업데이트 요청", "DEBUG")
                    await self.send_packet(
                        PI.packet_maker(PI.HEADER_SOUND_PROCESSOR_STATUS, None, 1)
                    )
        except asyncio.CancelledError:
            pass

    # 값 변경 함수들
    async def set_notification(self, value: int):
        """자극알림 설정"""
        packet = PI.packet_maker(PI.HEADER_VALUE_NOTIFICATION, bytes([value]), 2)
        await self.send_packet(packet)

    async def set_led(self, value: int):
        """LED 설정"""
        packet = PI.packet_maker(PI.HEADER_VALUE_LED, bytes([value]), 2)
        await self.send_packet(packet)

    async def set_telecoil(self, value: int):
        """텔레코일 설정"""
        packet = PI.packet_maker(PI.HEADER_VALUE_TELECOIL, bytes([value]), 2)
        await self.send_packet(packet)

    async def set_program(self, value: int):
        """프로그램 설정"""
        packet = PI.packet_maker(PI.HEADER_VALUE_PROGRAM, bytes([value]), 2)
        await self.send_packet(packet)

    async def set_max_output(self, value: int):
        """최대출력 설정"""
        packet = PI.packet_maker(PI.HEADER_VALUE_MAX_OUTPUT, bytes([value]), 2)
        await self.send_packet(packet)

    async def set_volume(self, value: int):
        """볼륨 설정"""
        packet = PI.packet_maker(PI.HEADER_VALUE_VOLUME, bytes([value]), 2)
        await self.send_packet(packet)
