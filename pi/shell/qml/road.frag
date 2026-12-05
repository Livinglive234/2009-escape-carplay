// Road under the car: a single 12 ft lane with a yellow edge line on the left and a white one on
// the right (US), stretching ahead of the car and fading into the distance, scrolling past at
// the car's speed (travel, cm). Colors in linear light (the screen brightens them). Scene units:
// cm; front of the car towards -Z.
VARYING vec3 vWorldPos;

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p)
{
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}

void MAIN()
{
    float x = vWorldPos.x;
    float zw = vWorldPos.z;
    float z = zw - travel;                              // the road moves back as the car moves on
    float halfLane = 183.0;                                 // halfLane a 12 ft lane
    // asphalt: fine grain plus larger worn patches, so the movement shows
    vec3 col = vec3(0.013, 0.015, 0.02);
    col *= 0.8 + 0.25 * hash(floor(vec2(x, z) / 8.0)) + 0.35 * noise(vec2(x, z) / 140.0);
    // edge lines, 6 in wide, 8 in inside the pavement edge
    if (abs(x - (halfLane - 20.0)) < 7.5)
        col = vec3(0.3);                                // white, right
    if (abs(x + (halfLane - 20.0)) < 7.5)
        col = vec3(0.38, 0.2, 0.01);                    // yellow, left
    // the strip: just the lane, soft at its sides; from a little behind the car to far ahead
    float side = 1.0 - smoothstep(halfLane - 5.0, halfLane + 15.0, abs(x));
    // a little road behind the car, a long way ahead of it, the way it's going: forward = 1,
    // backward (reverse) = 0, eased in between
    float fwd = (1.0 - smoothstep(150.0, 450.0, zw)) * (1.0 - smoothstep(600.0, 2600.0, -zw));
    float rev = (1.0 - smoothstep(150.0, 450.0, -zw)) * (1.0 - smoothstep(600.0, 2600.0, zw));
    float a = 0.92 * shown * side * mix(rev, fwd, forward);
    FRAGCOLOR = vec4(col, a);
}
