# -*- coding: utf-8 -*-
"""Транспорт HID для Windows (SetupAPI + hid.dll через ctypes).

Нужен, чтобы те же кадры и рукопожатие, что и на Linux, отправлялись под
Windows — удобно для проверки протокола и для запуска GUI на обеих системах.
Требует только стандартную библиотеку Python.
"""

import ctypes
from ctypes import wintypes as w

import r2ctl

setupapi = ctypes.WinDLL("setupapi", use_last_error=True)
hid = ctypes.WinDLL("hid", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

DIGCF_PRESENT = 0x00000002
DIGCF_DEVICEINTERFACE = 0x00000010
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 0x00000001
FILE_SHARE_WRITE = 0x00000002
OPEN_EXISTING = 3

ERROR_NO_MORE_ITEMS = 259
HIDP_STATUS_SUCCESS = 0x00110000


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", w.DWORD),
        ("Data2", w.WORD),
        ("Data3", w.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", w.DWORD),
        ("InterfaceClassGuid", GUID),
        ("Flags", w.DWORD),
        ("Reserved", ctypes.c_void_p),
    ]


class HIDD_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("Size", w.ULONG),
        ("VendorID", w.USHORT),
        ("ProductID", w.USHORT),
        ("VersionNumber", w.USHORT),
    ]


class HIDP_CAPS(ctypes.Structure):
    _fields_ = [
        ("Usage", w.USHORT),
        ("UsagePage", w.USHORT),
        ("InputReportByteLength", w.USHORT),
        ("OutputReportByteLength", w.USHORT),
        ("FeatureReportByteLength", w.USHORT),
        ("Reserved", w.USHORT * 17),
        ("NumberLinkCollectionNodes", w.USHORT),
        ("NumberInputButtonCaps", w.USHORT),
        ("NumberInputValueCaps", w.USHORT),
        ("NumberInputDataIndices", w.USHORT),
        ("NumberOutputButtonCaps", w.USHORT),
        ("NumberOutputValueCaps", w.USHORT),
        ("NumberOutputDataIndices", w.USHORT),
        ("NumberFeatureButtonCaps", w.USHORT),
        ("NumberFeatureValueCaps", w.USHORT),
        ("NumberFeatureDataIndices", w.USHORT),
    ]


setupapi.SetupDiGetClassDevsW.argtypes = [
    ctypes.POINTER(GUID), w.LPCWSTR, ctypes.c_void_p, w.DWORD
]
setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p

setupapi.SetupDiEnumDeviceInterfaces.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(GUID), w.DWORD,
    ctypes.POINTER(SP_DEVICE_INTERFACE_DATA),
]
setupapi.SetupDiEnumDeviceInterfaces.restype = w.BOOL

setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [
    ctypes.c_void_p, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA), ctypes.c_void_p,
    w.DWORD, ctypes.POINTER(w.DWORD), ctypes.c_void_p,
]
setupapi.SetupDiGetDeviceInterfaceDetailW.restype = w.BOOL

setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
setupapi.SetupDiDestroyDeviceInfoList.restype = w.BOOL

hid.HidD_GetHidGuid.argtypes = [ctypes.POINTER(GUID)]
hid.HidD_GetAttributes.argtypes = [ctypes.c_void_p, ctypes.POINTER(HIDD_ATTRIBUTES)]
hid.HidD_GetProductString.argtypes = [ctypes.c_void_p, ctypes.c_void_p, w.ULONG]
hid.HidD_GetPreparsedData.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.POINTER(HIDP_CAPS)]
hid.HidP_GetCaps.restype = w.LONG
hid.HidD_GetFeature.argtypes = [ctypes.c_void_p, ctypes.c_void_p, w.ULONG]
hid.HidD_SetFeature.argtypes = [ctypes.c_void_p, ctypes.c_void_p, w.ULONG]

kernel32.CreateFileW.argtypes = [
    w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p, w.DWORD, w.DWORD, ctypes.c_void_p
]
kernel32.CreateFileW.restype = ctypes.c_void_p
kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
kernel32.CloseHandle.restype = w.BOOL


def hid_paths():
    """Пути HID-интерфейсов присутствующих устройств."""
    guid = GUID()
    hid.HidD_GetHidGuid(ctypes.byref(guid))
    hdev = setupapi.SetupDiGetClassDevsW(
        ctypes.byref(guid), None, None, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE
    )
    if not hdev or hdev == INVALID_HANDLE_VALUE:
        raise ctypes.WinError(ctypes.get_last_error())

    paths = []
    try:
        index = 0
        while True:
            iface = SP_DEVICE_INTERFACE_DATA()
            iface.cbSize = ctypes.sizeof(SP_DEVICE_INTERFACE_DATA)
            if not setupapi.SetupDiEnumDeviceInterfaces(
                hdev, None, ctypes.byref(guid), index, ctypes.byref(iface)
            ):
                err = ctypes.get_last_error()
                if err == ERROR_NO_MORE_ITEMS:
                    break
                raise ctypes.WinError(err)
            index += 1

            needed = w.DWORD(0)
            setupapi.SetupDiGetDeviceInterfaceDetailW(
                hdev, ctypes.byref(iface), None, 0, ctypes.byref(needed), None
            )
            if needed.value == 0:
                continue
            buf = ctypes.create_string_buffer(needed.value)
            cb = w.DWORD(8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6)
            ctypes.memmove(buf, ctypes.byref(cb), 4)
            if setupapi.SetupDiGetDeviceInterfaceDetailW(
                hdev, ctypes.byref(iface), buf, needed.value, ctypes.byref(needed), None
            ):
                paths.append(ctypes.wstring_at(ctypes.addressof(buf) + 4))
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(hdev)
    return paths


def _create_file(path):
    last = None
    for access in (GENERIC_READ | GENERIC_WRITE, GENERIC_READ, 0):
        handle = kernel32.CreateFileW(
            path, access, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None
        )
        if handle and handle != INVALID_HANDLE_VALUE:
            return handle
        last = ctypes.get_last_error()
    raise ctypes.WinError(last or 5)


class WinHidDevice(r2ctl.HidTransportBase):
    """Тот же интерфейс, что HidrawDevice, но поверх hid.dll."""

    def __init__(self, path):
        self.path = path
        self.handle = None
        self.vid = 0
        self.pid = 0
        self.version = 0
        self.name = ""
        self.usage_page = 0
        self.usage = 0
        self.feature_len = 0
        self.usage_pairs = []

    def _read_caps(self, handle):
        ppd = ctypes.c_void_p()
        if not hid.HidD_GetPreparsedData(handle, ctypes.byref(ppd)):
            return
        try:
            caps = HIDP_CAPS()
            if hid.HidP_GetCaps(ppd, ctypes.byref(caps)) == HIDP_STATUS_SUCCESS:
                self.usage_page = caps.UsagePage
                self.usage = caps.Usage
                self.feature_len = caps.FeatureReportByteLength
                self.usage_pairs = [(caps.UsagePage, caps.Usage)]
        finally:
            hid.HidD_FreePreparsedData(ppd)

    def probe(self):
        handle = _create_file(self.path)
        try:
            attrs = HIDD_ATTRIBUTES()
            attrs.Size = ctypes.sizeof(HIDD_ATTRIBUTES)
            if hid.HidD_GetAttributes(handle, ctypes.byref(attrs)):
                self.vid = attrs.VendorID
                self.pid = attrs.ProductID
                self.version = attrs.VersionNumber
            text = ctypes.create_unicode_buffer(128)
            if hid.HidD_GetProductString(handle, text, ctypes.sizeof(text)):
                self.name = text.value
            self._read_caps(handle)
        finally:
            kernel32.CloseHandle(handle)
        return self

    def open(self):
        self.handle = _create_file(self.path)
        if not self.feature_len:
            self._read_caps(self.handle)
        if not self.feature_len:
            self.feature_len = r2ctl.REPORT_LEN + 1
        return self

    def close(self):
        if self.handle:
            kernel32.CloseHandle(self.handle)
            self.handle = None

    def set_feature(self, logical64):
        """Windows всегда ждёт report ID первым байтом."""
        payload = (bytes([0x00]) + bytes(logical64))[: self.feature_len]
        buf = ctypes.create_string_buffer(payload.ljust(self.feature_len, b"\x00"),
                                          self.feature_len)
        if not hid.HidD_SetFeature(self.handle, buf, self.feature_len):
            raise ctypes.WinError(ctypes.get_last_error())

    def get_feature(self):
        buf = ctypes.create_string_buffer(self.feature_len)
        if not hid.HidD_GetFeature(self.handle, buf, self.feature_len):
            raise ctypes.WinError(ctypes.get_last_error())
        return buf.raw[1 : 1 + r2ctl.REPORT_LEN]


def scan(vid=None):
    found = []
    for path in hid_paths():
        dev = WinHidDevice(path)
        try:
            dev.probe()
        except OSError:
            continue
        if vid is not None and dev.vid != vid:
            continue
        found.append(dev)
    return found


def is_config_iface(dev):
    return (dev.vid == r2ctl.VID_ATTACK_SHARK
            and (dev.usage_page, dev.usage) == (0xFFFF, 0x0002))


def find_mice(devices=None):
    devices = scan(r2ctl.VID_ATTACK_SHARK) if devices is None else devices
    return [d for d in devices if is_config_iface(d)]
