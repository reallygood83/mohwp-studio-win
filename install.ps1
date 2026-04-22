# mohwp-studio-win 설치 스크립트
# 실행: powershell -ExecutionPolicy Bypass -File install.ps1

Write-Host ""
Write-Host "============================================" -ForegroundColor Cyan
Write-Host "  mohwp Studio Windows 설치 시작" -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan
Write-Host ""

# 1. Python 확인
$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) {
    Write-Host "[1/5] Python 미설치 - winget으로 설치합니다..." -ForegroundColor Yellow
    winget install -e --id Python.Python.3.12 --override "/quiet InstallAllUsers=1 PrependPath=1"
    $env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path","User")
} else {
    Write-Host "[1/5] Python 확인 완료: $($python.Source)" -ForegroundColor Green
}

# 2. Node.js 확인 (Claude Code CLI 용)
$node = Get-Command node -ErrorAction SilentlyContinue
if (-not $node) {
    Write-Host "[2/5] Node.js 미설치 - winget으로 설치합니다..." -ForegroundColor Yellow
    winget install -e --id OpenJS.NodeJS.LTS --accept-source-agreements --accept-package-agreements
    $env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path","User")
} else {
    Write-Host "[2/5] Node.js 확인 완료: $($node.Source)" -ForegroundColor Green
}

# 3. master-of-hwp-studio 설치
Write-Host "[3/5] master-of-hwp-studio 설치 중..." -ForegroundColor Yellow
$env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path","User")
pip install master-of-hwp-studio

# 4. Claude Code CLI 설치
$claude = Get-Command claude -ErrorAction SilentlyContinue
if (-not $claude) {
    Write-Host "[4/5] Claude Code CLI 설치 중..." -ForegroundColor Yellow
    npm.cmd install -g @anthropic-ai/claude-code
} else {
    Write-Host "[4/5] Claude Code CLI 확인 완료" -ForegroundColor Green
}

# 5. Windows 패치 적용
Write-Host "[5/5] Windows 호환 패치 적용 중..." -ForegroundColor Yellow

$env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path","User")
$sitePackages = python -c "import site; print(site.getusersitepackages())"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path

# providers.py 패치
$src1 = Join-Path $scriptDir "patches\master_of_hwp\ai\providers.py"
$dst1 = Join-Path $sitePackages "master_of_hwp\ai\providers.py"
if (Test-Path $src1) {
    Copy-Item $src1 $dst1 -Force
    Write-Host "  - providers.py 패치 완료" -ForegroundColor Green
}

# server.py 패치
$src2 = Join-Path $scriptDir "patches\master_of_hwp_studio\server.py"
$dst2 = Join-Path $sitePackages "master_of_hwp_studio\server.py"
if (Test-Path $src2) {
    Copy-Item $src2 $dst2 -Force
    Write-Host "  - server.py 패치 완료" -ForegroundColor Green
}

# 환경변수 설정
[Environment]::SetEnvironmentVariable("PYTHONUTF8", "1", "User")
$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
$scriptsPath = Join-Path $sitePackages "..\Scripts"
$npmPath = Join-Path $env:APPDATA "npm"
if ($userPath -notmatch "Python.*Scripts") {
    [Environment]::SetEnvironmentVariable("Path", "$userPath;$scriptsPath;$npmPath", "User")
}

# PowerShell 실행 정책
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser -Force

Write-Host ""
Write-Host "============================================" -ForegroundColor Green
Write-Host "  설치 완료!" -ForegroundColor Green
Write-Host "============================================" -ForegroundColor Green
Write-Host ""
Write-Host "사용법:" -ForegroundColor Cyan
Write-Host "  1. 바탕화면의 mohwp_studio.bat 더블클릭" -ForegroundColor White
Write-Host "  2. 또는 새 터미널에서: mohwp studio" -ForegroundColor White
Write-Host ""
Write-Host "Claude Code 로그인이 필요한 경우:" -ForegroundColor Yellow
Write-Host "  claude login" -ForegroundColor White
Write-Host ""

# 바탕화면 실행 파일 생성
$desktopBat = Join-Path ([Environment]::GetFolderPath("Desktop")) "mohwp_studio.bat"
$batContent = @"
@echo off
chcp 65001 >nul 2>&1
set PYTHONUTF8=1
set PATH=%PATH%;%APPDATA%\Python\Python312\Scripts;%ProgramFiles%\Python312;%ProgramFiles%\Python312\Scripts;%APPDATA%\npm;%ProgramFiles%\nodejs
echo.
echo ============================================
echo   한글의 달인 Studio 시작 중...
echo ============================================
echo.
mohwp.exe studio
pause
"@
Set-Content -Path $desktopBat -Value $batContent -Encoding ASCII
Write-Host "바탕화면에 mohwp_studio.bat 생성 완료!" -ForegroundColor Green

pause
