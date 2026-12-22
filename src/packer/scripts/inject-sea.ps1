# scripts/inject-sea.ps1 —— SEA blob 注入器（postject Windows 底层的等价实现）
# 原理：PE 的 .rsrc 段加入 RT_RCDATA 类型、名为 NODE_SEA_BLOB 的资源，
# 然后将 fuse 哨兵末字符 '2' 翻转为 '1' 标记已注入（Node SEA 运行时据此启用）。
# 为什么不用 postject：其 Windows 资源写入路径（windows-resource-editor）对
# 大 blob（本项目约 34MB）实测挂起。
param(
  [Parameter(Mandatory = $true)][string]$ExePath,
  [Parameter(Mandatory = $true)][string]$BlobPath,
  [Parameter(Mandatory = $true)][string]$FuseString
)
$ErrorActionPreference = 'Stop'

Add-Type -TypeDefinition @"
using System;
using System.IO;
using System.Runtime.InteropServices;
public class SeaInject {
  [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
  static extern IntPtr BeginUpdateResourceW(string pFileName, bool bDeleteExistingResources);
  [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
  static extern bool UpdateResourceW(IntPtr hUpdate, IntPtr lpType, string lpName, ushort wLanguage, byte[] lpData, uint cbData);
  [DllImport("kernel32.dll", SetLastError = true)]
  static extern bool EndUpdateResourceW(IntPtr hUpdate, bool fDiscard);

  // RT_RCDATA = 10 (MAKEINTRESOURCE)；资源名 NODE_SEA_BLOB（Node SEA 运行时查找约定）
  public static void InjectBlob(string exePath, byte[] blob) {
    IntPtr h = BeginUpdateResourceW(exePath, false);
    if (h == IntPtr.Zero) throw new Exception("BeginUpdateResourceW 失败，Win32 错误码 " + Marshal.GetLastWin32Error());
    if (!UpdateResourceW(h, (IntPtr)10, "NODE_SEA_BLOB", 0, blob, (uint)blob.Length))
      throw new Exception("UpdateResourceW 失败，Win32 错误码 " + Marshal.GetLastWin32Error());
    if (!EndUpdateResourceW(h, false))
      throw new Exception("EndUpdateResourceW 失败（fDiscard=false），Win32 错误码 " + Marshal.GetLastWin32Error());
  }

  public static void FlipFuse(string exePath, string fuse) {
    // 完整标记为 "<fuse>:0"（:0=未注入）；启用 = 末字符翻转为 1 → "<fuse>:1"
    byte[] b = File.ReadAllBytes(exePath);
    byte[] pat0 = System.Text.Encoding.ASCII.GetBytes(fuse + ":0");
    int idx = IndexOf(b, pat0);
    if (idx < 0) {
      byte[] pat1 = System.Text.Encoding.ASCII.GetBytes(fuse + ":1");
      if (IndexOf(b, pat1) >= 0) { Console.WriteLine("fuse 已是启用状态，跳过翻转"); return; }
      throw new Exception("fuse 哨兵未找到：" + fuse + ":0");
    }
    b[idx + pat0.Length - 1] = (byte)'1';
    File.WriteAllBytes(exePath, b);
  }

  static int IndexOf(byte[] hay, byte[] needle) {
    byte first = needle[0];
    int limit = hay.Length - needle.Length;
    for (int i = 0; i <= limit; i++) {
      if (hay[i] != first) continue;
      int j = 1;
      for (; j < needle.Length; j++) if (hay[i + j] != needle[j]) break;
      if (j == needle.Length) return i;
    }
    return -1;
  }
}
"@

$exe = (Resolve-Path $ExePath).Path
$blob = (Resolve-Path $BlobPath).Path
[SeaInject]::InjectBlob($exe, [IO.File]::ReadAllBytes($blob))
Write-Output ('NODE_SEA_BLOB 资源注入完成（' + [math]::Round((Get-Item $blob).Length / 1048576, 1) + ' MB）')
[SeaInject]::FlipFuse($exe, $FuseString)
Write-Output 'fuse 已翻转（SEA 已启用）'
