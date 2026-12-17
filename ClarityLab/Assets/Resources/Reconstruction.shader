Shader "Hidden/ClarityLab/Reconstruction"
{
    SubShader
    {
        Tags { "RenderPipeline"="UniversalPipeline" }
        Cull Off ZWrite Off ZTest Always
        HLSLINCLUDE
        #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
        #include "Packages/com.unity.render-pipelines.core/Runtime/Utilities/Blit.hlsl"

        float _Amount, _Adaptive, _Limit;

        float4 Encode(Varyings i) : SV_Target
        {
            float3 rgb = LOAD_TEXTURE2D_X(_BlitTexture, int2(i.positionCS.xy)).rgb;
            return float4(LinearToSRGB(rgb), 1);
        }

        float3 Read(int2 p, int2 size)
        {
            return LOAD_TEXTURE2D_X(_BlitTexture, clamp(p, 0, size - 1)).rgb;
        }

        // Cubic convolution, a = -0.75 (OpenCV INTER_CUBIC).
        float4 CubicWeights(float t)
        {
            float u = 1 - t;
            return float4(-0.75 * t * u * u, 1 + t * t * (1.25 * t - 2.25),
                          1 + u * u * (1.25 * u - 2.25), -0.75 * u * t * t);
        }

        float4 Bicubic(Varyings i) : SV_Target
        {
            int2 size = int2(_BlitTexture_TexelSize.zw);
            float2 p = i.texcoord * size - 0.5;
            int2 origin = int2(floor(p)) - 1;
            float4 wx = CubicWeights(frac(p.x)), wy = CubicWeights(frac(p.y));
            float3 rgb = 0;
            [unroll] for (int y = 0; y < 4; ++y)
            [unroll] for (int x = 0; x < 4; ++x)
                rgb += Read(origin + int2(x,y), size) * wx[x] * wy[y];
            rgb = saturate(rgb);
            return float4(_Amount > 0 ? rgb : SRGBToLinear(rgb), 1);
        }

        float LanczosWeight(float distance)
        {
            float x = distance * PI;
            return abs(x) < 0.0001 ? 1 : 4 * sin(x) * sin(0.25 * x) / (x * x);
        }

        float4 Lanczos(Varyings i) : SV_Target
        {
            int2 size = int2(_BlitTexture_TexelSize.zw);
            float2 p = i.texcoord * size - 0.5;
            int2 origin = int2(floor(p)) - 3;
            float2 weights[8];
            float2 sums = 0;
            [unroll] for (int k = 0; k < 8; ++k)
            {
                float2 d = k - 3 - frac(p);
                weights[k] = float2(LanczosWeight(d.x), LanczosWeight(d.y));
                sums += weights[k];
            }
            float3 rgb = 0;
            [unroll] for (int y = 0; y < 8; ++y)
            [unroll] for (int x = 0; x < 8; ++x)
                rgb += Read(origin + int2(x,y), size) * weights[x].x * weights[y].y;
            return float4(SRGBToLinear(saturate(rgb / (sums.x * sums.y))), 1);
        }

        static const float Gaussian[5] = { 0.054488685, 0.244201342, 0.402619947, 0.244201342, 0.054488685 };
        static const float3 LumaWeights = float3(0.2126, 0.7152, 0.0722);

        float4 Sharpen(Varyings i) : SV_Target
        {
            int2 size = int2(_BlitTexture_TexelSize.zw);
            int2 center = int2(i.positionCS.xy);
            float3 rgb = Read(center, size);
            float luma = dot(rgb, LumaWeights);
            float low = luma, high = luma, blur = 0;
            [unroll] for (int y = -2; y <= 2; ++y)
            [unroll] for (int x = -2; x <= 2; ++x)
            {
                // Reflect around the last valid pixel, as in BORDER_REFLECT_101.
                int2 p = abs(center + int2(x,y));
                p = min(p, 2 * (size - 1) - p);
                float sampleY = dot(Read(p, size), LumaWeights);
                blur += Gaussian[x+2] * Gaussian[y+2] * sampleY;
                if (abs(x) <= 1 && abs(y) <= 1)
                {
                    low = min(low, sampleY);
                    high = max(high, sampleY);
                }
            }
            float gain = _Amount / (1 + _Adaptive * 8 * (high - low));
            float target = luma + gain * (luma - blur);
            if (_Limit > 0) target = clamp(target, low, high);
            return float4(SRGBToLinear(saturate(rgb + (target - luma))), 1);
        }
        ENDHLSL
        Pass
        {
            Name "Encode"
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex Vert
            #pragma fragment Encode
            ENDHLSL
        }
        Pass
        {
            Name "Bicubic"
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex Vert
            #pragma fragment Bicubic
            ENDHLSL
        }
        Pass
        {
            Name "Lanczos4"
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex Vert
            #pragma fragment Lanczos
            ENDHLSL
        }
        Pass
        {
            Name "Sharpen"
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex Vert
            #pragma fragment Sharpen
            ENDHLSL
        }
    }
}
