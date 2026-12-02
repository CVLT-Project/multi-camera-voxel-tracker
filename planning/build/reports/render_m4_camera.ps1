param(
    [string]$PdfDirectory = (Join-Path $PSScriptRoot 'output/pdf'),
    [string]$RenderDirectory = (Join-Path $PSScriptRoot 'tmp/m4-camera/rendered'),
    [int]$PageWidth = 1000,
    [int]$LimitPages = 0
)

# Offline Windows PDF renderer; no installed Python, Poppler or external service
# is needed. Intermediate images are retained under the report work folder.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
Add-Type -AssemblyName System.Drawing
[Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime] | Out-Null
[Windows.Storage.StorageFolder, Windows.Storage, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Pdf.PdfDocument, Windows.Data.Pdf, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Pdf.PdfPageRenderOptions, Windows.Data.Pdf, ContentType = WindowsRuntime] | Out-Null
[Windows.Storage.Streams.IRandomAccessStream, Windows.Storage.Streams, ContentType = WindowsRuntime] | Out-Null

$operationMethod = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetGenericArguments().Count -eq 1 -and
    $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1
$actionMethod = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and -not $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncAction'
} | Select-Object -First 1
function Wait-Operation($Operation, [Type]$ResultType) {
    $task = $operationMethod.MakeGenericMethod($ResultType).Invoke($null, @($Operation))
    $task.GetAwaiter().GetResult()
}
function Wait-Action($Action) {
    $task = $actionMethod.Invoke($null, @($Action))
    $task.GetAwaiter().GetResult() | Out-Null
}

$null = New-Item -ItemType Directory -Path $RenderDirectory -Force
$renderRoot = (Resolve-Path -LiteralPath $RenderDirectory).Path
$pdfRoot = (Resolve-Path -LiteralPath $PdfDirectory).Path
$reports = Get-ChildItem -LiteralPath $pdfRoot -Filter 'DRS_M4_Kamera_Team_CameraNode.pdf'
if (-not $reports) { throw 'The current CameraNode PDF was not found' }
foreach ($report in $reports) {
    $file = Wait-Operation ([Windows.Storage.StorageFile]::GetFileFromPathAsync($report.FullName)) ([Windows.Storage.StorageFile])
    $document = Wait-Operation ([Windows.Data.Pdf.PdfDocument]::LoadFromFileAsync($file)) ([Windows.Data.Pdf.PdfDocument])
    $node = [IO.Path]::GetFileNameWithoutExtension($report.Name)
    $target = Join-Path $renderRoot $node
    $null = New-Item -ItemType Directory -Path $target -Force
    $folder = Wait-Operation ([Windows.Storage.StorageFolder]::GetFolderFromPathAsync($target)) ([Windows.Storage.StorageFolder])
    $pageCount = [int]$document.PageCount
    if ($LimitPages -gt 0) { $pageCount = [Math]::Min($pageCount, $LimitPages) }
    for ($index = 0; $index -lt $pageCount; $index++) {
        $page = $document.GetPage($index)
        $options = New-Object Windows.Data.Pdf.PdfPageRenderOptions
        $options.DestinationWidth = $PageWidth
        $outputName = 'page-{0:D2}.png' -f ($index + 1)
        $outputFile = Wait-Operation ($folder.CreateFileAsync($outputName, [Windows.Storage.CreationCollisionOption]::ReplaceExisting)) ([Windows.Storage.StorageFile])
        $stream = Wait-Operation ($outputFile.OpenAsync([Windows.Storage.FileAccessMode]::ReadWrite)) ([Windows.Storage.Streams.IRandomAccessStream])
        Wait-Action ($page.RenderToStreamAsync($stream, $options))
        $stream.Dispose()
        $page.Dispose()
    }
    # Six-page contact sheets make every rendered page available for visual QA.
    $images = Get-ChildItem -LiteralPath $target -Filter 'page-*.png' | Where-Object {
        $_.BaseName -match '^page-(\d+)$' -and [int]$Matches[1] -le $pageCount
    } | Sort-Object Name
    for ($offset = 0; $offset -lt $images.Count; $offset += 6) {
        $sheet = New-Object System.Drawing.Bitmap 1500, 1500
        $graphics = [Drawing.Graphics]::FromImage($sheet)
        $graphics.Clear([Drawing.Color]::FromArgb(224, 232, 236))
        $graphics.InterpolationMode = [Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
        $font = New-Object Drawing.Font 'Arial', 12
        for ($cell = 0; $cell -lt 6 -and ($offset + $cell) -lt $images.Count; $cell++) {
            $inputImage = [Drawing.Image]::FromFile($images[$offset + $cell].FullName)
            $column = $cell % 3
            $row = [Math]::Floor($cell / 3)
            $x = 10 + $column * 500
            $y = 28 + $row * 750
            $drawHeight = [int](480 * $inputImage.Height / $inputImage.Width)
            $graphics.DrawImage($inputImage, [int]$x, [int]$y, 480, $drawHeight)
            $graphics.DrawString(('Page ' + ($offset + $cell + 1)), $font, [Drawing.Brushes]::Black, [single]$x, [single]($y - 22))
            $inputImage.Dispose()
        }
        $contactPath = Join-Path $target ('contact-{0:D2}.png' -f [int](1 + [Math]::Floor($offset / 6)))
        $sheet.Save($contactPath, [Drawing.Imaging.ImageFormat]::Png)
        $font.Dispose()
        $graphics.Dispose()
        $sheet.Dispose()
    }
    Write-Output ($report.Name + ': rendered ' + $pageCount + ' pages')
}
