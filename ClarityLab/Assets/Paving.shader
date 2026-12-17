Shader "ClarityLab/Paving"
{
    Properties { _BaseMap("Paving", 2D) = "white" {} }
    SubShader
    {
        Tags { "RenderPipeline"="UniversalPipeline" "RenderType"="Opaque" }
        Pass
        {
            Tags { "LightMode"="UniversalForwardOnly" }
            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
            TEXTURE2D(_BaseMap);
            SAMPLER(sampler_BaseMap);
            struct Varyings { float4 clip : SV_POSITION; float3 world : TEXCOORD0; };
            Varyings Vert(float3 position : POSITION)
            {
                Varyings o;
                o.world = TransformObjectToWorld(position);
                o.clip = TransformWorldToHClip(o.world);
                return o;
            }
            half4 Frag(Varyings i) : SV_Target
            {
                // Kenney's tile samples a single palette color. Project the scan in metres.
                half3 color = SAMPLE_TEXTURE2D(_BaseMap, sampler_BaseMap, i.world.xz / 3.0).rgb;
                Light sun = GetMainLight(TransformWorldToShadowCoord(i.world));
                half3 direct = sun.color * saturate(sun.direction.y) * sun.shadowAttenuation;
                return half4(color * (SampleSH(half3(0,1,0)) + direct), 1);
            }
            ENDHLSL
        }
    }
}
