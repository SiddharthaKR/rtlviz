# Launch VS Code with the rtlviz extension under test and capture screenshots on request.
$ErrorActionPreference = 'Stop'
$code = "$env:LOCALAPPDATA\Programs\Microsoft VS Code\Code.exe"
$ext = 'C:\Users\siddh\Documents\Personal\RTLVIZ\extension'
$ws = 'C:\Users\siddh\Documents\Personal\rtlviz-workbench\vscode-ws'
$shots = 'C:\Users\siddh\Documents\Personal\rtlviz-samples\vscode'
$userData = 'C:\Users\siddh\Documents\Personal\rtlviz-workbench\vscode-userdata'
New-Item -ItemType Directory -Force $shots | Out-Null
Remove-Item -Force -ErrorAction SilentlyContinue "$ws\integration-results.json", "$ws\shot-request.txt"
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$codeArgs = @("--extensionDevelopmentPath=$ext", "--extensionTestsPath=$ext\integration\run.js",
          "--user-data-dir=$userData", '--disable-extensions', '--disable-workspace-trust', '--new-window', $ws)
$p = Start-Process -FilePath $code -ArgumentList $codeArgs -PassThru
$deadline = (Get-Date).AddMinutes(20)
while (-not $p.HasExited -and (Get-Date) -lt $deadline) {
  if (Test-Path "$ws\shot-request.txt") {
    $name = (Get-Content "$ws\shot-request.txt" -Raw).Trim()
    $b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
    $bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size)
    $bmp.Save("$shots\$name.png", [System.Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose(); $bmp.Dispose()
    Remove-Item -Force "$ws\shot-request.txt"
  }
  Start-Sleep -Milliseconds 300
}
if (-not $p.HasExited) { Stop-Process -Id $p.Id -Force; "TIMEOUT" }
"exit=$($p.ExitCode)"
if (Test-Path "$ws\integration-results.json") { Get-Content "$ws\integration-results.json" -Raw }
Get-ChildItem $shots | Select-Object Name, Length | Format-Table -AutoSize | Out-String

