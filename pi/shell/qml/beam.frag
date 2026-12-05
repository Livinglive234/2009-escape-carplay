// Headlight beam: brightest at the lamp, fading smoothly with distance from it to nothing at the
// beam's reach, and soft at the cone's edges (surfaces seen edge-on fade out). Added onto what's
// behind it. lampPos / beamLen come from CarModel.qml (scene units, cm).
VARYING vec3 vWorldPos;
VARYING vec3 vWorldNormal;

void MAIN()
{
    if (vWorldPos.y < groundY)                          // no light under the road
        discard;
    float t = clamp(distance(vWorldPos, lampPos) / beamLen, 0.0, 1.0);   // 0 at the lamp
    float fall = pow(1.0 - t, 2.0);
    vec3 view = normalize(CAMERA_POSITION - vWorldPos);
    float edge = pow(abs(dot(normalize(vWorldNormal), view)), 1.5);
    float a = strength * fall * edge;
    FRAGCOLOR = vec4(beamColor * a, a);
}
