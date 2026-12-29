@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
if not exist "compose.yaml" goto incomplete
if not exist ".env.example" goto incomplete
if not exist "data\Models\EuropaPark_wait.joblib" goto incomplete
if not exist "data\EuropaPark_Data.zip" goto incomplete
if not exist "attractions\Attractions.csv" goto incomplete
docker compose version >nul 2>&1
if errorlevel 1 goto notready
docker info >nul 2>&1
if errorlevel 1 goto notready
set "PARKPILOT_NO_BROWSER="
if /i "%~1"=="--no-browser" set "PARKPILOT_NO_BROWSER=1"

powershell.exe -NoLogo -NoProfile -STA -Command ^
 "$ErrorActionPreference = 'Stop';" ^
 "Add-Type -AssemblyName System.Windows.Forms; Add-Type -AssemblyName System.Drawing;" ^
 "[Windows.Forms.Application]::EnableVisualStyles();" ^
 "$form = New-Object Windows.Forms.Form;" ^
 "$form.Text = 'ParkPilot AI - Europa-Park'; $form.StartPosition = 'CenterScreen';" ^
 "$form.FormBorderStyle = 'FixedDialog'; $form.MaximizeBox = $false; $form.MinimizeBox = $false;" ^
 "$form.ClientSize = [Drawing.Size]::new(552,263); $form.AutoScaleMode = 'Dpi';" ^
 "$form.Font = [Drawing.Font]::new('Segoe UI',10); $form.TopMost = $true;" ^
 "function New-ParkLabel($text,$y,$h) {" ^
 "  $l = New-Object Windows.Forms.Label; $l.SetBounds(20,$y,512,$h); $l.Text=$text; $form.Controls.Add($l); return $l" ^
 "};" ^
 "$title = New-ParkLabel 'Gemini API key' 17 31; $title.Font=[Drawing.Font]::new('Segoe UI',13,[Drawing.FontStyle]::Bold);" ^
 "$null = New-ParkLabel 'Enter your key to use AI chat and answers with sources.' 54 25;" ^
 "$field = New-Object Windows.Forms.TextBox; $field.SetBounds(20,84,512,30); $field.UseSystemPasswordChar=$true; $form.Controls.Add($field);" ^
 "$null = New-ParkLabel 'Without a key you can still check waits, plan a visit using the controls, view the map and save trips.' 123 46;" ^
 "$null = New-ParkLabel 'Run Stop.bat after use to remove the containers and their settings.' 171 27;" ^
 "function New-ParkButton($label,$x,$width,$result) {" ^
 "  $b = New-Object Windows.Forms.Button; $b.SetBounds($x,208,$width,36); $b.Text=$label; $b.DialogResult=$result; $form.Controls.Add($b); return $b" ^
 "};" ^
 "$go = New-ParkButton 'Start with Gemini' 20 163 'OK'; $go.Enabled = $false;" ^
 "$skip = New-ParkButton 'Start without a key' 194 186 'Ignore';" ^
 "$cancel = New-ParkButton 'Cancel' 392 140 'Cancel';" ^
 "$field.Add_TextChanged({$go.Enabled = $field.Text.Trim().Length -gt 0});" ^
 "$form.AcceptButton=$go; $form.CancelButton=$cancel; $form.Add_Shown({[void]$field.Focus()});" ^
 "try {" ^
 "  $choice = $form.ShowDialog();" ^
 "  if ($choice -eq 'OK') { $env:GOOGLE_API_KEY = $field.Text.Trim() }" ^
 "  elseif ($choice -eq 'Ignore') { $env:GOOGLE_API_KEY = $null }" ^
 "  else { Write-Host 'Launch cancelled.'; exit 0 };" ^
 "  $env:GEMINI_API_KEY = $null;" ^
 "} finally { $field.Clear(); $form.Dispose() };" ^
 "try {" ^
 "  Write-Host 'Starting ParkPilot. Keep this window open. The first download may take several minutes.';" ^
 "  docker compose --env-file .env.example up -d --no-build --wait --wait-timeout 600;" ^
 "  if ($LASTEXITCODE -ne 0) { exit 1 }" ^
 "} finally { $env:GOOGLE_API_KEY = $null };" ^
 "$address = docker compose --env-file .env.example port frontend 8510;" ^
 "if ($LASTEXITCODE -ne 0 -or $address -notmatch ':(\d+)$') { throw 'Cannot find the website port.' };" ^
 "$url='http://127.0.0.1:'+$Matches[1]+'/';" ^
 "$status=Invoke-RestMethod -Uri ($url+'api/health') -TimeoutSec 15;" ^
 "if ($status.database -ne 'ready' -or [bool]$status.agent_configured -ne ($choice -eq 'OK')) { throw 'Check the database and the selected chat mode, then restart.' };" ^
 "Write-Host ('ParkPilot is ready at '+$url);" ^
 "if (-not $env:PARKPILOT_NO_BROWSER) { Start-Process -FilePath $url }"
if errorlevel 1 goto failed
popd
exit /b 0

:incomplete
echo Extract the complete ZIP first. Keep all files together in the ParkPilot folder.
goto failed
:notready
echo Open Docker Desktop and wait for the engine to start. Use Linux containers and Docker Compose v2.
:failed
echo ParkPilot could not finish starting. See README.md. Run Stop.bat to remove any containers created.
if /i not "%~1"=="--no-browser" pause
popd
exit /b 1
