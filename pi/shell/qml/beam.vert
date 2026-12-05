// Headlight beam (CarModel.qml): pass on where each point is, so the fragment shader can fade the
// light by distance from the lamp.
VARYING vec3 vWorldPos;
VARYING vec3 vWorldNormal;

void MAIN()
{
    vWorldPos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    vWorldNormal = normalize(NORMAL_MATRIX * NORMAL);
    POSITION = MODELVIEWPROJECTION_MATRIX * vec4(VERTEX, 1.0);
}
