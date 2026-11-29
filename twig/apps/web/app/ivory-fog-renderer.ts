import { compileFogShader, createFogAdvection } from "./fog-advection";

const vertexSource = `
  attribute vec2 position;
  varying vec2 uv;

  void main() {
    uv = vec2(position.x * 0.5 + 0.5, 0.5 - position.y * 0.5);
    gl_Position = vec4(position, 0.0, 1.0);
  }
`;

const fragmentSource = `
  precision highp float;
  varying vec2 uv;
  uniform vec2 viewport;
  uniform float seconds;
  uniform float layoutProgress;
  uniform float layoutTarget;
  uniform bool hasDye;
  uniform sampler2D dyeField;

  float hash(vec2 p) {
    vec3 n = fract(vec3(p.xyx) * 0.1031);
    n += dot(n, n.yzx + 33.33);
    return fract((n.x + n.y) * n.z);
  }

  float noise(vec2 p) {
    vec2 cell = floor(p);
    vec2 f = fract(p);
    vec2 weight = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(cell), hash(cell + vec2(1.0, 0.0)), weight.x),
               mix(hash(cell + vec2(0.0, 1.0)), hash(cell + 1.0), weight.x), weight.y);
  }

  // Different frequencies give the haze larger folds and finer wisps.
  float fog(vec2 p) {
    mat2 turn = mat2(1.62, -1.23, 1.23, 1.62);
    float value = 0.54 * noise(p);
    p = turn * p + 11.4;
    value += 0.27 * noise(p);
    p = turn * p + 11.4;
    value += 0.13 * noise(p);
    return value + 0.06 * noise(turn * p + 11.4);
  }

  vec3 ivoryPalette(float light) {
    vec3 color = mix(vec3(0.094, 0.060, 0.045), vec3(0.200, 0.122, 0.081),
                     smoothstep(0.0, 0.32, light));
    color = mix(color, vec3(0.480, 0.321, 0.214), smoothstep(0.15, 0.63, light));
    color = mix(color, vec3(0.755, 0.585, 0.407), smoothstep(0.36, 0.78, light));
    return mix(color, vec3(0.990, 0.937, 0.821), smoothstep(0.55, 1.0, light));
  }

  float motes(vec2 position, float grid, vec2 speed, float seed) {
    vec2 point = position * grid + speed * seconds;
    vec2 cell = floor(point);
    float chance = hash(cell + seed);
    vec2 offset = vec2(hash(cell + seed + 9.14), hash(cell + seed + 20.81));
    vec2 center = 0.18 + 0.64 * offset;
    center += 0.052 * sin(seconds * vec2(0.18, 0.25) + offset * 19.0);
    float radius = mix(0.009, 0.032, hash(cell + seed + 42.7));
    float distance = length(fract(point) - center);
    float intensity = smoothstep(0.50, 0.94, chance);
    return (1.0 - smoothstep(radius * 0.20, radius * 1.85, distance)) * intensity;
  }

  void main() {
    float aspect = viewport.x / viewport.y;
    float phase = smoothstep(0.0, 1.0, layoutProgress);
    float mixing = phase;
    if (hasDye) {
      float dye = texture2D(dyeField, vec2(uv.x, 1.0 - uv.y)).r;
      float passage = layoutTarget > 0.5 ? layoutProgress : 1.0 - layoutProgress;
      mixing = mix(dye, layoutTarget, smoothstep(0.80, 1.0, passage));
    }
    float infusion = 4.0 * mixing * (1.0 - mixing);
    vec2 drift = vec2(-0.023, 0.010) * seconds;
    vec2 space = uv * vec2(mix(1.03, 1.76, smoothstep(0.55, 1.85, aspect)), 1.0);
    vec2 curl = vec2(fog(space * 1.75 + drift * 0.53 + 7.2),
                     fog(space * 1.60 - drift * 0.68 + 23.4)) - 0.5;
    // The ambient fog bends locally where the two pigments meet.
    space += infusion * curl * 0.32;
    float body = fog(space * 2.47 + curl * 1.43 + drift + vec2(12.1, 8.4));

    // Stretch a second moving field along the diagonal of the light.
    vec2 diagonal = vec2(dot(space, vec2(0.88, -0.48)), dot(space, vec2(0.48, 0.88)));
    vec2 filament = diagonal * vec2(2.25, 11.5);
    filament += vec2(curl.x * 1.3, curl.y * 4.1) + drift * vec2(1.6, 1.25);
    float silk = fog(filament + vec2(5.7, 18.2));

    vec2 source = vec2(1.05 + 0.025 * sin(seconds * 0.085), 0.035);
    vec2 lightDistance = (uv - source) * vec2(0.93, 1.06);
    float glow = exp(-2.4 * dot(lightDistance, lightDistance));
    float slope = uv.x - 0.66 * uv.y - 0.32;
    float veil = smoothstep(-0.28, 0.54, slope + (body - 0.52) * 0.84 + (silk - 0.50) * 0.23);
    float light = 0.048 + glow * 0.545 + veil * 0.415;
    light += (body - 0.51) * (0.16 + glow * 0.22);
    light += (silk - 0.51) * (0.07 + 0.22 * veil);
    float lowHaze = (uv.y + 0.27 * uv.x - 0.65 - curl.y * 0.13) * 7.8;
    light += 0.07 * exp(-lowHaze * lowHaze) * body;
    light = clamp(light, 0.0, 0.975);

    vec3 color = ivoryPalette(light);
    if (phase > 0.0) {
      float seam = uv.x + (body - 0.5) * (0.094 + 0.20 * infusion) + (silk - 0.5) * 0.065;
      float ivorySide = smoothstep(0.107, 0.285, seam);
      vec3 brown = ivoryPalette(0.105 + body * 0.19 + silk * 0.063);
      float haze = clamp(0.63 + (body - 0.5) * 0.80 + (silk - 0.5) * 0.44 + glow * 0.14, 0.0, 1.0);
      vec3 ivory = mix(vec3(0.926, 0.854, 0.736), vec3(0.998, 0.979, 0.932), haze);
      vec3 home = mix(brown, ivory, ivorySide);
      float blend = clamp(mixing + infusion * ((body - 0.5) * 0.19 + (silk - 0.5) * 0.13), 0.0, 1.0);
      color = mix(color, home, blend);
      light = mix(light, mix(0.23, 0.9, ivorySide), blend);
    }
    vec2 dustPosition = uv * vec2(aspect, 1.0);
    float dust = motes(dustPosition, 16.0, vec2(-0.064, 0.026), 13.7);
    dust += 0.52 * motes(dustPosition, 28.0, vec2(-0.097, 0.037), 84.2);
    float dustLight = 0.016 + 0.105 * smoothstep(0.13, 0.72, light) * (1.0 - 0.5 * light);
    color += vec3(1.0, 0.90, 0.71) * dust * dustLight;

    // Mostly stationary film grain with a small changing component.
    vec2 pixel = floor(gl_FragCoord.xy);
    float fixedGrain = hash(pixel + 73.3) - 0.5;
    float movingGrain = hash(pixel + floor(seconds * 11.0) * vec2(41.1, 67.7)) - 0.5;
    float paper = noise(pixel * 0.43 + 9.4) - 0.5;
    float grain = fixedGrain * 0.049 + movingGrain * 0.014 + paper * 0.024;
    color += grain * mix(0.64, 1.08, smoothstep(0.05, 0.72, light));

    gl_FragColor = vec4(color, 1.0);
  }
`;

const MAX_PIXELS = 850_000;

export function createFogRenderer(canvas: HTMLCanvasElement) {
  const gl = canvas.getContext("webgl", {
    alpha: false,
    antialias: false,
    depth: false,
    powerPreference: "low-power",
  });
  if (!gl) return null;

  const program = gl.createProgram();
  const vertex = compileFogShader(gl, gl.VERTEX_SHADER, vertexSource);
  const fragment = compileFogShader(gl, gl.FRAGMENT_SHADER, fragmentSource);
  const triangle = gl.createBuffer();
  const emptyDye = gl.createTexture();

  if (program && vertex && fragment) {
    gl.attachShader(program, vertex);
    gl.attachShader(program, fragment);
    gl.bindAttribLocation(program, 0, "position");
    gl.linkProgram(program);
  }
  gl.deleteShader(fragment);

  if (!vertex || !program || !triangle || !emptyDye || !gl.getProgramParameter(program, gl.LINK_STATUS)) {
    gl.deleteShader(vertex);
    gl.deleteProgram(program);
    gl.deleteBuffer(triangle);
    gl.deleteTexture(emptyDye);
    return null;
  }

  const flow = createFogAdvection(gl, vertex);
  gl.deleteShader(vertex);

  gl.useProgram(program);
  gl.activeTexture(gl.TEXTURE0);
  gl.bindTexture(gl.TEXTURE_2D, emptyDye);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
  gl.uniform1i(gl.getUniformLocation(program, "dyeField"), 0);
  gl.bindBuffer(gl.ARRAY_BUFFER, triangle);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  const position = gl.getAttribLocation(program, "position");
  gl.enableVertexAttribArray(position);
  gl.vertexAttribPointer(position, 2, gl.FLOAT, false, 0, 0);

  const viewport = gl.getUniformLocation(program, "viewport");
  const time = gl.getUniformLocation(program, "seconds");
  const layout = gl.getUniformLocation(program, "layoutProgress");
  const target = gl.getUniformLocation(program, "layoutTarget");
  const hasDye = gl.getUniformLocation(program, "hasDye");

  return {
    draw(width: number, height: number, seconds: number, layoutProgress: number, layoutTarget: number) {
      const scale = Math.min(window.devicePixelRatio || 1, 1.15, Math.sqrt(MAX_PIXELS / (width * height)));
      const pixelWidth = Math.max(1, Math.round(width * scale));
      const pixelHeight = Math.max(1, Math.round(height * scale));

      if (canvas.width !== pixelWidth || canvas.height !== pixelHeight) {
        canvas.width = pixelWidth;
        canvas.height = pixelHeight;
      }

      const dye = flow?.advance(seconds, layoutProgress, layoutTarget, width / height);
      gl.useProgram(program);
      gl.bindTexture(gl.TEXTURE_2D, dye ?? emptyDye);
      gl.viewport(0, 0, pixelWidth, pixelHeight);
      gl.uniform2f(viewport, width, height);
      gl.uniform1f(time, seconds);
      gl.uniform1f(layout, layoutProgress);
      gl.uniform1f(target, layoutTarget);
      gl.uniform1i(hasDye, dye ? 1 : 0);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    },
    dispose() {
      flow?.dispose();
      gl.deleteProgram(program);
      gl.deleteBuffer(triangle);
      gl.deleteTexture(emptyDye);
    },
  };
}
