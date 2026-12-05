// Road under the car (CarModel.qml): pass on each point's place on the ground.
VARYING vec3 vWorldPos;

void MAIN()
{
    vWorldPos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    POSITION = MODELVIEWPROJECTION_MATRIX * vec4(VERTEX, 1.0);
}
