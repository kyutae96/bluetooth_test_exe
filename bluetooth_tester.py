"""
Bluetooth BLE Test Application
안드로이드 BLEController 기반 Python 구현
"""

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext, simpledialog
import asyncio
import json
import os
import re
import logging
from datetime import datetime
from bleak import BleakScanner
from typing import Optional, Dict
import threading

from ble_controller import BLEController, CONNECTION_STATE_CONNECTED, CONNECTION_STATE_CONNECTING, CONNECTION_STATE_DISCONNECTED, CONNECTION_STATE_DISCONNECTING
import packet_info as PI

# 로깅 설정
logging.basicConfig(level=logging.INFO)


class BluetoothTesterApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Bluetooth BLE 테스트 프로그램 (안드로이드 프로토콜)")
        self.root.geometry("1200x800")

        # BLE Controller
        self.ble_controller = BLEController()
        self.ble_controller.on_connection_state_changed = self._on_connection_state_changed
        self.ble_controller.on_status_updated = self._on_status_updated
        self.ble_controller.on_log = self._on_log
        self.ble_controller.on_packet_received = self._on_packet_received

        # 비동기 루프
        self.loop = None
        self.loop_thread = None

        # 설정 파일
        self.config_file = "bluetooth_configs.json"
        self.configs = self.load_configs()

        # 스캔 관련
        self.scanning = False
        self.scanned_devices_dict = {}

        self.setup_ui()
        self.start_async_loop()

    def setup_ui(self):
        """UI 구성"""
        # 메인 프레임
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

        # 좌측: 디바이스 스캔 및 연결
        left_frame = ttk.LabelFrame(main_frame, text="디바이스 연결", padding="10")
        left_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), padx=5)

        # 스캔 버튼
        self.scan_btn = ttk.Button(left_frame, text="스캔 시작", command=self.toggle_scan)
        self.scan_btn.grid(row=0, column=0, columnspan=2, pady=5, sticky=(tk.W, tk.E))

        # 디바이스 리스트
        self.device_listbox = tk.Listbox(left_frame, height=10, width=45)
        self.device_listbox.grid(row=1, column=0, columnspan=2, pady=5)
        self.device_listbox.bind('<<ListboxSelect>>', self.on_device_select)

        # 선택된 디바이스 정보
        ttk.Label(left_frame, text="선택된 디바이스:").grid(row=2, column=0, sticky=tk.W)
        self.selected_device_label = ttk.Label(left_frame, text="없음", foreground="gray")
        self.selected_device_label.grid(row=3, column=0, columnspan=2, sticky=tk.W)

        # RSSI 표시
        ttk.Label(left_frame, text="RSSI:").grid(row=4, column=0, sticky=tk.W)
        self.rssi_label = ttk.Label(left_frame, text="-", foreground="blue")
        self.rssi_label.grid(row=5, column=0, columnspan=2, sticky=tk.W)

        # 패스워드 입력 (문자열)
        ttk.Label(left_frame, text="Password (String):").grid(row=6, column=0, sticky=tk.W)
        self.password_string_entry = ttk.Entry(left_frame, width=30)
        self.password_string_entry.grid(row=6, column=1, pady=2)
        self.password_string_entry.insert(0, "1234")
        self.password_string_entry.bind('<KeyRelease>', self.on_password_string_changed)

        # 패스워드 표시 (Hex - 읽기 전용)
        ttk.Label(left_frame, text="Password (Hex):").grid(row=7, column=0, sticky=tk.W)
        self.password_hex_label = ttk.Label(left_frame, text="31 32 33 34", foreground="blue")
        self.password_hex_label.grid(row=7, column=1, sticky=tk.W)

        # 연결/해제 버튼
        self.connect_btn = ttk.Button(left_frame, text="연결", command=self.connect_device)
        self.connect_btn.grid(row=8, column=0, columnspan=2, pady=5, sticky=(tk.W, tk.E))

        # 연결 상태 표시
        ttk.Label(left_frame, text="연결 상태:").grid(row=9, column=0, sticky=tk.W)
        self.connection_status_label = ttk.Label(left_frame, text="연결 안됨", foreground="gray")
        self.connection_status_label.grid(row=10, column=0, columnspan=2, sticky=tk.W)

        # 중앙: 상태 정보 및 제어
        center_frame = ttk.LabelFrame(main_frame, text="디바이스 상태 및 제어", padding="10")
        center_frame.grid(row=0, column=1, sticky=(tk.W, tk.E, tk.N, tk.S), padx=5)

        # 펌웨어 버전
        ttk.Label(center_frame, text="펌웨어 버전:").grid(row=0, column=0, sticky=tk.W)
        self.fw_version_label = ttk.Label(center_frame, text="0.0", foreground="blue")
        self.fw_version_label.grid(row=0, column=1, sticky=tk.W, pady=2)

        # 배터리
        ttk.Label(center_frame, text="배터리:").grid(row=1, column=0, sticky=tk.W)
        self.battery_label = ttk.Label(center_frame, text="0%", foreground="blue")
        self.battery_label.grid(row=1, column=1, sticky=tk.W, pady=2)

        # 볼륨
        ttk.Label(center_frame, text="볼륨:").grid(row=2, column=0, sticky=tk.W)
        self.volume_scale = ttk.Scale(center_frame, from_=0, to=15, orient=tk.HORIZONTAL, command=self._on_volume_changed)
        self.volume_scale.grid(row=2, column=1, sticky=(tk.W, tk.E), pady=2)
        self.volume_value_label = ttk.Label(center_frame, text="0")
        self.volume_value_label.grid(row=2, column=2, padx=5)

        # 프로그램 (맵 번호)
        ttk.Label(center_frame, text="프로그램:").grid(row=3, column=0, sticky=tk.W)
        self.program_spinbox = ttk.Spinbox(center_frame, from_=0, to=15, command=self._on_program_changed, width=10)
        self.program_spinbox.grid(row=3, column=1, sticky=tk.W, pady=2)

        # 최대출력
        ttk.Label(center_frame, text="최대출력:").grid(row=4, column=0, sticky=tk.W)
        self.max_output_scale = ttk.Scale(center_frame, from_=0, to=15, orient=tk.HORIZONTAL, command=self._on_max_output_changed)
        self.max_output_scale.grid(row=4, column=1, sticky=(tk.W, tk.E), pady=2)
        self.max_output_value_label = ttk.Label(center_frame, text="0")
        self.max_output_value_label.grid(row=4, column=2, padx=5)

        # LED
        ttk.Label(center_frame, text="LED:").grid(row=5, column=0, sticky=tk.W)
        self.led_var = tk.IntVar()
        ttk.Checkbutton(center_frame, variable=self.led_var, command=self._on_led_changed).grid(row=5, column=1, sticky=tk.W, pady=2)

        # 텔레코일
        ttk.Label(center_frame, text="텔레코일:").grid(row=6, column=0, sticky=tk.W)
        self.telecoil_var = tk.IntVar()
        ttk.Checkbutton(center_frame, variable=self.telecoil_var, command=self._on_telecoil_changed).grid(row=6, column=1, sticky=tk.W, pady=2)

        # 자극알림
        ttk.Label(center_frame, text="자극알림:").grid(row=7, column=0, sticky=tk.W)
        self.notification_var = tk.IntVar()
        ttk.Checkbutton(center_frame, variable=self.notification_var, command=self._on_notification_changed).grid(row=7, column=1, sticky=tk.W, pady=2)

        # 사용자 패킷 전송 영역
        ttk.Label(center_frame, text="").grid(row=8, column=0)  # Spacer

        ttk.Label(center_frame, text="사용자 패킷 전송", font=('', 10, 'bold')).grid(row=9, column=0, columnspan=3, pady=5)

        ttk.Label(center_frame, text="Header (Hex):").grid(row=10, column=0, sticky=tk.W)
        self.custom_header_entry = ttk.Entry(center_frame, width=10)
        self.custom_header_entry.grid(row=10, column=1, sticky=tk.W, pady=2)

        ttk.Label(center_frame, text="Payload (Hex):").grid(row=11, column=0, sticky=tk.W)
        self.custom_payload_entry = ttk.Entry(center_frame, width=30)
        self.custom_payload_entry.grid(row=11, column=1, columnspan=2, sticky=(tk.W, tk.E), pady=2)

        ttk.Button(center_frame, text="사용자 패킷 전송", command=self.send_custom_packet).grid(row=12, column=0, columnspan=3, pady=5)

        # 우측: 로그
        right_frame = ttk.LabelFrame(main_frame, text="로그", padding="10")
        right_frame.grid(row=0, column=2, sticky=(tk.W, tk.E, tk.N, tk.S), padx=5)

        self.log_text = scrolledtext.ScrolledText(right_frame, width=50, height=40, state=tk.DISABLED)
        self.log_text.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

        ttk.Button(right_frame, text="로그 지우기", command=self.clear_log).grid(row=1, column=0, pady=5)

        # Configure grid weights
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(1, weight=1)
        main_frame.rowconfigure(0, weight=1)

    def start_async_loop(self):
        """비동기 이벤트 루프 시작"""
        def run_loop():
            self.loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self.loop)
            self.loop.run_forever()

        self.loop_thread = threading.Thread(target=run_loop, daemon=True)
        self.loop_thread.start()

    def run_async(self, coro):
        """비동기 함수 실행"""
        if self.loop:
            asyncio.run_coroutine_threadsafe(coro, self.loop)

    # 로그 관련
    def log(self, message: str, level: str = "INFO"):
        """로그 추가"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        log_message = f"[{timestamp}] [{level}] {message}\n"

        self.log_text.config(state=tk.NORMAL)
        self.log_text.insert(tk.END, log_message)
        self.log_text.see(tk.END)
        self.log_text.config(state=tk.DISABLED)

    def clear_log(self):
        """로그 지우기"""
        self.log_text.config(state=tk.NORMAL)
        self.log_text.delete(1.0, tk.END)
        self.log_text.config(state=tk.DISABLED)

    def _on_log(self, message: str, level: str):
        """BLE 컨트롤러 로그 콜백"""
        self.root.after(0, lambda: self.log(message, level))

    # 스캔 관련
    def toggle_scan(self):
        """스캔 시작/정지"""
        if self.scanning:
            self.scanning = False
            self.scan_btn.config(text="스캔 시작")
            self.log("디바이스 스캔 정지", "INFO")
        else:
            self.scanning = True
            self.scan_btn.config(text="스캔 정지")
            self.log("디바이스 스캔 시작...", "INFO")
            self.scanned_devices_dict.clear()
            self.device_listbox.delete(0, tk.END)

            self.run_async(self._scan_devices_async())

    async def _scan_devices_async(self):
        """비동기 디바이스 연속 스캔"""
        while self.scanning:
            try:
                devices = await BleakScanner.discover(timeout=2.0, return_adv=True)

                for device, adv_data in devices.values():
                    self.scanned_devices_dict[device.address] = {
                        'device': device,
                        'rssi': adv_data.rssi,
                        'adv_data': adv_data
                    }

                self.root.after(0, self._update_device_list)

            except Exception as e:
                self.root.after(0, lambda: self.log(f"스캔 오류: {str(e)}", "ERROR"))
                break

    def _update_device_list(self):
        """디바이스 리스트 UI 업데이트 (이름 있는 것 우선)"""
        current_selection = self.device_listbox.curselection()
        selected_address = None
        if current_selection:
            selected_text = self.device_listbox.get(current_selection[0])
            match = re.search(r'\(([A-F0-9:-]+)\)', selected_text)
            if match:
                selected_address = match.group(1)

        self.device_listbox.delete(0, tk.END)

        devices_with_name = []
        devices_without_name = []

        for addr, device_info in self.scanned_devices_dict.items():
            device = device_info['device']
            rssi = device_info['rssi']

            if device.name and device.name.strip():
                devices_with_name.append({
                    'name': device.name,
                    'address': device.address,
                    'rssi': rssi,
                    'device_info': device_info
                })
            else:
                devices_without_name.append({
                    'name': 'Unknown',
                    'address': device.address,
                    'rssi': rssi,
                    'device_info': device_info
                })

        devices_with_name.sort(key=lambda x: (-x['rssi'], x['name']))
        devices_without_name.sort(key=lambda x: -x['rssi'])

        self.scanned_devices = []
        new_selection_index = None

        for idx, dev in enumerate(devices_with_name + devices_without_name):
            display_text = f"{dev['name']} ({dev['address']}) RSSI: {dev['rssi']}"
            self.device_listbox.insert(tk.END, display_text)
            self.scanned_devices.append(dev['device_info'])

            if selected_address and dev['address'] == selected_address:
                new_selection_index = idx

        if new_selection_index is not None:
            self.device_listbox.selection_set(new_selection_index)
            self.device_listbox.see(new_selection_index)

    def on_device_select(self, event):
        """디바이스 선택 시"""
        selection = self.device_listbox.curselection()
        if selection:
            idx = selection[0]
            device_info = self.scanned_devices[idx]
            device = device_info['device']
            rssi = device_info['rssi']

            self.selected_device = device
            self.selected_device_label.config(text=f"{device.name} ({device.address})")
            self.rssi_label.config(text=f"{rssi} dBm")

    # 연결 관련
    def on_password_string_changed(self, event=None):
        """패스워드 문자열이 변경될 때 Hex로 변환하여 표시"""
        password_string = self.password_string_entry.get()
        try:
            # 문자열을 UTF-8 바이트로 변환 후 Hex로 표시
            password_bytes = password_string.encode('utf-8')
            password_hex = ' '.join([f'{b:02X}' for b in password_bytes])
            self.password_hex_label.config(text=password_hex, foreground="blue")
        except Exception as e:
            self.password_hex_label.config(text="변환 실패", foreground="red")

    def connect_device(self):
        """디바이스 연결/해제"""
        if self.ble_controller.connection_state in [CONNECTION_STATE_CONNECTED, CONNECTION_STATE_CONNECTING]:
            # 연결 해제
            self.run_async(self.ble_controller.disconnect())
        else:
            # 연결
            if not hasattr(self, 'selected_device'):
                messagebox.showwarning("경고", "먼저 디바이스를 선택하세요.")
                return

            # 패스워드 가져오기 (Hex 레이블에서)
            password_hex = self.password_hex_label.cget("text").strip()
            try:
                password = bytes.fromhex(password_hex.replace(' ', ''))
            except ValueError:
                messagebox.showerror("오류", "잘못된 패스워드 형식입니다.")
                return

            self.log(f"디바이스 연결 중: {self.selected_device.address}", "INFO")
            self.run_async(self.ble_controller.connect(self.selected_device.address, password))

    def _on_connection_state_changed(self, state: int):
        """연결 상태 변경 콜백"""
        def update_ui():
            if state == CONNECTION_STATE_DISCONNECTED:
                self.connection_status_label.config(text="연결 안됨", foreground="gray")
                self.connect_btn.config(text="연결")
                self.connect_btn.config(state=tk.NORMAL)
                # 컨트롤 비활성화
                self._enable_controls(False)

            elif state == CONNECTION_STATE_CONNECTING:
                self.connection_status_label.config(text="연결 중...", foreground="orange")
                self.connect_btn.config(state=tk.DISABLED)
                self._enable_controls(False)

            elif state == CONNECTION_STATE_CONNECTED:
                self.connection_status_label.config(text="연결됨", foreground="green")
                self.connect_btn.config(text="연결 해제")
                self.connect_btn.config(state=tk.NORMAL)
                # 컨트롤 활성화
                self._enable_controls(True)
                # 상태 업데이트
                self._on_status_updated()

            elif state == CONNECTION_STATE_DISCONNECTING:
                self.connection_status_label.config(text="연결 해제 중...", foreground="orange")
                self.connect_btn.config(state=tk.DISABLED)

        self.root.after(0, update_ui)

    def _enable_controls(self, enabled: bool):
        """컨트롤 활성화/비활성화"""
        state = tk.NORMAL if enabled else tk.DISABLED
        self.volume_scale.config(state=state)
        self.program_spinbox.config(state=state)
        self.max_output_scale.config(state=state)

    def _on_status_updated(self):
        """상태 업데이트 콜백"""
        def update_ui():
            ctrl = self.ble_controller

            # 펌웨어 버전
            self.fw_version_label.config(text=ctrl.fw_version)

            # 배터리
            self.battery_label.config(text=f"{ctrl.battery}%")

            # 볼륨
            self.volume_scale.set(ctrl.volume)
            self.volume_value_label.config(text=str(ctrl.volume))

            # 프로그램
            self.program_spinbox.set(ctrl.program)

            # 최대출력
            self.max_output_scale.set(ctrl.max_output)
            self.max_output_value_label.config(text=str(ctrl.max_output))

            # LED
            self.led_var.set(ctrl.led)

            # 텔레코일
            self.telecoil_var.set(ctrl.telecoil)

            # 자극알림
            self.notification_var.set(ctrl.notification)

        self.root.after(0, update_ui)

    def _on_packet_received(self, header: int, packet: bytes):
        """패킷 수신 콜백"""
        pass  # 필요시 추가 처리

    # 값 변경 핸들러들
    def _on_volume_changed(self, value):
        """볼륨 변경"""
        vol = int(float(value))
        self.volume_value_label.config(text=str(vol))
        if self.ble_controller.connection_state == CONNECTION_STATE_CONNECTED:
            self.run_async(self.ble_controller.set_volume(vol))

    def _on_program_changed(self):
        """프로그램 변경"""
        prog = int(self.program_spinbox.get())
        if self.ble_controller.connection_state == CONNECTION_STATE_CONNECTED:
            self.run_async(self.ble_controller.set_program(prog))

    def _on_max_output_changed(self, value):
        """최대출력 변경"""
        output = int(float(value))
        self.max_output_value_label.config(text=str(output))
        if self.ble_controller.connection_state == CONNECTION_STATE_CONNECTED:
            self.run_async(self.ble_controller.set_max_output(output))

    def _on_led_changed(self):
        """LED 변경"""
        led = self.led_var.get()
        if self.ble_controller.connection_state == CONNECTION_STATE_CONNECTED:
            self.run_async(self.ble_controller.set_led(led))

    def _on_telecoil_changed(self):
        """텔레코일 변경"""
        telecoil = self.telecoil_var.get()
        if self.ble_controller.connection_state == CONNECTION_STATE_CONNECTED:
            self.run_async(self.ble_controller.set_telecoil(telecoil))

    def _on_notification_changed(self):
        """자극알림 변경"""
        notification = self.notification_var.get()
        if self.ble_controller.connection_state == CONNECTION_STATE_CONNECTED:
            self.run_async(self.ble_controller.set_notification(notification))

    # 사용자 패킷 전송
    def send_custom_packet(self):
        """사용자 정의 패킷 전송"""
        if self.ble_controller.connection_state != CONNECTION_STATE_CONNECTED:
            messagebox.showwarning("경고", "먼저 디바이스에 연결하세요.")
            return

        try:
            header_hex = self.custom_header_entry.get().strip()
            payload_hex = self.custom_payload_entry.get().strip()

            header = int(header_hex, 16)

            if payload_hex:
                payload = bytes.fromhex(payload_hex.replace(' ', ''))
                packet = PI.packet_maker(header, payload, 1 + len(payload))
            else:
                packet = PI.packet_maker(header, None, 1)

            self.run_async(self.ble_controller.send_packet(packet))
            self.log(f"사용자 패킷 전송: {PI.bytes_to_hex_string(packet)}", "INFO")

        except ValueError as e:
            messagebox.showerror("오류", f"잘못된 Hex 형식: {str(e)}")

    # 설정 파일 관련
    def load_configs(self) -> Dict:
        """설정 파일 불러오기"""
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"설정 파일 로드 오류: {e}")
        return {}

    def save_configs(self):
        """설정 파일 저장"""
        try:
            with open(self.config_file, 'w', encoding='utf-8') as f:
                json.dump(self.configs, f, indent=4, ensure_ascii=False)
        except Exception as e:
            print(f"설정 파일 저장 오류: {e}")


def main():
    root = tk.Tk()
    app = BluetoothTesterApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
