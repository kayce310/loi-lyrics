# Enumerates every Windows media session (all media apps / browser tabs that
# expose one) and prints a JSON object on stdout. The server decides which one
# is playing and which should be shown.
$ErrorActionPreference = 'Stop'

try {
    [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
} catch { }

function Write-Result($obj) {
    [Console]::Out.Write(($obj | ConvertTo-Json -Compress -Depth 5))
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

    $sessions = @($manager.GetSessions())
    $current = $null
    try { $current = $manager.GetCurrentSession() } catch { $current = $null }
    $currentApp = ''
    $currentTitle = ''
    if ($current) {
        $currentApp = $current.SourceAppUserModelId
        try {
            $cprops = Await ($current.TryGetMediaPropertiesAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties])
            $currentTitle = ($cprops.Title + '').Trim()
        }
        catch { }
    }

    $list = @()
    foreach ($session in $sessions) {
        try {
            $props = Await ($session.TryGetMediaPropertiesAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties])
            $title = ($props.Title + '').Trim()
            if (-not $title) { continue }

            $playback = $session.GetPlaybackInfo()
            $status = $playback.PlaybackStatus.ToString()
            $timeline = $session.GetTimelineProperties()

            # Album art (optional, best effort), capped at 1.5 MB per session.
            $art = $null
            try {
                $thumbRef = $props.Thumbnail
                if ($thumbRef) {
                    $stream = Await ($thumbRef.OpenReadAsync()) ([Windows.Storage.Streams.IRandomAccessStreamWithContentType])
                    $size = [int]$stream.Size
                    if ($size -gt 0 -and $size -lt 1500000) {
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

            $app = $session.SourceAppUserModelId
            $isCurrent = $false
            if ($current) {
                $isCurrent = ($app -eq $currentApp) -and ($title -eq $currentTitle)
            }

            $list += @{
                app         = $app
                isCurrent   = $isCurrent
                title       = $title
                artist      = ($props.Artist + '').Trim()
                album       = ($props.AlbumTitle + '').Trim()
                art         = $art
                playing     = ($status -eq 'Playing')
                status      = $status
                position    = [math]::Round($timeline.Position.TotalSeconds, 2)
                duration    = [math]::Round($timeline.EndTime.TotalSeconds, 2)
                lastUpdated = $timeline.LastUpdatedTime.ToString('o')
            }
        }
        catch { }
    }

    Write-Result @{ ok = $true; sessions = @($list) }
}
catch {
    Write-Result @{ ok = $false; reason = $_.Exception.Message; sessions = @() }
}
