using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using UnityEngine.SceneManagement;
using Object = UnityEngine.Object;

public static class LabBuilder
{
    const string Roads = "city-kit-roads", City = "city-kit-commercial";
    const string Industry = "city-kit-industrial", Nature = "nature-kit";
    const string Materials = "Assets/LabMaterials";
    static readonly Dictionary<string, Material> materials = new();

    static T Asset<T>(string path) where T : Object =>
        AssetDatabase.LoadAssetAtPath<T>(path) ?? throw new FileNotFoundException(path);

    static Material Surface(string pack, Material original, bool paved)
    {
        string key = paved ? "Paving" : pack == Nature ? original.name : pack;
        if (materials.TryGetValue(key, out var cached)) return cached;
        string path = $"{Materials}/{key}.mat";
        var shader = Shader.Find(paved ? "ClarityLab/Paving" : "Universal Render Pipeline/Lit");
        if (!shader || ShaderUtil.ShaderHasError(shader)) throw new InvalidOperationException(key);
        var mat = AssetDatabase.LoadAssetAtPath<Material>(path);
        if (!mat)
        {
            mat = new Material(shader);
            AssetDatabase.CreateAsset(mat, path);
        }
        if (paved) mat.SetTexture("_BaseMap", Asset<Texture2D>("Assets/Models/paving.jpg"));
        else
        {
            mat.SetFloat("_Smoothness", 0.12f);
            if (pack == Nature) mat.SetColor("_BaseColor", original.color);
            else mat.SetTexture("_BaseMap", Asset<Texture2D>($"Assets/Models/{pack}/Textures/colormap.png"));
        }
        EditorUtility.SetDirty(mat);
        materials[key] = mat;
        return mat;
    }

    static void Place(string pack, string model, float x, float z, float scale,
                      float yaw = 0, float floor = 0, bool paved = false)
    {
        var source = Asset<GameObject>($"Assets/Models/{pack}/{model}.obj");
        var instance = (GameObject)PrefabUtility.InstantiatePrefab(source);
        var transform = instance.transform;
        transform.localScale *= scale;
        transform.rotation = Quaternion.Euler(0, yaw, 0);
        var meshes = instance.GetComponentsInChildren<MeshRenderer>();
        var bounds = meshes.First().bounds;
        foreach (var renderer in meshes)
        {
            bounds.Encapsulate(renderer.bounds);
            renderer.sharedMaterials = renderer.sharedMaterials.Select(m => Surface(pack, m, paved)).ToArray();
            PrefabUtility.RecordPrefabInstancePropertyModifications(renderer);
        }
        transform.position += new Vector3(x - bounds.center.x, floor - bounds.min.y, z - bounds.center.z);
        PrefabUtility.RecordPrefabInstancePropertyModifications(transform);
    }

    static void Yard()
    {
        Place(Industry, "water-tower", -3, 13, 6);
        Place(Industry, "building-b", 11, 18, 9, -15);
        Place(Industry, "building-a", -14, 12, 10);
        Place(Industry, "chimney-large", 3, 25, 9);
        Place(Industry, "building-f", -2, 33, 12);
        for (int i = 0; i < 12; i++)
            Place(Roads, "construction-fence", -14 + 2.6f * i, 3 + 0.43f * i, 7, 80);
        for (int i = 0; i < 5; i++)
        {
            Place(Roads, "electricity-pole", 5 + i * 3, 1 + i * 5, 12);
            Place(Industry, i % 2 == 0 ? "shipping-container-a" : "shipping-container-b",
                  -9 + 1.85f * i, 8, 4.7f, -12);
            Place(Roads, "construction-cone", 1 + i * 1.6f, 2 + i * .5f, 7);
        }
        Place(Roads, "construction-barrier", -3.5f, 1, 9, 75);
        Place(Industry, "solar-panel-landscape-group", 7, 10, 4);
    }

    static void Square()
    {
        for (int i = 0; i < 6; i++)
        {
            Place(City, i % 2 == 0 ? "building-h" : "building-a", -11, -6 + i * 9, 8.5f, 90);
            Place(City, i % 2 == 0 ? "building-c" : "building-l", 12, -6 + i * 9, 8, -90);
            Place(Nature, i % 2 == 0 ? "tree_detailed" : "tree_default_fall", 5.4f, -2 + i * 6, 3);
            Place(Roads, "light-curved", -5, -2 + i * 7, 8, 90);
            Place(City, "detail-parasol-a", -3.7f, 4 + i * 4, 6);
        }
        Place(City, "building-skyscraper-c", 0, 37, 10);
        Place(Roads, "dumpster", 6, 2, 8, -15);
    }

    static void Avenue()
    {
        for (int i = -2; i <= 6; i++)
            Place(Roads, i == 0 || i == 3 ? "road-crossing" : "road-straight", 0, 9 * i, 9, 90, -.07f);
        for (int i = 0; i < 7; i++)
        {
            Place(City, i % 2 == 0 ? "building-skyscraper-a" : "building-c", -14, -6 + i * 11, 8, 90);
            Place(City, i % 2 == 0 ? "building-a" : "building-h", 13, -5 + i * 10, 9, -90);
            Place(Nature, i % 2 == 0 ? "tree_oak" : "tree_default_fall", -6, -1 + i * 7, 3.4f);
            Place(Nature, "tree_pineTallA", 6, -3 + i * 8, 3.6f);
            Place(Nature, "fence_simpleHigh", -5, 1 + i * 3, 2.8f, 90);
            Place(Roads, "light-curved", 3.95f, 5 + i * 8, 8, -90, .11f);
            Place(Nature, "grass_large", -5.7f, -3 + i * 4, 1.5f);
            Place(Nature, "rock_largeA", -6.6f, 1 + i * 5, 1.3f);
        }
        Place(Roads, "traffic-light", -3.9f, .5f, 9, 90, .11f);
        Place(Roads, "road-sign-stop", 3.95f, 1, 9, 90, .11f);
        Place(City, "building-skyscraper-c", 0, 62, 12);
    }

    static EditorBuildSettingsScene Create(string name, Vector3 position, Vector3 focus, Action populate)
    {
        var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
        var camera = new GameObject("Main Camera", typeof(Camera)).GetComponent<Camera>();
        camera.tag = "MainCamera";
        camera.transform.position = position;
        camera.transform.LookAt(focus);
        camera.fieldOfView = 52;
        camera.farClipPlane = 150;
        camera.allowHDR = camera.allowMSAA = false;
        camera.backgroundColor = new Color(.56f, .78f, .91f);
        camera.clearFlags = CameraClearFlags.SolidColor;
        var data = camera.GetUniversalAdditionalCameraData();
        data.renderPostProcessing = true;
        data.antialiasing = AntialiasingMode.None;
        var light = new GameObject("Sun", typeof(Light)).GetComponent<Light>();
        light.type = LightType.Directional;
        light.transform.rotation = Quaternion.Euler(48, -38, 0);
        light.intensity = 1.6f;
        light.color = new Color(1, .94f, .85f);
        light.shadows = LightShadows.Hard;
        light.shadowStrength = .85f;
        RenderSettings.sun = light;
        RenderSettings.ambientMode = AmbientMode.Trilight;
        RenderSettings.ambientSkyColor = new Color(.71f, .80f, .95f);
        RenderSettings.ambientEquatorColor = new Color(.58f, .63f, .68f);
        RenderSettings.ambientGroundColor = new Color(.53f, .46f, .42f);
        Place(Roads, "tile-low", 0, 20, 100, floor: -2, paved: true);
        populate();
        string path = $"Assets/Scenes/{name}.unity";
        if (!EditorSceneManager.SaveScene(scene, path)) throw new IOException(path);
        return new EditorBuildSettingsScene(path, true);
    }

    [MenuItem("ClarityLab/Rebuild benchmark scenes")]
    public static void Scenes()
    {
        if (!Application.isBatchMode && !EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
        if (!AssetDatabase.IsValidFolder(Materials)) AssetDatabase.CreateFolder("Assets", "LabMaterials");
        materials.Clear();
        foreach (string pack in new[] { Roads, Industry, City })
        {
            var tex = (TextureImporter)AssetImporter.GetAtPath($"Assets/Models/{pack}/Textures/colormap.png");
            tex.mipmapEnabled = false;
            tex.filterMode = FilterMode.Point;
            tex.textureCompression = TextureImporterCompression.Uncompressed;
            tex.SaveAndReimport();
        }
        var urp = Asset<UniversalRenderPipelineAsset>("Assets/Settings/PC_RPAsset.asset");
        urp.msaaSampleCount = 1;
        urp.supportsHDR = false;
        urp.renderScale = 1;
        urp.upscalingFilter = UpscalingFilterSelection.Linear;
        EditorUtility.SetDirty(urp);
        PlayerSettings.companyName = "ClarityLab";
        PlayerSettings.productName = "ClarityLab";
        PlayerSettings.enableFrameTimingStats = true;
        PlayerSettings.runInBackground = true;
        PlayerSettings.fullScreenMode = FullScreenMode.Windowed;
        PlayerSettings.defaultScreenWidth = 1280;
        PlayerSettings.defaultScreenHeight = 720;
        EditorBuildSettings.scenes = new[]
        {
            Create("Yard", new Vector3(1, 1.65f, -5), new Vector3(-1, 2.6f, 7), Yard),
            Create("Square", new Vector3(-.7f, 1.35f, -6), new Vector3(.5f, .35f, 2), Square),
            Create("Avenue", new Vector3(-1.35f, 2.1f, -8), new Vector3(1.5f, 3, 8), Avenue)
        };
        AssetDatabase.SaveAssets();
        EditorSceneManager.OpenScene(EditorBuildSettings.scenes[0].path);
    }

    public static void Build()
    {
        // The template's SSAO changes its noise pattern each frame, even for a stationary camera.
        var renderer = Asset<UniversalRendererData>("Assets/Settings/PC_Renderer.asset");
        foreach (var feature in renderer.rendererFeatures.Where(f => f.name == "ScreenSpaceAmbientOcclusion"))
        {
            feature.SetActive(false);
            EditorUtility.SetDirty(feature);
        }
        AssetDatabase.SaveAssets();
        var report = BuildPipeline.BuildPlayer(EditorBuildSettings.scenes.Select(s => s.path).ToArray(),
            "Build/ClarityLab.exe", BuildTarget.StandaloneWindows64, BuildOptions.None);
        if (report.summary.result != BuildResult.Succeeded) throw new InvalidOperationException("Build failed.");
    }
}
