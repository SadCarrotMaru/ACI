using System;
using System.Collections;
using System.Globalization;
using System.IO;
using UnityEngine;
using UnityEngine.SceneManagement;

public sealed class LabRun : MonoBehaviour
{
    const int Width = 1920, Height = 1080, Warmup = 60, Samples = 120, Runs = 3;
    readonly WaitForEndOfFrame end = new();
    readonly FrameTiming[] timing = new FrameTiming[1];
    readonly FrameTiming[] frames = new FrameTiming[Samples];
    readonly double[] elapsed = new double[Samples];
    LabPlayer player;
    string output;

    public void Begin(LabPlayer lab, string task, string directory)
    {
        player = lab;
        output = directory;
        Application.logMessageReceived += OnError;
        if (Directory.Exists(output) && Directory.GetFileSystemEntries(output).Length > 0)
            throw new IOException("Use an empty directory: " + output);
        Directory.CreateDirectory(output);
        QualitySettings.vSyncCount = 0;
        Application.targetFrameRate = -1;
        Application.runInBackground = true;
        StartCoroutine(Run(task == "-labProfile"));
    }

    static void OnError(string message, string trace, LogType type)
    {
        if (type == LogType.Exception || type == LogType.Error || type == LogType.Assert)
            Application.Quit(3);
    }

    IEnumerator Run(bool profile)
    {
        for (int i = 0; i < 20; i++) yield return null;
        if (profile && (Screen.width != Width || Screen.height != Height))
            throw new InvalidOperationException($"Expected {Width}x{Height}, got {Screen.width}x{Screen.height}.");
        string info = $"Unity {Application.unityVersion}\n{SystemInfo.graphicsDeviceName}\n" +
            $"{SystemInfo.graphicsDeviceVersion}\n{SystemInfo.processorType}\n{SystemInfo.operatingSystem}\n" +
            $"{QualitySettings.names[QualitySettings.GetQualityLevel()]} | {QualitySettings.activeColorSpace} | " +
            $"{Width}x{Height} | FSR sharpness 0.5 | VSync off | FrameTiming: {FrameTimingManager.IsFeatureEnabled()}\n" +
            DateTime.UtcNow.ToString("O", CultureInfo.InvariantCulture);
        File.WriteAllText(Path.Combine(output, "environment.txt"), info);
        using (var csv = new StreamWriter(Path.Combine(output, profile ? "frames.csv" : "views.csv")))
        {
            csv.WriteLine(profile ? "scene,view,run,mode,frame,interval_ms,cpu_ms,main_ms,render_ms,gpu_ms" :
                "scene,view,x,y,z,qx,qy,qz,qw,fov");
            for (int scene = 0; scene < SceneManager.sceneCountInBuildSettings; scene++)
            {
                yield return player.Switch(scene);
                string name = SceneManager.GetActiveScene().name;
                for (int view = 0; view < LabPlayer.Views; view++)
                {
                    player.Pose(view);
                    if (profile) yield return Profile(csv, name, view);
                    else yield return Capture(csv, name, view);
                    csv.Flush();
                    Debug.Log($"Completed {name} / {view}");
                }
            }
        }
        Debug.Log("ClarityLab complete: " + output);
        Application.Quit(0);
    }

    IEnumerator Capture(StreamWriter csv, string scene, int view)
    {
        var cam = player.Eye;
        var p = cam.transform.position;
        var q = cam.transform.rotation;
        csv.WriteLine(FormattableString.Invariant($"{scene},{view},{p.x:R},{p.y:R},{p.z:R},{q.x:R},{q.y:R},{q.z:R},{q.w:R},{cam.fieldOfView}"));
        string prefix = Path.Combine(output, $"{scene}_{view}_");
        // Direct LR renders have their own target, no upscaling or resizing of the HR reference.
        foreach (var scale in LabPlayer.Scales)
            yield return Save(prefix + $"lr{scale.tag}.png", (int)(Width * scale.factor),
                              (int)(Height * scale.factor), 0);
        for (int mode = 0; mode < LabPlayer.ModeCount; mode++)
            yield return Save(prefix + LabPlayer.ModeName(mode) + ".png", Width, Height, mode);
    }

    IEnumerator Save(string path, int width, int height, int mode)
    {
        player.Configure(mode);
        var target = RenderTexture.GetTemporary(width, height, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB);
        player.Eye.targetTexture = target;
        yield return null;
        yield return end;
        var previous = RenderTexture.active;
        RenderTexture.active = target;
        var pixels = new Texture2D(width, height, TextureFormat.RGB24, false);
        pixels.ReadPixels(new Rect(0, 0, width, height), 0, 0, false);
        RenderTexture.active = previous;
        player.Eye.targetTexture = null;
        RenderTexture.ReleaseTemporary(target);
        File.WriteAllBytes(path, pixels.EncodeToPNG());
        Destroy(pixels);
    }

    static string Ms(double value) => value > 0 && double.IsFinite(value)
        ? value.ToString("F6", CultureInfo.InvariantCulture) : "";

    IEnumerator Profile(StreamWriter csv, string scene, int view)
    {
        int count = LabPlayer.ModeCount;
        bool available = FrameTimingManager.IsFeatureEnabled();
        for (int run = 0; run < Runs; run++)
        for (int slot = 0; slot < count; slot++)
        {
            int mode = (slot + run + view + player.SceneIndex) % count;
            string modeName = LabPlayer.ModeName(mode);
            player.Configure(mode);
            ulong last = 0;
            double previous = 0;
            for (int i = -Warmup; i < Samples; i++)
            {
                if (available) FrameTimingManager.CaptureFrameTimings();
                yield return end;
                double now = Time.realtimeSinceStartupAsDouble;
                if (i >= 0)
                {
                    elapsed[i] = (now - previous) * 1000;
                    frames[i] = default;
                    // FrameTimingManager has a readback delay and can repeat the last available sample.
                    if (available && FrameTimingManager.GetLatestTimings(1, timing) == 1 &&
                        timing[0].frameStartTimestamp > last)
                    {
                        frames[i] = timing[0];
                        last = timing[0].frameStartTimestamp;
                    }
                }
                previous = now;
            }
            for (int i = 0; i < Samples; i++)
            {
                var f = frames[i];
                csv.WriteLine($"{scene},{view},{run},{modeName},{i},{Ms(elapsed[i])}," +
                    $"{Ms(f.cpuFrameTime)},{Ms(f.cpuMainThreadFrameTime)},{Ms(f.cpuRenderThreadFrameTime)},{Ms(f.gpuFrameTime)}");
            }
        }
    }
}
