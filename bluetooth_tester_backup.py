"""
Bluetooth BLE Test Application
Author: Created with Claude Code
Description: A GUI application for testing Bluetooth Low Energy devices
"""

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import asyncio
import json
import os
import re
from datetime import datetime
from bleak import BleakScanner, BleakClient
from typing import Optional, Dict, List
import threading


class BluetoothTesterApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Bluetooth BLE 테스트 프로그램")
        self.root.geometry("1000x700")

        # Variables
        self.client: Optional[BleakClient] = None
        self.connected_device = None
        self.config_file = "bluetooth_configs.json"
        self.configs = self.load_configs()
        self.notify_callbacks = {}
        self.scanning = False
        self.scanned_devices_dict = {}  # address -> device info

        self.setup_ui()

    def setup_ui(self):
        """UI 구성"""
        # 메인 프레임
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

        # 좌측: 디바이스 스캔 및 연결
        left_frame = ttk.LabelFrame(main_frame, text="디바이스", padding="10")
        left_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), padx=5)

        # 스캔 버튼
        self.scan_btn = ttk.Button(left_frame, text="스캔 시작", command=self.toggle_scan)
        self.scan_btn.grid(row=0, column=0, pady=5)

        # 디바이스 리스트
        self.device_listbox = tk.Listbox(left_frame, height=10, width=40)
        self.device_listbox.grid(row=1, column=0, pady=5)
        self.device_listbox.bind('<<ListboxSelect>>', self.on_device_select)

        # 선택된 디바이스 정보
        ttk.Label(left_frame, text="선택된 디바이스:").grid(row=2, column=0, sticky=tk.W)
        self.selected_device_label = ttk.Label(left_frame, text="없음", foreground="gray")
        self.selected_device_label.grid(row=3, column=0, sticky=tk.W)

        # RSSI 표시
        ttk.Label(left_frame, text="RSSI:").grid(row=4, column=0, sticky=tk.W)
        self.rssi_label = ttk.Label(left_frame, text="-", foreground="blue")
        self.rssi_label.grid(row=5, column=0, sticky=tk.W)

        # 연결/해제 버튼
        self.connect_btn = ttk.Button(left_frame, text="연결", command=self.connect_device)
        self.connect_btn.grid(row=6, column=0, pady=5)

        # 중앙: 설정 및 테스트
        center_frame = ttk.LabelFrame(main_frame, text="테스트 설정", padding="10")
        center_frame.grid(row=0, column=1, sticky=(tk.W, tk.E, tk.N, tk.S), padx=5)

        # Service UUID (Nordic UART Service 기본값)
        ttk.Label(center_frame, text="Service UUID:").grid(row=0, column=0, sticky=tk.W)
        self.service_uuid_entry = ttk.Entry(center_frame, width=40)
        self.service_uuid_entry.grid(row=0, column=1, pady=2)
        self.service_uuid_entry.insert(0, "6e400001-b5a3-f393-e0a9-e50e24dcca9e")

        # TX Characteristic UUID (Client to Server - Write용)
        ttk.Label(center_frame, text="TX Characteristic (Write):").grid(row=1, column=0, sticky=tk.W)
        self.tx_char_uuid_entry = ttk.Entry(center_frame, width=40)
        self.tx_char_uuid_entry.grid(row=1, column=1, pady=2)
        self.tx_char_uuid_entry.insert(0, "6e400002-b5a3-f393-e0a9-e50e24dcca9e")

        # RX Characteristic UUID (Server to Client - Read/Notify용)
        ttk.Label(center_frame, text="RX Characteristic (Read/Notify):").grid(row=2, column=0, sticky=tk.W)
        self.rx_char_uuid_entry = ttk.Entry(center_frame, width=40)
        self.rx_char_uuid_entry.grid(row=2, column=1, pady=2)
        self.rx_char_uuid_entry.insert(0, "6e400003-b5a3-f393-e0a9-e50e24dcca9e")

        # Header
        ttk.Label(center_frame, text="Header (Hex):").grid(row=3, column=0, sticky=tk.W)
        self.header_entry = ttk.Entry(center_frame, width=40)
        self.header_entry.grid(row=3, column=1, pady=2)
        self.header_entry.insert(0, "AA BB")

        # Payload
        ttk.Label(center_frame, text="Payload (Hex):").grid(row=4, column=0, sticky=tk.W)
        self.payload_entry = ttk.Entry(center_frame, width=40)
        self.payload_entry.grid(row=4, column=1, pady=2)
        self.payload_entry.insert(0, "01 02 03 04")

        # 프로파일 관리
        ttk.Label(center_frame, text="프로파일 이름:").grid(row=5, column=0, sticky=tk.W)
        self.profile_name_entry = ttk.Entry(center_frame, width=40)
        self.profile_name_entry.grid(row=5, column=1, pady=2)

        # 프로파일 버튼들
        profile_btn_frame = ttk.Frame(center_frame)
        profile_btn_frame.grid(row=6, column=0, columnspan=2, pady=5)

        ttk.Button(profile_btn_frame, text="저장", command=self.save_profile).pack(side=tk.LEFT, padx=2)
        ttk.Button(profile_btn_frame, text="불러오기", command=self.show_load_profile_dialog).pack(side=tk.LEFT, padx=2)
        ttk.Button(profile_btn_frame, text="삭제", command=self.delete_profile).pack(side=tk.LEFT, padx=2)

        # 테스트 버튼들
        ttk.Label(center_frame, text="").grid(row=7, column=0)  # Spacer

        test_btn_frame = ttk.Frame(center_frame)
        test_btn_frame.grid(row=8, column=0, columnspan=2, pady=10)

        self.read_btn = ttk.Button(test_btn_frame, text="Read", command=self.read_characteristic, state=tk.DISABLED)
        self.read_btn.pack(side=tk.LEFT, padx=2)

        self.write_btn = ttk.Button(test_btn_frame, text="Write", command=self.write_characteristic, state=tk.DISABLED)
        self.write_btn.pack(side=tk.LEFT, padx=2)

        self.notify_btn = ttk.Button(test_btn_frame, text="Notify 시작", command=self.toggle_notify, state=tk.DISABLED)
        self.notify_btn.pack(side=tk.LEFT, padx=2)

        # 우측: 로그
        right_frame = ttk.LabelFrame(main_frame, text="로그", padding="10")
        right_frame.grid(row=0, column=2, sticky=(tk.W, tk.E, tk.N, tk.S), padx=5)

        self.log_text = scrolledtext.ScrolledText(right_frame, width=40, height=30, state=tk.DISABLED)
        self.log_text.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

        ttk.Button(right_frame, text="로그 지우기", command=self.clear_log).grid(row=1, column=0, pady=5)

        # Configure grid weights
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(1, weight=1)
        main_frame.rowconfigure(0, weight=1)

    def log(self, message: str, level: str = "INFO"):
        """로그 메시지 추가"""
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

    def toggle_scan(self):
        """BLE 디바이스 스캔 시작/정지"""
        if self.scanning:
            # 스캔 정지
            self.scanning = False
            self.scan_btn.config(text="스캔 시작")
            self.log("디바이스 스캔 정지")
        else:
            # 스캔 시작
            self.scanning = True
            self.scan_btn.config(text="스캔 정지")
            self.log("디바이스 스캔 시작...")
            self.scanned_devices_dict.clear()
            self.device_listbox.delete(0, tk.END)

            # 비동기 작업을 별도 스레드에서 실행
            def scan_thread():
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                loop.run_until_complete(self._scan_devices_async())
                loop.close()

            threading.Thread(target=scan_thread, daemon=True).start()

    async def _scan_devices_async(self):
        """비동기 디바이스 연속 스캔"""
        while self.scanning:
            try:
                devices = await BleakScanner.discover(timeout=2.0, return_adv=True)

                # 디바이스 정보 업데이트
                for device, adv_data in devices.values():
                    self.scanned_devices_dict[device.address] = {
                        'device': device,
                        'rssi': adv_data.rssi,
                        'adv_data': adv_data
                    }

                # UI 업데이트는 메인 스레드에서
                self.root.after(0, self._update_device_list)

            except Exception as e:
                self.root.after(0, lambda: self.log(f"스캔 오류: {str(e)}", "ERROR"))
                break

    def _update_device_list(self):
        """디바이스 리스트 UI 업데이트 (이름 있는 것 우선)"""
        # 현재 선택된 항목 저장
        current_selection = self.device_listbox.curselection()
        selected_address = None
        if current_selection:
            selected_text = self.device_listbox.get(current_selection[0])
            # 주소 추출 (괄호 안의 주소)
            match = re.search(r'\(([A-F0-9:]+)\)', selected_text)
            if match:
                selected_address = match.group(1)

        # 리스트 클리어
        self.device_listbox.delete(0, tk.END)

        # 디바이스를 이름 유무로 분류하고 정렬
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

        # 이름으로 정렬 (RSSI 내림차순)
        devices_with_name.sort(key=lambda x: (-x['rssi'], x['name']))
        devices_without_name.sort(key=lambda x: -x['rssi'])

        # 이름 있는 것 먼저, 없는 것 나중에 표시
        self.scanned_devices = []
        new_selection_index = None

        for idx, dev in enumerate(devices_with_name + devices_without_name):
            display_text = f"{dev['name']} ({dev['address']}) RSSI: {dev['rssi']}"
            self.device_listbox.insert(tk.END, display_text)
            self.scanned_devices.append(dev['device_info'])

            # 이전 선택 복원
            if selected_address and dev['address'] == selected_address:
                new_selection_index = idx

        # 선택 복원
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

    def connect_device(self):
        """디바이스 연결/해제"""
        if self.client and self.client.is_connected:
            # 연결 해제
            def disconnect_thread():
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                loop.run_until_complete(self._disconnect_device_async())
                loop.close()

            threading.Thread(target=disconnect_thread, daemon=True).start()
        else:
            # 연결
            if not hasattr(self, 'selected_device'):
                messagebox.showwarning("경고", "먼저 디바이스를 선택하세요.")
                return

            self.log(f"디바이스 연결 중: {self.selected_device.address}")

            def connect_thread():
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                success = loop.run_until_complete(self._connect_device_async())
                loop.close()

                if success:
                    self.root.after(0, self._on_connected)
                else:
                    self.root.after(0, lambda: self.log("연결 실패", "ERROR"))

            threading.Thread(target=connect_thread, daemon=True).start()

    async def _connect_device_async(self):
        """비동기 디바이스 연결"""
        try:
            self.client = BleakClient(self.selected_device.address)
            await self.client.connect()
            return True
        except Exception as e:
            self.log(f"연결 오류: {str(e)}", "ERROR")
            return False

    async def _disconnect_device_async(self):
        """비동기 디바이스 연결 해제"""
        try:
            if self.client:
                await self.client.disconnect()
                self.root.after(0, self._on_disconnected)
        except Exception as e:
            self.log(f"연결 해제 오류: {str(e)}", "ERROR")

    def _on_connected(self):
        """연결 성공 시 UI 업데이트"""
        self.log("디바이스 연결 성공", "SUCCESS")
        self.connect_btn.config(text="연결 해제")
        self.read_btn.config(state=tk.NORMAL)
        self.write_btn.config(state=tk.NORMAL)
        self.notify_btn.config(state=tk.NORMAL)

    def _on_disconnected(self):
        """연결 해제 시 UI 업데이트"""
        self.log("디바이스 연결 해제", "INFO")
        self.connect_btn.config(text="연결")
        self.read_btn.config(state=tk.DISABLED)
        self.write_btn.config(state=tk.DISABLED)
        self.notify_btn.config(state=tk.DISABLED, text="Notify 시작")

    def read_characteristic(self):
        """RX Characteristic 읽기"""
        char_uuid = self.rx_char_uuid_entry.get().strip()
        if not char_uuid:
            messagebox.showwarning("경고", "RX Characteristic UUID를 입력하세요.")
            return

        self.log(f"Read 요청 (RX): {char_uuid}")

        def read_thread():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            data = loop.run_until_complete(self._read_characteristic_async(char_uuid))
            loop.close()

            if data is not None:
                hex_data = ' '.join([f'{b:02X}' for b in data])
                self.root.after(0, lambda: self.log(f"Read 응답: {hex_data}", "SUCCESS"))

        threading.Thread(target=read_thread, daemon=True).start()

    async def _read_characteristic_async(self, char_uuid: str):
        """비동기 Characteristic 읽기"""
        try:
            data = await self.client.read_gatt_char(char_uuid)
            return data
        except Exception as e:
            self.root.after(0, lambda: self.log(f"Read 오류: {str(e)}", "ERROR"))
            return None

    def write_characteristic(self):
        """TX Characteristic 쓰기"""
        char_uuid = self.tx_char_uuid_entry.get().strip()
        if not char_uuid:
            messagebox.showwarning("경고", "TX Characteristic UUID를 입력하세요.")
            return

        # Header + Payload 조합
        header_hex = self.header_entry.get().strip()
        payload_hex = self.payload_entry.get().strip()

        # Hex 문자열을 바이트로 변환
        try:
            header_bytes = bytes.fromhex(header_hex.replace(' ', ''))
            payload_bytes = bytes.fromhex(payload_hex.replace(' ', ''))
            data = header_bytes + payload_bytes
        except ValueError as e:
            messagebox.showerror("오류", f"잘못된 Hex 형식: {str(e)}")
            return

        hex_data = ' '.join([f'{b:02X}' for b in data])
        self.log(f"Write 요청 (TX): {char_uuid} <- {hex_data}")

        def write_thread():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            success = loop.run_until_complete(self._write_characteristic_async(char_uuid, data))
            loop.close()

            if success:
                self.root.after(0, lambda: self.log("Write 성공", "SUCCESS"))

        threading.Thread(target=write_thread, daemon=True).start()

    async def _write_characteristic_async(self, char_uuid: str, data: bytes):
        """비동기 Characteristic 쓰기"""
        try:
            await self.client.write_gatt_char(char_uuid, data)
            return True
        except Exception as e:
            self.root.after(0, lambda: self.log(f"Write 오류: {str(e)}", "ERROR"))
            return False

    def toggle_notify(self):
        """RX Notify 시작/중지"""
        char_uuid = self.rx_char_uuid_entry.get().strip()
        if not char_uuid:
            messagebox.showwarning("경고", "RX Characteristic UUID를 입력하세요.")
            return

        if char_uuid in self.notify_callbacks:
            # Notify 중지
            self.log(f"Notify 중지 (RX): {char_uuid}")

            def stop_notify_thread():
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                loop.run_until_complete(self._stop_notify_async(char_uuid))
                loop.close()

                self.root.after(0, lambda: self.notify_btn.config(text="Notify 시작"))
                del self.notify_callbacks[char_uuid]

            threading.Thread(target=stop_notify_thread, daemon=True).start()
        else:
            # Notify 시작
            self.log(f"Notify 시작 (RX): {char_uuid}")

            def start_notify_thread():
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                success = loop.run_until_complete(self._start_notify_async(char_uuid))
                loop.close()

                if success:
                    self.notify_callbacks[char_uuid] = True
                    self.root.after(0, lambda: self.notify_btn.config(text="Notify 중지"))

            threading.Thread(target=start_notify_thread, daemon=True).start()

    async def _start_notify_async(self, char_uuid: str):
        """비동기 Notify 시작"""
        try:
            def notification_handler(sender, data):
                hex_data = ' '.join([f'{b:02X}' for b in data])
                self.root.after(0, lambda: self.log(f"Notify: {hex_data}", "NOTIFY"))

            await self.client.start_notify(char_uuid, notification_handler)
            return True
        except Exception as e:
            self.root.after(0, lambda: self.log(f"Notify 시작 오류: {str(e)}", "ERROR"))
            return False

    async def _stop_notify_async(self, char_uuid: str):
        """비동기 Notify 중지"""
        try:
            await self.client.stop_notify(char_uuid)
        except Exception as e:
            self.root.after(0, lambda: self.log(f"Notify 중지 오류: {str(e)}", "ERROR"))

    def save_profile(self):
        """현재 설정을 프로파일로 저장"""
        profile_name = self.profile_name_entry.get().strip()
        if not profile_name:
            messagebox.showwarning("경고", "프로파일 이름을 입력하세요.")
            return

        profile_data = {
            'service_uuid': self.service_uuid_entry.get().strip(),
            'tx_characteristic_uuid': self.tx_char_uuid_entry.get().strip(),
            'rx_characteristic_uuid': self.rx_char_uuid_entry.get().strip(),
            'header': self.header_entry.get().strip(),
            'payload': self.payload_entry.get().strip()
        }

        self.configs[profile_name] = profile_data
        self.save_configs()
        self.log(f"프로파일 저장됨: {profile_name}", "SUCCESS")
        messagebox.showinfo("성공", f"프로파일 '{profile_name}'이(가) 저장되었습니다.")

    def show_load_profile_dialog(self):
        """프로파일 불러오기 다이얼로그"""
        if not self.configs:
            messagebox.showinfo("정보", "저장된 프로파일이 없습니다.")
            return

        dialog = tk.Toplevel(self.root)
        dialog.title("프로파일 불러오기")
        dialog.geometry("300x200")

        ttk.Label(dialog, text="불러올 프로파일 선택:").pack(pady=10)

        listbox = tk.Listbox(dialog, height=8)
        listbox.pack(pady=5, padx=10, fill=tk.BOTH, expand=True)

        for profile_name in self.configs.keys():
            listbox.insert(tk.END, profile_name)

        def load_selected():
            selection = listbox.curselection()
            if selection:
                profile_name = listbox.get(selection[0])
                self.load_profile(profile_name)
                dialog.destroy()

        ttk.Button(dialog, text="불러오기", command=load_selected).pack(pady=5)

    def load_profile(self, profile_name: str):
        """프로파일 불러오기"""
        if profile_name not in self.configs:
            messagebox.showerror("오류", f"프로파일 '{profile_name}'을(를) 찾을 수 없습니다.")
            return

        profile_data = self.configs[profile_name]

        self.service_uuid_entry.delete(0, tk.END)
        self.service_uuid_entry.insert(0, profile_data.get('service_uuid', ''))

        # TX Characteristic UUID
        self.tx_char_uuid_entry.delete(0, tk.END)
        tx_uuid = profile_data.get('tx_characteristic_uuid', profile_data.get('characteristic_uuid', ''))
        self.tx_char_uuid_entry.insert(0, tx_uuid)

        # RX Characteristic UUID
        self.rx_char_uuid_entry.delete(0, tk.END)
        rx_uuid = profile_data.get('rx_characteristic_uuid', profile_data.get('characteristic_uuid', ''))
        self.rx_char_uuid_entry.insert(0, rx_uuid)

        self.header_entry.delete(0, tk.END)
        self.header_entry.insert(0, profile_data.get('header', ''))

        self.payload_entry.delete(0, tk.END)
        self.payload_entry.insert(0, profile_data.get('payload', ''))

        self.profile_name_entry.delete(0, tk.END)
        self.profile_name_entry.insert(0, profile_name)

        self.log(f"프로파일 불러옴: {profile_name}", "SUCCESS")

    def delete_profile(self):
        """프로파일 삭제"""
        profile_name = self.profile_name_entry.get().strip()
        if not profile_name:
            messagebox.showwarning("경고", "삭제할 프로파일 이름을 입력하세요.")
            return

        if profile_name not in self.configs:
            messagebox.showerror("오류", f"프로파일 '{profile_name}'을(를) 찾을 수 없습니다.")
            return

        if messagebox.askyesno("확인", f"프로파일 '{profile_name}'을(를) 삭제하시겠습니까?"):
            del self.configs[profile_name]
            self.save_configs()
            self.log(f"프로파일 삭제됨: {profile_name}", "INFO")
            messagebox.showinfo("성공", f"프로파일 '{profile_name}'이(가) 삭제되었습니다.")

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
