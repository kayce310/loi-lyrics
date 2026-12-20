# Reads the current Windows media session (Spotify, browsers, any media app)
# and prints a small JSON object on stdout.
$ErrorActionPreference = 'Stop'

try {
    [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
} catch { }

function Write-Result($obj) {
    [Console]::Out.Write(($obj | ConvertTo-Json -Compress -Depth 4))
}

try {
    Add-Type -AssemblyName System.Runtime.WindowsRuntime

    $asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
            $_.Name -eq 'AsTask' -and
            $_.GetParameters().Count -eq 1 -and
            $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
        })[0]

    function Await($WinRtTask, $ResultType) {
        $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
        $netTask = $asTask.Invoke($null, @($WinRtTask))
        $netTask.Wait(-1) | Out-Null
        $netTask.Result
    }

    [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType = WindowsRuntime] | Out-Null
    $manager = Await ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager]::RequestAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager])

    $session = $manager.GetCurrentSession()
    if (-not $session) {
        Write-Result @{ ok = $false; reason = 'no-session' }
        exit 0
    }

    $props = Await ($session.TryGetMediaPropertiesAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties])
    $playback = $session.GetPlaybackInfo()
    $timeline = $session.GetTimelineProperties()

    # Album art (optional, best effort).
    $art = $null
    try {
        $thumbRef = $props.Thumbnail
        if ($thumbRef) {
            $stream = Await ($thumbRef.OpenReadAsync()) ([Windows.Storage.Streams.IRandomAccessStreamWithContentType])
            $size = [int]$stream.Size
            if ($size -gt 0 -and $size -lt 3000000) {
                $mime = $stream.ContentType
                [Windows.Storage.Streams.DataReader, Windows.Storage, ContentType = WindowsRuntime] | Out-Null
                $reader = [Windows.Storage.Streams.DataReader]::new($stream)
                Await ($reader.LoadAsync([uint32]$size)) ([uint32]) | Out-Null
                $bytes = New-Object byte[] $size
                $reader.ReadBytes($bytes)
                $reader.Dispose()
                $stream.Dispose()
                if ($mime) {
                    $art = 'data:' + $mime + ';base64,' + [Convert]::ToBase64String($bytes)
                }
            }
            else {
                $stream.Dispose()
            }
        }
    }
    catch {
        $art = $null
    }

    $status = $playback.PlaybackStatus.ToString()

    Write-Result @{
        ok          = $true
        title       = $props.Title
        artist      = $props.Artist
        album       = $props.AlbumTitle
        art         = $art
        app         = $session.SourceAppUserModelId
        playing     = ($status -eq 'Playing')
        status      = $status
        position    = [math]::Round($timeline.Position.TotalSeconds, 2)
        duration    = [math]::Round($timeline.EndTime.TotalSeconds, 2)
        lastUpdated = $timeline.LastUpdatedTime.ToString('o')
    }
}
catch {
    Write-Result @{ ok = $false; reason = $_.Exception.Message }
}
