# Copy this script beside the assembled Windows executable after setup.
# .\mounting_plate.ps1 -Exe .\WAO-CAD-7.0-x64.exe -OutDir .\plate-run
[CmdletBinding()]
param(
    [string]$Exe = '.\WAO-CAD-7.0-x64.exe',
    [string]$OutDir = '.\plate-run'
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$exePath = (Get-Item -LiteralPath $Exe -ErrorAction Stop).FullName
if ([IO.Path]::GetFileName($exePath) -like '*Setup*' -or ![IO.File]::Exists($exePath)) {
    throw 'Run setup first, then pass the assembled WAO CAD executable to -Exe.'
}
if (Test-Path -LiteralPath $OutDir) {
    throw "Output already exists. Choose a new -OutDir to preserve $OutDir."
}
$destination = (New-Item -ItemType Directory -Path $OutDir).FullName
$workspace = (New-Item -ItemType Directory -Path (Join-Path $destination 'workspace')).FullName

function Invoke-WaoPlateCommand([string]$Operation, [hashtable]$Body) {
    # Isolate only the child process. The caller's WAO_HOME is never changed.
    $config = [Diagnostics.ProcessStartInfo]::new()
    $config.FileName = $exePath
    $config.Arguments = "--call studio_$Operation"
    $config.WorkingDirectory = $workspace
    $config.EnvironmentVariables['WAO_HOME'] = $workspace
    $config.UseShellExecute = $false
    $config.CreateNoWindow = $true
    $config.RedirectStandardInput = $true
    $config.RedirectStandardOutput = $true
    $config.StandardOutputEncoding = [Text.Encoding]::UTF8
    $json = ConvertTo-Json -InputObject $Body -Depth 10 -Compress
    $process = [Diagnostics.Process]::Start($config)
    try {
        $process.StandardInput.WriteLine($json)
        $process.StandardInput.Close()
        $output = $process.StandardOutput.ReadToEnd()
        $process.WaitForExit()
        if ($process.ExitCode -ne 0 -or !$output) {
            throw "studio_$Operation failed with exit code $($process.ExitCode)."
        }
        $result = $output | ConvertFrom-Json
        if (!$result.ok) { throw "studio_$Operation failed. $($result.message)" }
        return $result
    } finally {
        $process.Dispose()
    }
}

function New-PlateFeatures([int]$Thickness) {
    # The box is centred on X and Y. Its bottom lies on the XY plane.
    @{ op='add'; shape='box'; w=80; d=50; h=$Thickness }
    foreach ($y in -15, 15) {
        # Extend each cutter 1 mm past each face at either thickness.
        @{
            op='cut'; shape='cylinder'; diameter=6
            x=-30; y=$y; z=-1; h=($Thickness + 2)
            pattern=@{ type='linear'; count=2; dx=60; dy=0 }
        }
    }
}

function Test-PlateSolid($Solid, [double]$Expected) {
    $volume = [double]$Solid.volume_mm3
    if (!$Solid.valid -or $Solid.faces -ne 10 -or
        !([Math]::Abs($volume - $Expected) -le 0.00001)) {
        throw "Unexpected solid. Expected 10 faces and $Expected mm^3."
    }
}

$id = 'plate'
$previous = $null
foreach ($thickness in 8, 12) {
    $part = @{ id=$id; name='Mounting plate'; features=@(New-PlateFeatures $thickness) }
    if ($previous) { $part.base = $previous }
    $expected = (80 * 50 - 4 * [Math]::PI * 3 * 3) * $thickness

    $preview = Invoke-WaoPlateCommand preview $part
    if ($preview.saved) { throw 'Unexpected write during preview.' }
    Test-PlateSolid $preview.report $expected
    Test-PlateSolid $preview.report.step $expected

    $saved = Invoke-WaoPlateCommand commit $part
    $revision = $saved.revision
    $target = if ($previous) { 'P0002' } else { 'P0001' }
    if (!$saved.saved -or $revision -ne $target) { throw "Expected $target." }
    $pinned = @{ id=$id; revision=$revision }
    $verified = Invoke-WaoPlateCommand verify $pinned
    Test-PlateSolid $verified.step $expected

    $exports = Invoke-WaoPlateCommand exports $pinned
    $source = [IO.Path]::GetFullPath($exports.files.'part.step')
    if (!$source.StartsWith($workspace + '\', [StringComparison]::OrdinalIgnoreCase)) {
        throw 'Unexpected export location.'
    }
    $file = Join-Path $destination "plate-$revision.step"
    [IO.File]::Copy($source, $file, $false)
    if ((Get-FileHash -LiteralPath $file).Hash -ne (Get-FileHash -LiteralPath $source).Hash) {
        throw "STEP copy differs from the verified source for $revision."
    }
    $previous = $revision
    '{0} | {1} mm | {2:F6} mm^3 | STEP valid | 10 faces' -f $revision, $thickness, $verified.step.volume_mm3
}

$current = Invoke-WaoPlateCommand inspect @{ id=$id }
$first = Invoke-WaoPlateCommand inspect @{ id=$id; revision='P0001' }
if ($current.revision -ne 'P0002' -or $current.base -ne 'P0001' -or
    ($current.history.revision -join ',') -ne 'P0002,P0001' -or
    $first.features[0].h -ne 8 -or $current.features[0].h -ne 12) {
    throw 'Unexpected history or dimensions.'
}
"History OK: P0001 -> P0002"
"STEP files: $destination"
"Editable WAO_HOME: $workspace"
