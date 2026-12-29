param(
    [string]$ZipPath = "",
    [string]$SourceDir = "",
    [string]$Target = "geng@192.168.253.10",
    [string]$RemoteHome = "/home/geng",
    [string]$OutputZip = "",
    [switch]$IncludePackages,
    [switch]$PackOnly
)

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

function Pack-PxeRepo {
    param(
        [string]$RepoRoot,
        [string]$DestZip,
        [bool]$WithPackages
    )

    $rootItem = Get-Item -LiteralPath $RepoRoot
    $rootFull = $rootItem.FullName.TrimEnd('\', '/')
    if (Test-Path -LiteralPath $DestZip) {
        Remove-Item -LiteralPath $DestZip -Force
    }

    $skipDirs = @('.git', '__pycache__', 'node_modules', '.pytest_cache', '.mypy_cache', '.venv', 'venv')
    if (-not $WithPackages) {
        $skipDirs += 'packages'
    }
    $lfExts = @('.sh', '.py', '.service', '.ipxe', '.conf', '.c', '.txt', '.js', '.cjs', '.css', '.html', '.json', '.md', '.gitattributes', '.gitignore')

    $fs = [System.IO.File]::Open($DestZip, [System.IO.FileMode]::CreateNew)
    try {
        $archive = New-Object System.IO.Compression.ZipArchive($fs, [System.IO.Compression.ZipArchiveMode]::Create, $false)
        try {
            $files = Get-ChildItem -LiteralPath $rootFull -Recurse -Force -File
            foreach ($f in $files) {
                $rel = $f.FullName.Substring($rootFull.Length).TrimStart('\', '/')
                $parts = $rel -split '[\\/]'
                $excluded = $false
                for ($i = 0; $i -lt ($parts.Length - 1); $i++) {
                    if ($skipDirs -contains $parts[$i]) {
                        $excluded = $true
                        break
                    }
                }
                if ($excluded) { continue }
                if ($f.Extension -in @('.pyc', '.pyo', '.zip')) { continue }
                if ($f.FullName -eq $DestZip) { continue }

                # 统一使用 POSIX 正斜杠路径，确保 Linux unzip 解压目录结构正常
                $entryPath = "pxe-console/" + ($rel -replace '\\', '/')
                $entry = $archive.CreateEntry($entryPath, [System.IO.Compression.CompressionLevel]::Optimal)
                $entry.LastWriteTime = $f.LastWriteTime

                $rawBytes = [System.IO.File]::ReadAllBytes($f.FullName)
                $extKey = if ($f.Extension) { $f.Extension.ToLowerInvariant() } else { $f.Name.ToLowerInvariant() }

                # 防止 Windows Git core.autocrlf=true 把 .sh / .py 转成 CRLF 导致 Linux 执行报错
                if (($lfExts -contains $extKey) -and ([Array]::IndexOf($rawBytes, [byte]13) -ge 0) -and ([Array]::IndexOf($rawBytes, [byte]0) -lt 0)) {
                    $hasBom = ($rawBytes.Length -ge 3 -and $rawBytes[0] -eq 0xEF -and $rawBytes[1] -eq 0xBB -and $rawBytes[2] -eq 0xBF)
                    $offset = if ($hasBom) { 3 } else { 0 }
                    $text = [System.Text.Encoding]::UTF8.GetString($rawBytes, $offset, $rawBytes.Length - $offset)
                    if ($text.Contains("`r`n")) {
                        $text = $text.Replace("`r`n", "`n")
                        $rawBytes = (New-Object System.Text.UTF8Encoding($false)).GetBytes($text)
                    }
                }

                $es = $entry.Open()
                try {
                    $es.Write($rawBytes, 0, $rawBytes.Length)
                } finally {
                    $es.Dispose()
                }
            }
        } finally {
            $archive.Dispose()
        }
    } finally {
        $fs.Dispose()
    }
}

$tempCreated = $false
try {
    if (-not $ZipPath) {
        # 优先检测本地源码目录（git pull 后直接运行脚本无需下载 ZIP）
        $candidateDir = ""
        if ($SourceDir) {
            $candidateDir = (Resolve-Path -LiteralPath $SourceDir).Path
        } elseif ($PSScriptRoot -and (Test-Path -LiteralPath (Join-Path $PSScriptRoot "server.py")) -and (Test-Path -LiteralPath (Join-Path $PSScriptRoot "upgrade-split.sh"))) {
            $candidateDir = $PSScriptRoot
        } elseif ((Test-Path -LiteralPath ".\server.py") -and (Test-Path -LiteralPath ".\upgrade-split.sh")) {
            $candidateDir = (Get-Location).Path
        }

        if ($candidateDir) {
            $ver = "dev"
            $indexHtml = Join-Path $candidateDir "static\index.html"
            if (Test-Path -LiteralPath $indexHtml) {
                $htmlContent = Get-Content -LiteralPath $indexHtml -Raw -Encoding UTF8
                if ($htmlContent -match 'PXE Fleet\s+([0-9A-Za-z._-]+)') {
                    $ver = $Matches[1]
                }
            }
            $suffix = if ($IncludePackages) { "" } else { "-lite" }
            $autoName = "PXE-Fleet-v${ver}${suffix}.zip"

            if ($OutputZip) {
                $ZipPath = $OutputZip
            } elseif ($PackOnly) {
                $ZipPath = Join-Path "$HOME\Downloads" $autoName
            } else {
                $ZipPath = Join-Path ([System.IO.Path]::GetTempPath()) $autoName
                $tempCreated = $true
            }

            Write-Host "==> 检测到本地仓库源码: $candidateDir (版本 v$ver)"
            Write-Host "==> 正在自动打包 (LF 换行标准化): $ZipPath"
            Pack-PxeRepo -RepoRoot $candidateDir -DestZip $ZipPath -WithPackages ([bool]$IncludePackages)
        } else {
            # 若脚本被单独放在仓库外部，则回退到 Downloads 查找最新的 PXE-Fleet-*.zip
            $latest = Get-ChildItem -Path "$HOME\Downloads" -Filter "PXE-Fleet-*.zip" -File -ErrorAction SilentlyContinue |
                      Sort-Object LastWriteTime -Descending |
                      Select-Object -First 1
            if (-not $latest) {
                throw "未检测到本地仓库源码，且在 $HOME\Downloads 中未找到 PXE-Fleet-*.zip。"
            }
            $ZipPath = $latest.FullName
        }
    }

    $zipFile = Get-Item -LiteralPath $ZipPath
    $zipName = $zipFile.Name
    if ($zipName -notmatch '^[A-Za-z0-9._-]+$') {
        throw "压缩包文件名仅支持字母、数字、点、下划线和短横线: $zipName"
    }

    $hash = (Get-FileHash -LiteralPath $zipFile.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($PackOnly) {
        Write-Host "==> 打包完成: $($zipFile.FullName)"
        Write-Host "==> SHA256  : $hash"
        return
    }

    if ($RemoteHome -notmatch '^/[A-Za-z0-9._/-]+$') {
        throw "远程目录路径格式无效: $RemoteHome"
    }

    $dirName = ([System.IO.Path]::GetFileNameWithoutExtension($zipName)) -replace '-lite$', ''
    $hostAddr = ($Target -split '@')[-1]

    Write-Host "==> 准备上传: $($zipFile.FullName)"
    Write-Host "==> SHA256  : $hash"
    Write-Host "==> 目标主机: ${Target}:${RemoteHome}/$zipName"

    scp.exe $zipFile.FullName "${Target}:${RemoteHome}/"
    if ($LASTEXITCODE -ne 0) {
        throw "SCP 上传失败 (exit $LASTEXITCODE)"
    }

    Write-Host "==> 登录虚拟机校验、解压并通过 su - root 执行 upgrade-split.sh（先输入 SSH 登录密码，出现 Password: 时输入 root 密码）..."
    $remoteDir = "$RemoteHome/$dirName"
    $remoteCmd = "set -eu; cd '$RemoteHome' && " +
                 "echo '$hash  $zipName' | sha256sum -c - && " +
                 "rm -rf '$dirName' && " +
                 "unzip -q -o '$zipName' -d '$dirName' && " +
                 "if [ -f '$remoteDir/pxe-console/upgrade-split.sh' ]; then " +
                 "su - root -c 'bash $remoteDir/pxe-console/upgrade-split.sh'; " +
                 "else " +
                 "su - root -c 'bash $remoteDir/upgrade-split.sh'; " +
                 "fi"

    ssh.exe -t $Target $remoteCmd
    if ($LASTEXITCODE -ne 0) {
        throw "远程升级执行失败 (exit $LASTEXITCODE)"
    }

    Write-Host "==> 升级完成！请打开 http://${hostAddr}:8088/ 并按 Ctrl+F5 刷新。"
} finally {
    if ($tempCreated -and $ZipPath -and (Test-Path -LiteralPath $ZipPath)) {
        Remove-Item -LiteralPath $ZipPath -Force -ErrorAction SilentlyContinue
    }
}
