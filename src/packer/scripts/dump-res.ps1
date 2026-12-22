param(
  [Parameter(Mandatory = $true)][string]$Path,
  [Parameter(Mandatory = $true)][string]$Wanted
)
$ErrorActionPreference = 'Stop'
Add-Type -TypeDefinition @"
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
public class ResDumpTool {
  delegate bool EnumResTypeDelegate(IntPtr hModule, IntPtr lpszType, IntPtr lParam);
  delegate bool EnumResNameDelegate(IntPtr hModule, IntPtr lpszType, IntPtr lpszName, IntPtr lParam);
  [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
  static extern bool EnumResourceTypesW(IntPtr hModule, EnumResTypeDelegate cb, IntPtr lParam);
  [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
  static extern bool EnumResourceNamesW(IntPtr hModule, IntPtr lpType, EnumResNameDelegate cb, IntPtr lParam);
  [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
  static extern IntPtr FindResourceStrW(IntPtr hModule, string lpName, string lpType);
  [DllImport("kernel32.dll", SetLastError = true)]
  static extern IntPtr LoadLibraryExW(string lpFileName, IntPtr hFile, uint dwFlags);
  [DllImport("kernel32.dll", SetLastError = true)]
  static extern bool FreeLibrary(IntPtr hLibModule);
  [DllImport("kernel32.dll", SetLastError = true)]
  static extern uint SizeofResource(IntPtr hModule, IntPtr hResInfo);
  static string IdOrStr(IntPtr p) { return ((long)p >> 16) == 0 ? "#" + ((int)p & 0xFFFF).ToString() : Marshal.PtrToStringUni(p); }
  public static List<string> Dump = new List<string>();
  public static string LastErr = "";
  public static void DumpTree(string path, string wanted) {
    IntPtr h = LoadLibraryExW(path, IntPtr.Zero, 2);
    if (h == IntPtr.Zero) { LastErr = "Win32 " + Marshal.GetLastWin32Error(); throw new Exception("LoadLibraryExW 失败: " + LastErr); }
    EnumResTypeDelegate tc = (m, t, l) => {
      string ts = IdOrStr(t);
      EnumResNameDelegate nc = (m2, t2, n2, l2) => {
        string ns = IdOrStr(n2);
        if (wanted == "*" || ns == wanted || ts == wanted) {
          ushort lang = (ushort)(((long)l2) & 0xFFFF);
          uint size = 0;
          try {
            IntPtr fr = FindResourceStrW(m2, ns, ts);
            if (fr != IntPtr.Zero) size = SizeofResource(m2, fr);
          } catch {}
          Dump.Add("type=" + ts + " name=" + ns + " lang=0x" + lang.ToString("X4") + " size=" + size);
        }
        return true;
      };
      EnumResourceNamesW(m, t, nc, IntPtr.Zero);
      return true;
    };
    EnumResourceTypesW(h, tc, IntPtr.Zero);
    FreeLibrary(h);
  }
}
"@
[ResDumpTool]::DumpTree((Resolve-Path $Path).Path, $Wanted)
[ResDumpTool]::Dump | ForEach-Object { $_ }
