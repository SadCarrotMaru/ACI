using System;
using System.Collections;
using System.IO;
using TMPro;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using UnityEngine.SceneManagement;

public sealed class LabPlayer : MonoBehaviour
{
    public const int Views = 4;
    static readonly (string id, string label, float amount)[] Methods =
    {
        ("linear", "Biliniar", 0),
        ("fsr", "FSR 1", 0),
        ("bicubic", "Bicubic", 0),
        ("lanczos4", "Lanczos-4", 0),
        ("usm025", "Bicubic + USM 0,25", .25f),
        ("usm050", "Bicubic + USM 0,50", .5f),
        ("usm100", "Bicubic + USM 1,00", 1f),
        ("adaptive050", "Adaptiv 0,50", .5f),
        ("adaptive_no_clip", "Adaptiv fără limitare", .5f)
    };
    public static readonly (string tag, float factor, string label)[] Scales =
    {
        ("50", .5f, "50%"),
        ("67", 2f / 3, "66,7%"),
        ("25", .25f, "25%")
    };
    public static int ModeCount => 1 + Scales.Length * Methods.Length;
    static int MethodIndex(int index) => (index - 1) % Methods.Length;
    static int ScaleIndex(int index) => (index - 1) / Methods.Length;
    public static string ModeName(int index) => index == 0 ? "native" :
        Methods[MethodIndex(index)].id + Scales[ScaleIndex(index)].tag;
    const string TemplateScene = "Assets/Scenes/SampleScene.unity";
    static readonly float[] Offsets = { 0, -1.2f, 1.35f, .45f };
    UniversalRenderPipelineAsset pipeline;
    ReconstructionPass reconstruction;
    bool customFilter;
    Camera eye;
    Vector3 origin;
    Quaternion direction;
    Canvas canvas;
    TextMeshProUGUI status, controls;
    UnityEngine.UI.RawImage original;
    RectTransform divider;
    int mode = 2, view;
    Vector2Int displaySize;
    bool moving, reference, switching, capturing;
    float phase;
    float initialScale, initialSharpness;
    bool initialOverride;
    UpscalingFilterSelection initialFilter;
    public int SceneIndex => SceneManager.GetActiveScene().buildIndex;
    public Camera Eye => eye;

    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
    static void Launch()
    {
        var scene = SceneManager.GetActiveScene();
        if (scene.path == TemplateScene ||
            (scene.buildIndex >= 0 && scene.buildIndex < SceneManager.sceneCountInBuildSettings))
            new GameObject("ClarityLab").AddComponent<LabPlayer>();
    }

    IEnumerator Start()
    {
        DontDestroyOnLoad(gameObject);
        if (SceneManager.GetActiveScene().path == TemplateScene)
        {
            const string yard = "Assets/Scenes/Yard.unity";
            if (!Application.CanStreamedLevelBeLoaded(yard))
            {
                Debug.LogError($"ClarityLab: add {yard} to the active build profile's scene list.");
                yield break;
            }
            yield return SceneManager.LoadSceneAsync(yard);
        }
        pipeline = GraphicsSettings.currentRenderPipeline as UniversalRenderPipelineAsset;
        if (!pipeline || !FSRUtils.IsSupported())
        {
            Debug.LogError("ClarityLab requires URP and Shader Model 4.5 for FSR 1.");
            Application.Quit(2);
            enabled = false;
            yield break;
        }
        initialScale = pipeline.renderScale;
        initialFilter = pipeline.upscalingFilter;
        initialOverride = pipeline.fsrOverrideSharpness;
        initialSharpness = pipeline.fsrSharpness;
        reconstruction = new ReconstructionPass();
        RenderPipelineManager.beginCameraRendering += EnqueueFilter;
        AttachCamera();
        var args = Environment.GetCommandLineArgs();
        int task = Array.FindIndex(args, s => s == "-labCapture" || s == "-labProfile");
        if (task >= 0)
        {
            if (task + 1 >= args.Length || args[task + 1].StartsWith("-"))
            {
                Debug.LogError("Expected a new output directory after " + args[task]);
                Application.Quit(2);
                yield break;
            }
            gameObject.AddComponent<LabRun>().Begin(this, args[task], Path.GetFullPath(args[task + 1]));
            yield break;
        }
        CreateOverlay();
        Refresh();
    }

    void OnDestroy()
    {
        RenderPipelineManager.beginCameraRendering -= EnqueueFilter;
        reconstruction?.Dispose();
        ClearComparison();
        if (!pipeline) return;
        pipeline.renderScale = initialScale;
        pipeline.upscalingFilter = initialFilter;
        pipeline.fsrOverrideSharpness = initialOverride;
        pipeline.fsrSharpness = initialSharpness;
    }

    void AttachCamera()
    {
        eye = Camera.main;
        origin = eye.transform.position;
        direction = eye.transform.rotation;
        Pose(view);
    }

    public IEnumerator Switch(int scene)
    {
        switching = true;
        ClearComparison();
        if (scene != SceneIndex)
        {
            yield return SceneManager.LoadSceneAsync(scene);
            AttachCamera();
        }
        switching = false;
        if (canvas) Refresh();
    }

    public void Pose(int index)
    {
        view = index;
        phase = 0;
        Move(0);
    }

    void Move(float offset)
    {
        var delta = new Vector3(Offsets[view] + offset, view == 3 ? 1.1f : 0, view == 3 ? 1.8f : 0);
        eye.transform.SetPositionAndRotation(origin + direction * delta, direction);
    }

    void EnqueueFilter(ScriptableRenderContext context, Camera camera)
    {
        if (customFilter && camera == eye)
            camera.GetUniversalAdditionalCameraData().scriptableRenderer.EnqueuePass(reconstruction);
    }

    public void Configure(int index)
    {
        if (index < 0 || index >= ModeCount) throw new ArgumentOutOfRangeException(nameof(index));
        var method = Methods[index == 0 ? 0 : MethodIndex(index)];
        customFilter = method.id != "linear" && method.id != "fsr";
        if (customFilter) reconstruction.Select(method.id, method.amount);
        pipeline.upscalingFilter = method.id == "fsr" ? UpscalingFilterSelection.FSR : UpscalingFilterSelection.Linear;
        pipeline.fsrOverrideSharpness = true;
        pipeline.fsrSharpness = .5f;
        pipeline.renderScale = index == 0 ? 1 : Scales[ScaleIndex(index)].factor;
    }

    void Update()
    {
        if (!canvas || !eye || switching || capturing) return;
        var k = Keyboard.current;
        if (k == null) return;
        bool refresh = displaySize.x != eye.pixelWidth || displaySize.y != eye.pixelHeight;
        if (k.tabKey.wasPressedThisFrame)
        {
            StartCoroutine(Switch((SceneIndex + 1) % SceneManager.sceneCountInBuildSettings));
            return;
        }
        if (k.hKey.wasPressedThisFrame)
        {
            status.transform.parent.gameObject.SetActive(!status.transform.parent.gameObject.activeSelf);
            controls.transform.parent.gameObject.SetActive(status.transform.parent.gameObject.activeSelf);
        }
        if (k.vKey.wasPressedThisFrame) { ClearComparison(); Pose((view + 1) % Views); refresh = true; }
        if (k.spaceKey.wasPressedThisFrame) { ClearComparison(); moving = !moving; refresh = true; }
        if (k.mKey.wasPressedThisFrame)
        {
            int step = k.shiftKey.isPressed ? -1 : 1;
            int first = mode - MethodIndex(mode);
            mode = first + (MethodIndex(mode) + step + Methods.Length) % Methods.Length;
            refresh = true;
        }
        if (k.sKey.wasPressedThisFrame)
        {
            mode = 1 + (mode - 1 + Methods.Length) % (ModeCount - 1);
            refresh = true;
        }
        if (k.rKey.isPressed != reference) { reference = k.rKey.isPressed; refresh = true; }
        if (k.cKey.wasPressedThisFrame && !reference)
        {
            if (!original.texture)
            {
                StartCoroutine(Compare());
                return;
            }
            ClearComparison();
            refresh = true;
        }
        if (original.texture)
        {
            if (original.texture.width != Screen.width || original.texture.height != Screen.height)
            {
                ClearComparison();
                refresh = true;
            }
            else if (Mouse.current != null && Mouse.current.delta.ReadValue().sqrMagnitude > 0)
            {
                float x = Mouse.current.position.ReadValue().x / Screen.width;
                Split(Mathf.Clamp(x, .02f, .98f));
            }
        }
        if (refresh) Refresh();
        if (moving && !reference)
        {
            phase += Time.unscaledDeltaTime * .65f;
            Move(.9f * Mathf.Sin(phase));
        }
        if (k.escapeKey.wasPressedThisFrame) Application.Quit();
    }

    IEnumerator Compare()
    {
        capturing = true;
        moving = false;
        Configure(0);
        canvas.enabled = false;
        yield return new WaitForEndOfFrame();
        // Backbuffer bytes are already display-encoded; sample the overlay as sRGB.
        var snapshot = new Texture2D(Screen.width, Screen.height, TextureFormat.RGB24, false, false)
        {
            filterMode = FilterMode.Point,
            wrapMode = TextureWrapMode.Clamp
        };
        snapshot.ReadPixels(new Rect(0, 0, Screen.width, Screen.height), 0, 0, false);
        snapshot.Apply(false, true);
        original.texture = snapshot;
        Split(.5f);
        canvas.enabled = true;
        capturing = false;
        Refresh();
    }

    void Split(float x)
    {
        x = Mathf.Round(x * Screen.width) / Screen.width;
        original.rectTransform.anchorMax = new Vector2(x, 1);
        original.uvRect = new Rect(0, 0, x, 1);
        divider.anchorMin = new Vector2(x, 0);
        divider.anchorMax = new Vector2(x, 1);
    }

    void ClearComparison()
    {
        if (!original || !original.texture) return;
        Destroy(original.texture);
        original.texture = null;
    }

    void Refresh()
    {
        int active = reference ? 0 : mode;
        Configure(active);
        string method = active == 0 ? "Nativ" : Methods[MethodIndex(active)].label;
        string scale = active == 0 ? "100%" : Scales[ScaleIndex(active)].label;
        displaySize = new Vector2Int(eye.pixelWidth, eye.pixelHeight);
        int width = Mathf.Max(1, (int)(displaySize.x * pipeline.renderScale));
        int height = Mathf.Max(1, (int)(displaySize.y * pipeline.renderScale));
        bool split = original.texture && !reference;
        original.enabled = split;
        divider.gameObject.SetActive(split);
        string left = split ? "Nativ   |   " : "";
        string scene = SceneManager.GetActiveScene().name;
        string title = scene switch
        {
            "Yard" => "Port industrial",
            "Square" => "Piață pavată",
            "Avenue" => "Bulevard",
            _ => scene
        };
        status.text = $"<color=#7CF1C5>CLARITY LAB</color>     {title}   /   Vedere {view + 1}       {left}" +
                      $"{method}   ·   {scale}   ({width}×{height})       {(moving && !reference ? "Mișcare" : "Cadru fix")}";
    }

    void CreateOverlay()
    {
        var panel = new GameObject("Controls", typeof(Canvas), typeof(UnityEngine.UI.CanvasScaler),
            typeof(UnityEngine.UI.GraphicRaycaster));
        panel.transform.SetParent(transform, false);
        canvas = panel.GetComponent<Canvas>();
        canvas.renderMode = RenderMode.ScreenSpaceOverlay;
        var scaler = panel.GetComponent<UnityEngine.UI.CanvasScaler>();
        scaler.uiScaleMode = UnityEngine.UI.CanvasScaler.ScaleMode.ScaleWithScreenSize;
        scaler.referenceResolution = new Vector2(1280, 720);
        scaler.matchWidthOrHeight = .5f;
        original = new GameObject("Native crop", typeof(UnityEngine.UI.RawImage)).GetComponent<UnityEngine.UI.RawImage>();
        original.rectTransform.SetParent(canvas.transform, false);
        original.rectTransform.anchorMin = Vector2.zero;
        original.rectTransform.sizeDelta = Vector2.zero;
        original.raycastTarget = false;
        var line = new GameObject("Divider", typeof(UnityEngine.UI.Image)).GetComponent<UnityEngine.UI.Image>();
        line.raycastTarget = false;
        line.color = new Color(.49f, .95f, .77f);
        divider = line.rectTransform;
        divider.SetParent(canvas.transform, false);
        divider.sizeDelta = new Vector2(2, 0);
        Split(.5f);
        var font = TMP_FontAsset.CreateFontAsset(Resources.Load<Font>("SourceSans3-Regular"));
        status = Bar("Method", 1, 26, font);
        controls = Bar("Keys", 0, 20, font);
        controls.text = "Tab  Scenă     V  Vedere     M / Shift+M  Metodă     S  Scară     Ține R  Original     C  Comparație cu mouse-ul     Spațiu  Mișcare / Pauză     H  Meniu     Esc  Ieșire";
    }

    TextMeshProUGUI Bar(string label, float y, int size, TMP_FontAsset font)
    {
        var strip = new GameObject(label, typeof(UnityEngine.UI.Image)).GetComponent<UnityEngine.UI.Image>();
        strip.rectTransform.SetParent(canvas.transform, false);
        strip.rectTransform.anchorMin = new Vector2(0, y);
        strip.rectTransform.anchorMax = new Vector2(1, y);
        strip.rectTransform.pivot = new Vector2(.5f, y);
        strip.rectTransform.sizeDelta = new Vector2(0, 54);
        strip.raycastTarget = false;
        strip.color = new Color(.025f, .06f, .105f, .93f);
        var text = new GameObject("Label", typeof(TextMeshProUGUI)).GetComponent<TextMeshProUGUI>();
        text.rectTransform.SetParent(strip.transform, false);
        text.rectTransform.anchorMin = Vector2.zero;
        text.rectTransform.anchorMax = Vector2.one;
        text.rectTransform.sizeDelta = new Vector2(-20, 0);
        text.font = font;
        text.enableAutoSizing = true;
        text.fontSizeMax = size;
        text.fontSizeMin = 12;
        text.alignment = TextAlignmentOptions.Center;
        text.raycastTarget = false;
        return text;
    }
}
