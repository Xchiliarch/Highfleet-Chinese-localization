# scripts/inject-icon.ps1 —— exe 图标替换器（Win32 UpdateResource）
# 原理：解析 .ico（ICONDIR → 各图像），用 BeginUpdateResource/UpdateResource/EndUpdateResource
# 把复制自 node.exe 的产物中全部 RT_ICON(3) 与 RT_GROUP_ICON(14) 资源删除，再写入新图标：
#   RT_ICON 类型、ID 1..N（lang 1033）—— 每张图像各一条
#   RT_GROUP_ICON 类型、ID 1（lang 1033）—— GRPICONDIR 图标组，引用上述 ID
# 注意：必须在 UPX 压缩之前执行（UPX 会重排/压缩 PE 资源）。
param(
  [Parameter(Mandatory = $true)][string]$ExePath,
  [Parameter(Mandatory = $true)][string]$IconPath
)
$ErrorActionPreference = 'Stop'

Add-Type -TypeDefinition @"
using System;
using System.Collections.Generic;
using System.IO;
using System.Runtime.InteropServices;

public class IconInjector {
  const ushort Lang = 1033; // 0x0409，与 node.exe 资源语言一致

  [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true, EntryPoint = "BeginUpdateResourceW")]
  static extern IntPtr BeginUpdateResource(string pFileName, bool bDeleteExistingResources);
  [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true, EntryPoint = "UpdateResourceW")]
  static extern bool UpdateResource(IntPtr hUpdate, IntPtr lpType, IntPtr lpName, ushort wLanguage, byte[] lpData, uint cbData);
  [DllImport("kernel32.dll", SetLastError = true, EntryPoint = "EndUpdateResourceW")]
  static extern bool EndUpdateResource(IntPtr hUpdate, bool fDiscard);

  delegate bool EnumResNameProc(IntPtr hModule, IntPtr lpszType, IntPtr lpszName, IntPtr lParam);
  delegate bool EnumResLangProc(IntPtr hModule, IntPtr lpszType, IntPtr lpszName, ushort wIDLanguage, IntPtr lParam);
  [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true, EntryPoint = "LoadLibraryExW")]
  static extern IntPtr LoadLibraryEx(string lpFileName, IntPtr hFile, uint dwFlags);
  [DllImport("kernel32.dll", SetLastError = true, EntryPoint = "EnumResourceNamesW")]
  static extern bool EnumResourceNames(IntPtr hModule, IntPtr lpszType, EnumResNameProc lpEnumFunc, IntPtr lParam);
  [DllImport("kernel32.dll", SetLastError = true, EntryPoint = "EnumResourceLanguagesW")]
  static extern bool EnumResourceLanguages(IntPtr hModule, IntPtr lpszType, IntPtr lpszName, EnumResLangProc lpEnumFunc, IntPtr lParam);
  [DllImport("kernel32.dll", SetLastError = true)]
  static extern bool FreeLibrary(IntPtr hModule);

  // 枚举指定整数类型资源的（名称 ID, 语言）条目
  static List<KeyValuePair<int, ushort>> EnumEntries(IntPtr hModule, int type) {
    var ids = new List<int>();
    EnumResNameProc cb = (m, t, n, l) => {
      long v = (long)n;
      if ((v >> 16) == 0) ids.Add((int)(v & 0xffff)); // 仅整数 ID（图标资源均为 ID 名）
      return true;
    };
    EnumResourceNames(hModule, (IntPtr)type, cb, IntPtr.Zero);
    var result = new List<KeyValuePair<int, ushort>>();
    foreach (int id in ids) {
      EnumResLangProc lcb = (m, t, n, lang, l) => {
        result.Add(new KeyValuePair<int, ushort>(id, lang));
        return true;
      };
      EnumResourceLanguages(hModule, (IntPtr)type, (IntPtr)id, lcb, IntPtr.Zero);
    }
    return result;
  }

  // 解析 .ico → 每张图像字节 + GRPICONDIR（图标组）字节
  static byte[] ParseIco(byte[] ico, out byte[][] images) {
    if (ico.Length < 6 || BitConverter.ToUInt16(ico, 0) != 0 || BitConverter.ToUInt16(ico, 2) != 1)
      throw new Exception("不是有效的 .ico 文件（ICONDIR 头不符）");
    int count = BitConverter.ToUInt16(ico, 4);
    if (count <= 0) throw new Exception(".ico 不含图像");
    images = new byte[count][];
    using (var ms = new MemoryStream()) {
      using (var w = new BinaryWriter(ms)) {
        w.Write((ushort)0);
        w.Write((ushort)1);
        w.Write((ushort)count);
        for (int i = 0; i < count; i++) {
          int e = 6 + i * 16;
          byte width = ico[e], height = ico[e + 1], colors = ico[e + 2], reserved = ico[e + 3];
          ushort planes = BitConverter.ToUInt16(ico, e + 4);
          ushort bitCount = BitConverter.ToUInt16(ico, e + 6);
          uint bytesInRes = BitConverter.ToUInt32(ico, e + 8);
          uint offset = BitConverter.ToUInt32(ico, e + 12);
          if ((long)offset + bytesInRes > ico.Length) throw new Exception(".ico 图像数据越界");
          images[i] = new byte[bytesInRes];
          Array.Copy(ico, (int)offset, images[i], 0, (int)bytesInRes);
          w.Write(width); w.Write(height); w.Write(colors); w.Write(reserved);
          w.Write(planes); w.Write(bitCount); w.Write(bytesInRes);
          w.Write((ushort)(i + 1)); // 指向 RT_ICON 资源 ID i+1
        }
      }
      return ms.ToArray();
    }
  }

  public static string ReplaceIcon(string exePath, string iconPath) {
    byte[] ico = File.ReadAllBytes(iconPath);
    byte[][] images;
    byte[] groupDir = ParseIco(ico, out images);
    int count = images.Length;

    // 1. 枚举现有图标资源（先加载 exe 数据副本枚举，随后卸载再改）
    IntPtr hMod = LoadLibraryEx(exePath, IntPtr.Zero, 2);
    if (hMod == IntPtr.Zero) throw new Exception("LoadLibraryExW 失败，Win32 错误码 " + Marshal.GetLastWin32Error());
    var oldIcons = new List<KeyValuePair<int, ushort>>();
    var oldGroups = new List<KeyValuePair<int, ushort>>();
    try {
      oldIcons = EnumEntries(hMod, 3);   // RT_ICON
      oldGroups = EnumEntries(hMod, 14); // RT_GROUP_ICON
    } finally { FreeLibrary(hMod); }

    // 2. 更新资源：删旧图标全部条目（图标 + 图标组，所有语言），写新图标 + 新图标组
    IntPtr h = BeginUpdateResource(exePath, false);
    if (h == IntPtr.Zero) throw new Exception("BeginUpdateResourceW 失败，Win32 错误码 " + Marshal.GetLastWin32Error());
    try {
      foreach (var e in oldIcons)
        if (!UpdateResource(h, (IntPtr)3, (IntPtr)e.Key, e.Value, null, 0))
          throw new Exception("删除旧 RT_ICON 失败（id=" + e.Key + "），Win32 错误码 " + Marshal.GetLastWin32Error());
      foreach (var e in oldGroups)
        if (!UpdateResource(h, (IntPtr)14, (IntPtr)e.Key, e.Value, null, 0))
          throw new Exception("删除旧 RT_GROUP_ICON 失败（id=" + e.Key + "），Win32 错误码 " + Marshal.GetLastWin32Error());
      for (int i = 0; i < count; i++)
        if (!UpdateResource(h, (IntPtr)3, (IntPtr)(i + 1), Lang, images[i], (uint)images[i].Length))
          throw new Exception("写入 RT_ICON 失败（id=" + (i + 1) + "），Win32 错误码 " + Marshal.GetLastWin32Error());
      if (!UpdateResource(h, (IntPtr)14, (IntPtr)1, Lang, groupDir, (uint)groupDir.Length))
        throw new Exception("写入 RT_GROUP_ICON 失败，Win32 错误码 " + Marshal.GetLastWin32Error());
    } catch {
      EndUpdateResource(h, true); // 出错丢弃更改
      throw;
    }
    if (!EndUpdateResource(h, false))
      throw new Exception("EndUpdateResourceW 失败，Win32 错误码 " + Marshal.GetLastWin32Error());
    return "图标替换完成：旧 RT_ICON " + oldIcons.Count + " 条 / RT_GROUP_ICON " + oldGroups.Count + " 条 → 新 RT_ICON " + count + " 条 + RT_GROUP_ICON 1 条";
  }
}
"@

$exe = (Resolve-Path $ExePath).Path
$icon = (Resolve-Path $IconPath).Path
$msg = [IconInjector]::ReplaceIcon($exe, $icon)
Write-Output $msg
