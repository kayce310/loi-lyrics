# Records what this PC is currently playing (system audio output, WASAPI
# loopback) — no microphone involved — and writes a 16-bit mono WAV.
# Used for sources that do not reveal the song name on the same device.
param(
    [int]$Seconds = 8,
    [string]$Out = ""
)

$ErrorActionPreference = 'Stop'

try {
    [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
} catch { }

function Write-Result($obj) {
    [Console]::Out.Write(($obj | ConvertTo-Json -Compress -Depth 4))
}

if (-not $Out) {
    $Out = Join-Path $env:TEMP ("loi-loopback-" + [guid]::NewGuid().ToString("N") + ".wav")
}

$code = @"
using System;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;

namespace LoiLoopback
{
    [ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")]
    public class MMDeviceEnumeratorComObject { }

    [Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    internal interface IMMDeviceEnumerator
    {
        [PreserveSig] int EnumAudioEndpoints(int dataFlow, int stateMask, out IntPtr devices);
        [PreserveSig] int GetDefaultAudioEndpoint(int dataFlow, int role, [MarshalAs(UnmanagedType.Interface)] out IMMDevice device);
    }

    [Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    internal interface IMMDevice
    {
        [PreserveSig] int Activate(ref Guid iid, int clsCtx, IntPtr activationParams, [MarshalAs(UnmanagedType.IUnknown)] out object iface);
        [PreserveSig] int OpenPropertyStore(int stgmAccess, out IntPtr properties);
        [PreserveSig] int GetId([MarshalAs(UnmanagedType.LPWStr)] out string id);
        [PreserveSig] int GetState(out int state);
    }

    [Guid("1CB9AD4C-DBFA-4c32-B178-C2F568A703B2"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    internal interface IAudioClient
    {
        [PreserveSig] int Initialize(int shareMode, int streamFlags, long hnsBufferDuration, long hnsPeriodicity, IntPtr format, IntPtr audioSessionGuid);
        [PreserveSig] int GetBufferSize(out int bufferFrames);
        [PreserveSig] int GetStreamLatency(out long latency);
        [PreserveSig] int GetCurrentPadding(out int padding);
        [PreserveSig] int IsFormatSupported(int shareMode, IntPtr format, out IntPtr closest);
        [PreserveSig] int GetMixFormat(out IntPtr format);
        [PreserveSig] int GetDevicePeriod(out long defaultPeriod, out long minimumPeriod);
        [PreserveSig] int Start();
        [PreserveSig] int Stop();
        [PreserveSig] int Reset();
        [PreserveSig] int SetEventHandle(IntPtr eventHandle);
        [PreserveSig] int GetService(ref Guid iid, [MarshalAs(UnmanagedType.IUnknown)] out object service);
    }

    [Guid("C8ADBD64-E71E-48A0-A4DE-185C395CD317"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    internal interface IAudioCaptureClient
    {
        [PreserveSig] int GetBuffer(out IntPtr data, out int numFrames, out int flags, out long devicePosition, out long qpcPosition);
        [PreserveSig] int ReleaseBuffer(int numFramesRead);
        [PreserveSig] int GetNextPacketSize(out int numFramesInNextPacket);
    }

    public class RecordResult
    {
        public bool Ok;
        public int Frames;
        public int Rate;
        public double Rms;
        public bool Silent;
        public string Error = "";
    }

    public static class Recorder
    {
        private const int AUDCLNT_SHAREMODE_SHARED = 0;
        private const int AUDCLNT_STREAMFLAGS_LOOPBACK = 0x00020000;
        private const int AUDCLNT_BUFFERFLAGS_SILENT = 0x2;

        public static RecordResult Record(int seconds, string outPath)
        {
            RecordResult res = new RecordResult();
            IMMDeviceEnumerator enumerator = null;
            IMMDevice device = null;
            IAudioClient client = null;
            IAudioCaptureClient capture = null;
            IntPtr fmt = IntPtr.Zero;
            bool started = false;
            try
            {
                if (seconds < 1) seconds = 1;
                if (seconds > 12) seconds = 12;
                enumerator = (IMMDeviceEnumerator)(new MMDeviceEnumeratorComObject());
                int hr = enumerator.GetDefaultAudioEndpoint(0, 0, out device);
                if (hr != 0 || device == null) { res.Error = "no-output-device (0x" + hr.ToString("X8") + ")"; return res; }

                Guid iidClient = typeof(IAudioClient).GUID;
                object clientObj;
                hr = device.Activate(ref iidClient, 1, IntPtr.Zero, out clientObj);
                if (hr != 0 || clientObj == null) { res.Error = "activate-failed (0x" + hr.ToString("X8") + ")"; return res; }
                client = (IAudioClient)clientObj;

                hr = client.GetMixFormat(out fmt);
                if (hr != 0 || fmt == IntPtr.Zero) { res.Error = "mix-format-failed (0x" + hr.ToString("X8") + ")"; return res; }

                int tag = ((int)Marshal.ReadInt16(fmt, 0)) & 0xFFFF;
                int channels = ((int)Marshal.ReadInt16(fmt, 2)) & 0xFFFF;
                int rate = Marshal.ReadInt32(fmt, 4);
                int bits = ((int)Marshal.ReadInt16(fmt, 14)) & 0xFFFF;
                bool isFloat = tag == 3;
                if (tag == 0xFFFE)
                {
                    int subFormat = Marshal.ReadInt32(fmt, 24);
                    isFloat = subFormat == 3;
                }
                bool isPcm16 = !isFloat && bits == 16;
                if (channels < 1 || rate < 8000 || (!isFloat && !isPcm16))
                {
                    res.Error = "unsupported-format (tag=" + tag + ", bits=" + bits + ", ch=" + channels + ")";
                    return res;
                }

                hr = client.Initialize(AUDCLNT_SHAREMODE_SHARED, AUDCLNT_STREAMFLAGS_LOOPBACK, 10000000L, 0L, fmt, IntPtr.Zero);
                if (hr != 0) { res.Error = "init-failed (0x" + hr.ToString("X8") + ")"; return res; }

                Guid iidCapture = typeof(IAudioCaptureClient).GUID;
                object captureObj;
                hr = client.GetService(ref iidCapture, out captureObj);
                if (hr != 0 || captureObj == null) { res.Error = "capture-service-failed (0x" + hr.ToString("X8") + ")"; return res; }
                capture = (IAudioCaptureClient)captureObj;

                int targetFrames = rate * seconds;
                short[] mono = new short[targetFrames];
                int written = 0;
                double sumSq = 0.0;

                hr = client.Start();
                if (hr != 0) { res.Error = "start-failed (0x" + hr.ToString("X8") + ")"; return res; }
                started = true;
                Stopwatch sw = Stopwatch.StartNew();
                long hardTimeout = (long)seconds * 1000L + 1000L;

                while (written < targetFrames && sw.ElapsedMilliseconds < hardTimeout)
                {
                    int packet;
                    int hrNext = capture.GetNextPacketSize(out packet);
                    if (hrNext != 0) break;
                    if (packet == 0)
                    {
                        Thread.Sleep(5);
                        continue;
                    }
                    IntPtr data;
                    int frames;
                    int flags;
                    long devPos;
                    long qpcPos;
                    int hrBuf = capture.GetBuffer(out data, out frames, out flags, out devPos, out qpcPos);
                    if (hrBuf != 0) break;
                    try
                    {
                        if (frames > 0 && data != IntPtr.Zero && (flags & AUDCLNT_BUFFERFLAGS_SILENT) == 0)
                        {
                            int take = frames;
                            int room = targetFrames - written;
                            if (take > room) take = room;
                            if (isFloat)
                            {
                                float[] buf = new float[frames * channels];
                                Marshal.Copy(data, buf, 0, buf.Length);
                                for (int i = 0; i < take; i++)
                                {
                                    double acc = 0.0;
                                    int off = i * channels;
                                    for (int c = 0; c < channels; c++) acc += buf[off + c];
                                    double v = acc / channels;
                                    if (v > 1.0) v = 1.0; else if (v < -1.0) v = -1.0;
                                    mono[written] = (short)(v * 32767.0);
                                    sumSq += v * v;
                                    written++;
                                }
                            }
                            else
                            {
                                short[] buf = new short[frames * channels];
                                Marshal.Copy(data, buf, 0, buf.Length);
                                for (int i = 0; i < take; i++)
                                {
                                    double acc = 0.0;
                                    int off = i * channels;
                                    for (int c = 0; c < channels; c++) acc += buf[off + c];
                                    double v = acc / channels / 32768.0;
                                    mono[written] = (short)(v * 32767.0);
                                    sumSq += v * v;
                                    written++;
                                }
                            }
                        }
                    }
                    finally
                    {
                        capture.ReleaseBuffer(frames);
                    }
                }

                client.Stop();
                started = false;

                double rms = written > 0 ? Math.Sqrt(sumSq / written) : 0.0;
                res.Frames = written;
                res.Rate = rate;
                res.Rms = rms;
                res.Silent = written < targetFrames / 4 || rms < 0.0005;
                res.Ok = true;

                int dataBytes = written * 2;
                using (FileStream fs = new FileStream(outPath, FileMode.Create, FileAccess.Write))
                using (BinaryWriter bw = new BinaryWriter(fs))
                {
                    bw.Write(System.Text.Encoding.ASCII.GetBytes("RIFF"));
                    bw.Write(36 + dataBytes);
                    bw.Write(System.Text.Encoding.ASCII.GetBytes("WAVE"));
                    bw.Write(System.Text.Encoding.ASCII.GetBytes("fmt "));
                    bw.Write(16);
                    bw.Write((short)1);
                    bw.Write((short)1);
                    bw.Write(rate);
                    bw.Write(rate * 2);
                    bw.Write((short)2);
                    bw.Write((short)16);
                    bw.Write(System.Text.Encoding.ASCII.GetBytes("data"));
                    bw.Write(dataBytes);
                    byte[] bytes = new byte[dataBytes];
                    Buffer.BlockCopy(mono, 0, bytes, 0, dataBytes);
                    bw.Write(bytes);
                }
                return res;
            }
            catch (Exception ex)
            {
                res.Ok = false;
                res.Error = ex.Message;
                return res;
            }
            finally
            {
                try { if (client != null && started) client.Stop(); } catch { }
                try { if (fmt != IntPtr.Zero) Marshal.FreeCoTaskMem(fmt); } catch { }
                try { if (capture != null) Marshal.ReleaseComObject(capture); } catch { }
                try { if (client != null) Marshal.ReleaseComObject(client); } catch { }
                try { if (device != null) Marshal.ReleaseComObject(device); } catch { }
                try { if (enumerator != null) Marshal.ReleaseComObject(enumerator); } catch { }
            }
        }
    }
}
"@

try {
    Add-Type -TypeDefinition $code -Language CSharp
    $res = [LoiLoopback.Recorder]::Record([int]$Seconds, [string]$Out)
    Write-Result @{
        ok     = [bool]$res.Ok
        frames = [int]$res.Frames
        rate   = [int]$res.Rate
        rms    = [double]$res.Rms
        silent = [bool]$res.Silent
        path   = $Out
        error  = $res.Error
    }
}
catch {
    Write-Result @{ ok = $false; error = $_.Exception.Message; path = $Out }
}
