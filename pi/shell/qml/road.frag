// Road under the car: a single 12 ft lane with a yellow edge line on the left and a white one on
// the right (US), stretching ahead of the car and fading into the distance, scrolling past at
// the car's speed (travel, cm). Colors in linear light (the screen brightens them). Scene units:
// cm; front of the car towards -Z.
//
// Lit by the day (daylight: the car's light sensor, 0 dark .. 1 full day) and by the car's own
// lamps (levels and positions from CarModel.qml): headlight pools ahead (low beam wider and
// shorter, high beam further), fog lights, red tail/brake glow and a white reverse pool behind,
// amber turn signals at their corners.
VARYING vec3 vWorldPos;

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p)
{
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}

// A headlamp's pool on the road ahead of it: a widening cone, strongest a little ahead, fading
// out at its reach
float pool(vec2 p, vec3 lamp, float halfAngle, float reach)
{
    float ahead = lamp.z - p.y;                         // cm ahead of the lamp (front is -Z)
    if (ahead <= 0.0)
        return 0.0;
    float spread = 25.0 + ahead * tan(halfAngle);
    float cone = 1.0 - smoothstep(spread * 0.55, spread, abs(p.x - lamp.x));
    float fall = smoothstep(0.0, 250.0, ahead) * (1.0 - smoothstep(reach * 0.3, reach, ahead));
    return cone * fall;
}

// A soft round glow on the road round a lamp
float glow(vec2 p, vec3 lamp, float radius)
{
    return 1.0 - smoothstep(0.0, radius, length(p - lamp.xz));
}

void MAIN()
{
    float x = vWorldPos.x;
    float zw = vWorldPos.z;
    float z = zw - travel;                              // the road moves back as the car moves on
    vec2 p = vec2(x, zw);
    float halfLane = 183.0;                             // half a 12 ft lane
    // asphalt: fine grain plus larger worn patches, so the movement shows
    vec3 albedo = vec3(0.013, 0.015, 0.02);
    albedo *= 0.8 + 0.25 * hash(floor(vec2(x, z) / 8.0)) + 0.35 * noise(vec2(x, z) / 140.0);
    // edge lines, 6 in wide, 8 in inside the pavement edge
    if (abs(x - (halfLane - 20.0)) < 7.5)
        albedo = vec3(0.3);                             // white, right
    if (abs(x + (halfLane - 20.0)) < 7.5)
        albedo = vec3(0.38, 0.2, 0.01);                 // yellow, left

    // light falling on this bit of road: the day, then the car's lamps
    vec3 light = vec3(mix(0.22, 1.0, daylight));
    float beamAngle = high > 0.5 ? 0.16 : 0.26;         // high beam narrower...
    float beamReach = high > 0.5 ? 3200.0 : 2000.0;     // ...and further
    vec3 white = vec3(1.0, 0.95, 0.85);
    light += white * 9.0 * head * (pool(p, headL, beamAngle, beamReach) + pool(p, headR, beamAngle, beamReach));
    light += white * 5.0 * fog * (glow(p, fogL + vec3(0, 0, -260), 320.0) + glow(p, fogR + vec3(0, 0, -260), 320.0));
    vec3 red = vec3(1.0, 0.06, 0.03);
    light += red * 5.0 * (tailLv * glow(p, tailL + vec3(0, 0, 60), 160.0) + tailRv * glow(p, tailR + vec3(0, 0, 60), 160.0));
    light += white * 6.0 * rev * (glow(p, revL + vec3(0, 0, 180), 260.0) + glow(p, revR + vec3(0, 0, 180), 260.0));
    vec3 amber = vec3(1.0, 0.5, 0.06);
    light += amber * 4.0 * (sigLv * glow(p, sigL + vec3(-30, 0, -50), 150.0) + sigRv * glow(p, sigR + vec3(30, 0, -50), 150.0));
    vec3 col = albedo * light;

    // the strip: just the lane, soft at its sides; a little road behind the car, a long way ahead
    // of it, the way it's going (forward = 1, backward (reverse) = 0, eased in between)
    float side = 1.0 - smoothstep(halfLane - 5.0, halfLane + 15.0, abs(x));
    float fwd = (1.0 - smoothstep(150.0, 450.0, zw)) * (1.0 - smoothstep(600.0, 2600.0, -zw));
    float rev2 = (1.0 - smoothstep(150.0, 450.0, -zw)) * (1.0 - smoothstep(600.0, 2600.0, zw));
    float a = 0.92 * shown * side * mix(rev2, fwd, forward);
    FRAGCOLOR = vec4(col, a);
}
