using System;
using System.ComponentModel;
using System.Runtime.InteropServices;

public static class GdPhoneDriver
{
    private const uint SingleInf = 0x10000;
    private const uint CompatibleDriver = 2;

    [StructLayout(LayoutKind.Sequential)]
    private struct DeviceInfo
    {
        internal uint Size;
        internal Guid ClassGuid;
        internal uint DevInst;
        internal IntPtr Reserved;
    }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private struct InstallParams
    {
        internal uint Size, Flags, FlagsEx;
        internal IntPtr Parent, MessageHandler, MessageContext, FileQueue, ClassReserved;
        internal uint Reserved;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 260)] internal string DriverPath;
    }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private struct DriverInfo
    {
        internal uint Size, Type;
        internal IntPtr Reserved;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 256)] internal string Description;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 256)] internal string Manufacturer;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 256)] internal string Provider;
        internal System.Runtime.InteropServices.ComTypes.FILETIME Date;
        internal ulong Version;
    }

    [DllImport("setupapi.dll", SetLastError = true)]
    private static extern IntPtr SetupDiCreateDeviceInfoList(IntPtr classGuid, IntPtr parent);
    [DllImport("setupapi.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern bool SetupDiOpenDeviceInfoW(IntPtr list, string instance, IntPtr parent, uint flags, ref DeviceInfo device);
    [DllImport("setupapi.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern bool SetupDiGetDeviceInstallParamsW(IntPtr list, ref DeviceInfo device, ref InstallParams parameters);
    [DllImport("setupapi.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern bool SetupDiSetDeviceInstallParamsW(IntPtr list, ref DeviceInfo device, ref InstallParams parameters);
    [DllImport("setupapi.dll", SetLastError = true)]
    private static extern bool SetupDiBuildDriverInfoList(IntPtr list, ref DeviceInfo device, uint driverType);
    [DllImport("setupapi.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern bool SetupDiEnumDriverInfoW(IntPtr list, ref DeviceInfo device, uint driverType, uint index, ref DriverInfo driver);
    [DllImport("setupapi.dll")]
    private static extern bool SetupDiDestroyDeviceInfoList(IntPtr list);
    [DllImport("newdev.dll", SetLastError = true)]
    private static extern bool DiInstallDevice(IntPtr parent, IntPtr list, ref DeviceInfo device,
        ref DriverInfo driver, uint flags, [MarshalAs(UnmanagedType.Bool)] out bool needReboot);

    [DllImport("cfgmgr32.dll", CharSet = CharSet.Unicode)]
    private static extern uint CM_Get_Device_Interface_List_SizeW(out uint size, ref Guid type, string instance, uint flags);
    [DllImport("cfgmgr32.dll", CharSet = CharSet.Unicode)]
    private static extern uint CM_Get_Device_Interface_ListW(ref Guid type, string instance, [Out] char[] buffer, uint size, uint flags);

    [StructLayout(LayoutKind.Sequential)]
    private struct CycleParameters
    {
        internal uint Port, Status;
    }

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern Microsoft.Win32.SafeHandles.SafeFileHandle CreateFileW(
        string path, uint access, uint share, IntPtr attributes, uint creation, uint flags, IntPtr template);
    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool DeviceIoControl(Microsoft.Win32.SafeHandles.SafeFileHandle handle, uint ioControlCode,
        ref CycleParameters input, uint inputSize, out CycleParameters output, uint outputSize,
        out uint bytesReturned, IntPtr overlapped);

    public static string HubPath(string hubInstance)
    {
        var type = new Guid("f18a0e88-c30c-11d0-8815-00a0c906bed8");
        uint size;
        uint result = CM_Get_Device_Interface_List_SizeW(out size, ref type, hubInstance, 0);
        if (result != 0 || size < 2 || size > 32768)
            throw new InvalidOperationException("Could not locate the exact USB hub interface.");
        char[] buffer = new char[size];
        result = CM_Get_Device_Interface_ListW(ref type, hubInstance, buffer, size, 0);
        string[] paths = new string(buffer).Split(new[] { '\0' }, StringSplitOptions.RemoveEmptyEntries);
        if (result != 0 || paths.Length != 1) throw new InvalidOperationException("The USB hub interface is ambiguous.");
        return paths[0];
    }

    public static void CycleHubPort(string hubInstance, uint port)
    {
        const uint UsbHubCyclePort = 0x00220444;
        if (port == 0 || port > 127) throw new ArgumentOutOfRangeException("port");
        using (var hub = CreateFileW(HubPath(hubInstance), 0x40000000, 3, IntPtr.Zero, 3, 0, IntPtr.Zero))
        {
            if (hub.IsInvalid) throw Error("Open USB hub");
            var input = new CycleParameters { Port = port };
            CycleParameters output;
            uint length;
            uint size = (uint)Marshal.SizeOf(typeof(CycleParameters));
            if (!DeviceIoControl(hub, UsbHubCyclePort, ref input, size, out output, size, out length, IntPtr.Zero))
                throw Error("Cycle the selected USB port");
            if (length >= size && output.Status != 0)
                throw new InvalidOperationException(String.Format("USB port cycle returned 0x{0:x8}.", output.Status));
        }
    }

    private static Exception Error(string operation)
    {
        int code = Marshal.GetLastWin32Error();
        return new Win32Exception(code, String.Format("{0} failed (0x{1:x8}): {2}",
            operation, unchecked((uint)code), new Win32Exception(code).Message));
    }

    public static string Run(string instance, string infPath, bool install)
    {
        var list = SetupDiCreateDeviceInfoList(IntPtr.Zero, IntPtr.Zero);
        if (list == new IntPtr(-1)) throw Error("Create device info set");
        try
        {
            var device = new DeviceInfo { Size = (uint)Marshal.SizeOf(typeof(DeviceInfo)) };
            var parameters = new InstallParams { Size = (uint)Marshal.SizeOf(typeof(InstallParams)) };
            if (!SetupDiOpenDeviceInfoW(list, instance, IntPtr.Zero, 0, ref device)) throw Error("Open device instance");
            if (!SetupDiGetDeviceInstallParamsW(list, ref device, ref parameters)) throw Error("Read install parameters");
            parameters.Flags |= SingleInf;
            parameters.DriverPath = infPath;
            if (!SetupDiSetDeviceInstallParamsW(list, ref device, ref parameters)) throw Error("Select installed INF");
            if (!SetupDiBuildDriverInfoList(list, ref device, CompatibleDriver)) throw Error("Build compatible driver list");
            var driver = new DriverInfo { Size = (uint)Marshal.SizeOf(typeof(DriverInfo)) };
            if (!SetupDiEnumDriverInfoW(list, ref device, CompatibleDriver, 0, ref driver)) throw Error("Find compatible driver");
            if (!install) return driver.Description;
            bool needReboot;
            if (!DiInstallDevice(IntPtr.Zero, list, ref device, ref driver, 0, out needReboot)) throw Error("Install selected driver");
            if (needReboot) throw new InvalidOperationException("A Windows restart is required to finish the driver operation.");
            return driver.Description;
        }
        finally { SetupDiDestroyDeviceInfoList(list); }
    }
}
