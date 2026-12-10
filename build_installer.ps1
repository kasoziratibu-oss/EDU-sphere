$ErrorActionPreference = "Stop"

$projectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$distDir = Join-Path $projectDir "dist"
$buildDir = Join-Path $projectDir "build"
$stagingDir = Join-Path $buildDir "installer"
$appExe = Join-Path $distDir "EduSphere.exe"
$iexpress = Join-Path $env:WINDIR "System32\iexpress.exe"

if (-not (Test-Path $appExe)) {
    throw "Packaged application not found: $appExe"
}
if (-not (Test-Path $iexpress)) {
    throw "Windows IExpress was not found: $iexpress"
}

New-Item -ItemType Directory -Force -Path $stagingDir, $distDir | Out-Null
Copy-Item -Force $appExe (Join-Path $stagingDir "EduSphere.exe")

$installBatch = @'
@echo off
setlocal
set "SOURCE_DIR=%~dp0"
set "INSTALL_DIR=%LOCALAPPDATA%\Programs\EduSphere"
if not exist "%INSTALL_DIR%" mkdir "%INSTALL_DIR%"
if not exist "%INSTALL_DIR%" exit /b 1
copy /y "%SOURCE_DIR%EduSphere.exe" "%INSTALL_DIR%\EduSphere.exe" >nul
if errorlevel 1 exit /b 1
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$shell=New-Object -ComObject WScript.Shell; $shortcut=$shell.CreateShortcut([Environment]::GetFolderPath('Programs') + '\EduSphere.lnk'); $shortcut.TargetPath=Join-Path $env:LOCALAPPDATA 'Programs\EduSphere\EduSphere.exe'; $shortcut.WorkingDirectory=Join-Path $env:LOCALAPPDATA 'Programs\EduSphere'; $shortcut.Save()"
if errorlevel 1 exit /b 1
start "" "%INSTALL_DIR%\EduSphere.exe"
exit /b 0
'@
Set-Content -Encoding Ascii -Path (Join-Path $stagingDir "install.bat") -Value $installBatch

$targetExe = Join-Path $buildDir "EduSphere-Setup.exe"
$distTargetExe = Join-Path $distDir "EduSphere-Setup.exe"
$sedPath = Join-Path $buildDir "EduSphere-Setup.sed"
$sed = @"
[Version]
Class=IEXPRESS
SEDVersion=3
[Options]
PackagePurpose=InstallApp
ShowInstallProgramWindow=1
HideExtractAnimation=1
UseLongFileName=1
InsideCompressed=1
CAB_FixedSize=0
CAB_ResvCodeSigning=0
RebootMode=N
InstallPrompt=
DisplayLicense=
FinishMessage=
TargetName=$targetExe
FriendlyName=EduSphere Setup
AppLaunched=cmd.exe /c install.bat
PostInstallCmd=<None>
AdminQuietInstCmd=cmd.exe /c install.bat
UserQuietInstCmd=cmd.exe /c install.bat
SourceFiles=SourceFiles
[SourceFiles]
SourceFiles0=$stagingDir
[SourceFiles0]
%FILE0%=
%FILE1%=
[Strings]
FILE0="EduSphere.exe"
FILE1="install.bat"
"@
Set-Content -Encoding Ascii -Path $sedPath -Value $sed

if (Test-Path $targetExe) {
    Remove-Item -Force $targetExe
}

& $iexpress /N /Q $sedPath
$deadline = (Get-Date).AddMinutes(10)
$previousLength = -1
$stableChecks = 0
while ($stableChecks -lt 3) {
    if ((Get-Date) -ge $deadline) {
        throw "Timed out waiting for IExpress to create the installer."
    }
    if (Test-Path $targetExe) {
        $length = (Get-Item $targetExe).Length
        if ($length -gt 0 -and $length -eq $previousLength) {
            $stableChecks++
        } else {
            $stableChecks = 0
        }
        $previousLength = $length
    }
    Start-Sleep -Seconds 2
}

Move-Item -Force $targetExe $distTargetExe
Write-Output "Installer created: $distTargetExe"
