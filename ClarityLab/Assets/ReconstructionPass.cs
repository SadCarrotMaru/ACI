using System;
using UnityEngine;
using UnityEngine.Experimental.Rendering;
using UnityEngine.Rendering;
using UnityEngine.Rendering.RenderGraphModule;
using UnityEngine.Rendering.RenderGraphModule.Util;
using UnityEngine.Rendering.Universal;

internal sealed class ReconstructionPass : ScriptableRenderPass, IDisposable
{
    readonly Material material;
    bool lanczos, sharpen;

    public ReconstructionPass()
    {
        var shader = Resources.Load<Shader>("Reconstruction");
        if (!shader || !shader.isSupported)
            throw new InvalidOperationException("ClarityLab: missing or unsupported Reconstruction shader.");
        material = CoreUtils.CreateEngineMaterial(shader);
        requiresIntermediateTexture = true;
        renderPassEvent = RenderPassEvent.AfterRenderingPostProcessing;
    }

    public void Select(string method, float amount)
    {
        lanczos = method == "lanczos4";
        sharpen = amount > 0;
        material.SetFloat("_Amount", amount);
        material.SetFloat("_Adaptive", method == "adaptive050" || method == "adaptive_no_clip" ? 1 : 0);
        material.SetFloat("_Limit", method == "adaptive050" ? 1 : 0);
    }

    public override void RecordRenderGraph(RenderGraph graph, ContextContainer frameData)
    {
        var resources = frameData.Get<UniversalResourceData>();
        if (resources.isActiveTargetBackBuffer)
            throw new InvalidOperationException("ClarityLab needs the intermediate camera color texture.");
        var camera = frameData.Get<UniversalCameraData>().camera;
        var source = resources.activeColorTexture;
        var desc = graph.GetTextureDesc(source);
        desc.clearBuffer = false;
        desc.filterMode = FilterMode.Point;
        var outputFormat = desc.colorFormat;

        // Match the RGB8 input of the OpenCV evaluator before interpolating in encoded space.
        desc.name = "ClarityLab RGB8";
        desc.colorFormat = GraphicsFormat.R8G8B8A8_UNorm;
        var encoded = graph.CreateTexture(desc);
        graph.AddBlitPass(new RenderGraphUtils.BlitMaterialParameters(source, encoded, material, 0), desc.name);

        desc.width = camera.pixelWidth;
        desc.height = camera.pixelHeight;
        desc.name = lanczos ? "ClarityLab Lanczos-4" : "ClarityLab Bicubic";
        desc.colorFormat = sharpen ? GraphicsFormat.R16G16B16A16_SFloat : outputFormat;
        var resized = graph.CreateTexture(desc);
        graph.AddBlitPass(new RenderGraphUtils.BlitMaterialParameters(encoded, resized, material, lanczos ? 2 : 1), desc.name);
        if (sharpen)
        {
            desc.name = "ClarityLab Sharpen";
            desc.colorFormat = outputFormat;
            var result = graph.CreateTexture(desc);
            graph.AddBlitPass(new RenderGraphUtils.BlitMaterialParameters(resized, result, material, 3), desc.name);
            resized = result;
        }
        resources.cameraColor = resized;
    }

    public void Dispose() => CoreUtils.Destroy(material);
}
