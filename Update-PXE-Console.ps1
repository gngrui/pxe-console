param(
    [string]$ZipPath = "",
    [string]$Target = "geng@192.168.253.10",
    [string]$RemoteHome = "/home/geng"
)

$ErrorActionPreference = "Stop"

# 未指定路径时，自动选取 Downloads 下最新的 PXE-Fleet-*.zip
if (-not $ZipPath) {
    $latest = Get-ChildItem -Path "$HOME\Downloads" -Filter "PXE-Fleet-*.zip" -File -ErrorAction SilentlyContinue |
              Sort-Object LastWriteTime -Descending |
              Select-Object -First 1
    if (-not $latest) {
        throw "在 $HOME\Downloads 中未找到 PXE-Fleet-*.zip，请通过 -ZipPath 指定文件路径。"
    }
    $ZipPath = $latest.FullName
}

$zipFile = Get-Item -LiteralPath $ZipPath
$zipName = $zipFile.Name
if ($zipName -notmatch '^[A-Za-z0-9._-]+$') {
    throw "压缩包文件名仅支持字母、数字、点、下划线和短横线: $zipName"
}
if ($RemoteHome -notmatch '^/[A-Za-z0-9._/-]+$') {
    throw "远程目录路径格式无效: $RemoteHome"
}

# 去掉 .zip（及可选的 -lite 后缀）作为解压目录名，例如 PXE-Fleet-v0.19.5
$dirName = ([System.IO.Path]::GetFileNameWithoutExtension($zipName)) -replace '-lite$', ''
$hash = (Get-FileHash -LiteralPath $zipFile.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
$hostAddr = ($Target -split '@')[-1]

Write-Host "==> 准备上传: $($zipFile.FullName)"
Write-Host "==> SHA256  : $hash"
Write-Host "==> 目标主机: ${Target}:${RemoteHome}/$zipName"

scp.exe $zipFile.FullName "${Target}:${RemoteHome}/"
if ($LASTEXITCODE -ne 0) {
    throw "SCP 上传失败 (exit $LASTEXITCODE)"
}

Write-Host "==> 登录虚拟机校验、解压并执行 upgrade-split.sh ..."
$remoteCmd = "set -euo pipefail; cd '$RemoteHome' && " +
             "echo '$hash  $zipName' | sha256sum -c - && " +
             "rm -rf '$dirName' && " +
             "unzip -q -o '$zipName' -d '$dirName' && " +
             "cd '$dirName' && " +
             "if [ -d pxe-console ]; then cd pxe-console; fi && " +
             "sudo bash upgrade-split.sh"

ssh.exe -t $Target $remoteCmd
if ($LASTEXITCODE -ne 0) {
    throw "远程升级执行失败 (exit $LASTEXITCODE)"
}

Write-Host "==> 升级完成！请打开 http://${hostAddr}:8088/ 并按 Ctrl+F5 刷新。"
