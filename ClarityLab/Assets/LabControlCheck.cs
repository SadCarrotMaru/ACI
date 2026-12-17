using System;
using System.Collections;
using System.IO;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.LowLevel;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using UnityEngine.SceneManagement;

public sealed class LabControlCheck : MonoBehaviour
{
    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
    static void Check()
    {
        if (Array.IndexOf(Environment.GetCommandLineArgs(), "-labCheck") < 0) return;
        var go = new GameObject("Control test");
        DontDestroyOnLoad(go);
        go.AddComponent<LabControlCheck>();
    }

    Keyboard keys;
    IEnumerator Press(params Key[] keysToPress)
    {
        InputSystem.QueueStateEvent(keys, new KeyboardState(keysToPress));
        yield return null;
        yield return null;
        InputSystem.QueueStateEvent(keys, new KeyboardState());
        yield return null;
        yield return null;
    }

    IEnumerator Start()
    {
        Application.logMessageReceived += (message, trace, type) =>
        {
            if (type == LogType.Exception || type == LogType.Error) Application.Quit(1);
        };
        keys = InputSystem.AddDevice<Keyboard>();
        for (int i = 0; i < 30; i++) yield return null;
        var pipeline = (UniversalRenderPipelineAsset)GraphicsSettings.currentRenderPipeline;
        var folder = Path.Combine(Application.persistentDataPath, "Check");
        Directory.CreateDirectory(folder);
        yield return Press(Key.LeftShift, Key.M);
        yield return Press(Key.S);
        if (pipeline.upscalingFilter != UpscalingFilterSelection.Linear ||
            !Mathf.Approximately(pipeline.renderScale, 2f / 3)) throw new Exception("M/S");
        yield return Press(Key.M);
        yield return Press(Key.S);
        if (pipeline.renderScale != .25f || pipeline.upscalingFilter != UpscalingFilterSelection.FSR)
            throw new Exception("Quarter-scale FSR");
        yield return Press(Key.C);
        if (!FindFirstObjectByType<UnityEngine.UI.RawImage>().texture) throw new Exception("C");
        ScreenCapture.CaptureScreenshot(Path.Combine(folder, "split.png"));
        yield return new WaitForEndOfFrame();
        InputSystem.QueueStateEvent(keys, new KeyboardState(Key.R));
        yield return null;
        yield return null;
        if (pipeline.renderScale != 1 || pipeline.upscalingFilter != UpscalingFilterSelection.Linear)
            throw new Exception("R");
        ScreenCapture.CaptureScreenshot(Path.Combine(folder, "reference.png"));
        yield return new WaitForEndOfFrame();
        yield return Press(Key.C);
        if (pipeline.upscalingFilter != UpscalingFilterSelection.FSR || pipeline.renderScale != .25f)
            throw new Exception("Restore quarter-scale FSR");
        yield return Press(Key.S);
        var initial = Camera.main.transform.position;
        yield return Press(Key.V);
        if (initial == Camera.main.transform.position) throw new Exception("V");
        yield return Press(Key.Space);
        var moving = Camera.main.transform.position;
        var label = GameObject.Find("Controls/Method/Label").GetComponent<TMPro.TextMeshProUGUI>();
        foreach (string method in new[] { "Bicubic", "Lanczos-4", "Bicubic + USM 0,25", "Bicubic + USM 0,50",
                     "Bicubic + USM 1,00", "Adaptiv 0,50", "Adaptiv fără limitare", "Biliniar", "FSR 1" })
        {
            yield return Press(Key.M);
            if (!label.text.Contains(method + "   ·   50%")) throw new Exception(label.text);
            yield return Press(Key.S);
            if (!label.text.Contains(method + "   ·   66,7%")) throw new Exception(label.text);
            yield return Press(Key.S);
            if (pipeline.renderScale != .25f ||
                !label.text.Contains($"{method}   ·   25%   ({Screen.width / 4}×{Screen.height / 4})"))
                throw new Exception(label.text);
            yield return Press(Key.S);
            if (pipeline.renderScale != .5f || !label.text.Contains(method + "   ·   50%"))
                throw new Exception("Scale wrap: " + label.text);
        }
        yield return new WaitForSecondsRealtime(.2f);
        if (moving == Camera.main.transform.position) throw new Exception("Move");
        yield return Press(Key.Space);
        var frozen = Camera.main.transform.position;
        yield return new WaitForSecondsRealtime(.2f);
        if (frozen != Camera.main.transform.position) throw new Exception("Pause");
        for (int i = 1; i <= 3; i++)
        {
            yield return Press(Key.Tab);
            yield return new WaitForSecondsRealtime(.6f);
            if (SceneManager.GetActiveScene().buildIndex != i % 3) throw new Exception("Tab");
        }
        Debug.Log("Controls verified: " + folder);
        Application.Quit(0);
    }
}
