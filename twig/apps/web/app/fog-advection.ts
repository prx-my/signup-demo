const WIDTH = 288;
const HEIGHT = 160;

const fragmentSource = `
  precision highp float;
  varying vec2 uv;
  uniform sampler2D previousDye;
  uniform float seconds;
  uniform float delta;
  uniform float passage;
  uniform float destination;
  uniform float aspect;

  vec2 vortex(vec2 point, vec2 center, float radius, float spin) {
    vec2 offset = (point - center) * vec2(aspect, 1.0);
    float weight = exp(-dot(offset, offset) / (radius * radius));
    return vec2(-offset.y / aspect, offset.x) * weight * spin;
  }

  float dyeAt(vec2 point) {
    return texture2D(previousDye, vec2(point.x, 1.0 - point.y)).r;
  }

  void main() {
    bool forward = destination > 0.5;
    vec2 point = forward ? uv : vec2(1.0 - uv.x, uv.y);
    float sweep = smoothstep(0.02, 0.85, passage);
    float front = mix(1.05, -0.16, sweep);
    float center = clamp(front, 0.12, 0.92);

    vec2 velocity = vec2(-0.105 + 0.095 * sin(point.y * 10.0 + seconds * 0.74),
                        0.043 * cos(point.x * 16.0 - seconds * 0.59));
    velocity += vortex(point, vec2(center + 0.035, 0.33 + 0.08 * sin(passage * 6.0)), 0.37, 3.1);
    velocity += vortex(point, vec2(center - 0.074, 0.76 - 0.09 * sin(passage * 4.0)), 0.29, -3.6);
    velocity += vortex(point, vec2(center + 0.19, 0.58), 0.21, 2.0);
    if (!forward) velocity.x *= -1.0;

    // Backtrace into the previous frame so the pigment keeps its shape as it moves.
    vec2 source = uv - velocity * delta;
    vec2 texel = vec2(1.0 / ${WIDTH}.0, 1.0 / ${HEIGHT}.0);
    float dye = dyeAt(source);
    float neighbors = dyeAt(source + vec2(texel.x, 0.0)) + dyeAt(source - vec2(texel.x, 0.0));
    neighbors += dyeAt(source + vec2(0.0, texel.y)) + dyeAt(source - vec2(0.0, texel.y));
    dye = mix(dye, 0.25 * neighbors, min(0.28, delta * 3.0));

    float irregularFront = point.x + (0.50 - point.y) * 0.21;
    irregularFront += 0.082 * sin(point.y * 11.4 - passage * 5.2);
    irregularFront += 0.038 * sin(point.y * 25.0 + passage * 8.0);
    float supply = smoothstep(front - 0.075, front + 0.14, irregularFront);
    supply *= smoothstep(0.0, 0.13, passage);
    dye = mix(dye, destination, 1.0 - exp(-supply * 4.1 * delta));
    gl_FragColor = vec4(dye, 0.0, 0.0, 1.0);
  }
`;

export function compileFogShader(gl: WebGLRenderingContext, type: number, source: string) {
  const shader = gl.createShader(type);
  if (!shader) return null;
  gl.shaderSource(shader, source);
  gl.compileShader(shader);
  if (gl.getShaderParameter(shader, gl.COMPILE_STATUS)) return shader;
  gl.deleteShader(shader);
  return null;
}

function createTarget(gl: WebGLRenderingContext) {
  const texture = gl.createTexture();
  const framebuffer = gl.createFramebuffer();
  if (texture && framebuffer) {
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, WIDTH, HEIGHT, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.bindFramebuffer(gl.FRAMEBUFFER, framebuffer);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, texture, 0);
    const ready = gl.checkFramebufferStatus(gl.FRAMEBUFFER) === gl.FRAMEBUFFER_COMPLETE;
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    if (ready) return { texture, framebuffer };
  }

  gl.deleteTexture(texture);
  gl.deleteFramebuffer(framebuffer);
  return null;
}

export function createFogAdvection(gl: WebGLRenderingContext, vertex: WebGLShader) {
  const fragment = compileFogShader(gl, gl.FRAGMENT_SHADER, fragmentSource);
  const program = gl.createProgram();
  if (fragment && program) {
    gl.attachShader(program, vertex);
    gl.attachShader(program, fragment);
    gl.bindAttribLocation(program, 0, "position");
    gl.linkProgram(program);
  }
  gl.deleteShader(fragment);
  if (!program || !gl.getProgramParameter(program, gl.LINK_STATUS)) {
    gl.deleteProgram(program);
    return null;
  }

  const first = createTarget(gl);
  const second = createTarget(gl);
  const dispose = () => {
    gl.deleteProgram(program);
    for (const target of [first, second]) {
      if (!target) continue;
      gl.deleteFramebuffer(target.framebuffer);
      gl.deleteTexture(target.texture);
    }
  };
  if (!first || !second) {
    dispose();
    return null;
  }

  const targets = [first, second];
  const time = gl.getUniformLocation(program, "seconds");
  const delta = gl.getUniformLocation(program, "delta");
  const passage = gl.getUniformLocation(program, "passage");
  const destination = gl.getUniformLocation(program, "destination");
  const viewportAspect = gl.getUniformLocation(program, "aspect");
  gl.useProgram(program);
  gl.uniform1i(gl.getUniformLocation(program, "previousDye"), 0);

  let read = 0;
  let precedingTime = 0;
  let active = false;

  return {
    advance(seconds: number, progress: number, goal: number, aspect: number) {
      const step = Math.min(0.1, Math.max(0, seconds - precedingTime));
      precedingTime = seconds;
      if (progress <= 0 || progress >= 1) {
        active = false;
        return null;
      }

      if (!active) {
        active = true;
        gl.bindFramebuffer(gl.FRAMEBUFFER, targets[read].framebuffer);
        gl.clearColor(1 - goal, 0, 0, 1);
        gl.clear(gl.COLOR_BUFFER_BIT);
      }

      if (step > 0) {
        const write = 1 - read;
        gl.useProgram(program);
        gl.activeTexture(gl.TEXTURE0);
        gl.bindTexture(gl.TEXTURE_2D, targets[read].texture);
        gl.bindFramebuffer(gl.FRAMEBUFFER, targets[write].framebuffer);
        gl.viewport(0, 0, WIDTH, HEIGHT);
        gl.uniform1f(time, seconds);
        gl.uniform1f(delta, step);
        gl.uniform1f(passage, goal === 1 ? progress : 1 - progress);
        gl.uniform1f(destination, goal);
        gl.uniform1f(viewportAspect, Math.max(0.65, aspect));
        gl.drawArrays(gl.TRIANGLES, 0, 3);
        read = write;
      }

      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      return targets[read].texture;
    },
    dispose,
  };
}
