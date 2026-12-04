import {flowerDiameterScale, flowerInstanceVariation} from './flower-visuals.mjs';

const GOLDEN_ANGLE = 2.399963229728653;

function clamp(value, min, max, fallback) {
  const num = Number(value);
  return Number.isFinite(num) ? Math.max(min, Math.min(max, num)) : fallback;
}

function validHex(value, fallback) {
  return typeof value === 'string' && /^#[\da-f]{6}$/i.test(value) ? value : fallback;
}

function signedNoise(index, salt) {
  const x = Math.sin((index + 1) * 12.9898 + salt * 78.233) * 43758.5453;
  const frac = x - Math.floor(x);
  return frac * 2 - 1;
}

/** Resolve fallback RGB hex from Russian variety color name when no visualProfile exists. */
export function resolveFallbackColor(variety, tokens) {
  const raw = (variety?.color || '').toLowerCase();
  if (raw.includes('бел') || raw.includes('крем')) return tokens.white;
  if (raw.includes('красн') || raw.includes('борд')) return tokens.red;
  if (raw.includes('корал') || raw.includes('персик') || raw.includes('оранж')) return tokens.coral;
  return tokens.pink;
}

function mixHex(hexA, hexB, t) {
  const a = parseInt(hexA.slice(1), 16);
  const b = parseInt(hexB.slice(1), 16);
  const channels = [16, 8, 0].map((shift) => {
    const ca = (a >> shift) & 255;
    const cb = (b >> shift) & 255;
    return Math.round(ca * (1 - t) + cb * t)
      .toString(16)
      .padStart(2, '0');
  });
  return `#${channels.join('')}`;
}

/**
 * Create an indexed, UV-mapped, vertex-colored parametric grid mesh.
 * Vertex colors encode warm base-to-tip botanical self-occlusion.
 */
function buildParametricGrid(THREE, segX, segY, sample) {
  const positions = [];
  const uvs = [];
  const colors = [];
  const indices = [];

  for (let iy = 0; iy <= segY; iy++) {
    const t = iy / segY;
    for (let ix = 0; ix <= segX; ix++) {
      const u = (ix / segX) * 2 - 1;
      const pt = sample(u, t);
      positions.push(pt.x, pt.y, pt.z);
      uvs.push((u + 1) * 0.5, t);
      const w = pt.warmth ?? 0;
      colors.push(
        Math.min(1, pt.shade * (1 + w * 0.02)),
        Math.min(1, pt.shade * (0.985 + w * 0.005)),
        Math.min(1, pt.shade * (0.99 - w * 0.015)),
      );
    }
  }

  for (let iy = 0; iy < segY; iy++) {
    for (let ix = 0; ix < segX; ix++) {
      const a = iy * (segX + 1) + ix;
      const b = a + (segX + 1);
      indices.push(a, a + 1, b, a + 1, b + 1, b);
    }
  }

  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geometry.setAttribute('uv', new THREE.Float32BufferAttribute(uvs, 2));
  geometry.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3));
  geometry.setIndex(indices);
  geometry.computeVertexNormals();
  return geometry;
}

/** Build sculpted 3D open petal geometry with organic scalloped upper contour. */
function buildOpenPetal(THREE, kind) {
  const segX = kind === 'RUFFLED' || kind === 'WAVY' ? 12 : 10;
  const segY = 8;

  return buildParametricGrid(THREE, segX, segY, (u, t) => {
    const widthMul = kind === 'BROAD' || kind === 'WAVY' ? 1.18 : kind === 'INNER_PUFF' ? 0.96 : 1.03;
    const halfW = (0.14 + 0.45 * Math.pow(Math.sin(Math.PI * (0.04 + 0.91 * t)), 0.58)) * widthMul;
    const x = u * halfW;

    const notch = kind === 'INNER_PUFF' ? 0.014 : 0.028;
    const scallop =
      (kind === 'RUFFLED' ? 0.024 : 0.014) * Math.sin(u * 5.2 + 0.4) * Math.pow(t, 2.2) +
      0.01 * Math.cos(u * 9.5) * Math.pow(t, 2.5);
    let y = t - 0.075 * u * u * t * t - notch * Math.exp(-u * u * 7) * Math.pow(t, 3.0) + scallop;

    const belly = (kind === 'INNER_PUFF' ? 0.2 : 0.155) * Math.sin(Math.PI * Math.pow(t, 0.82));
    const sideCup =
      (kind === 'BROAD' ? -0.21 : kind === 'INNER_PUFF' ? -0.23 : -0.18) * u * u * Math.sin(Math.PI * t);

    let waveZ = 0;
    if (kind === 'ROUNDED') {
      waveZ = 0.016 * Math.sin(u * 3.6 + 0.4) * t * t;
    } else if (kind === 'BROAD') {
      waveZ = 0.026 * Math.sin(u * 4.4 + 0.35) * t * t;
    } else if (kind === 'RUFFLED') {
      waveZ =
        0.044 * Math.sin(u * 6.8 + 0.55) * Math.pow(t, 1.75) +
        0.022 * Math.cos(u * 11.2 - 0.3) * Math.pow(t, 2.35);
      y += 0.018 * Math.sin(u * 8.4) * Math.pow(t, 2.4);
    } else if (kind === 'WAVY') {
      waveZ = 0.064 * Math.sin(u * 4.6 + 0.85) * Math.pow(t, 1.4);
      y += 0.024 * Math.cos(u * 3.8 - 0.45) * Math.pow(t, 2.0);
    } else {
      waveZ = 0.036 * Math.sin(u * 6.9 + 0.45) * Math.pow(t, 1.55);
      y += 0.014 * Math.sin(u * 7.6) * Math.pow(t, 2.2);
    }

    const lipCurl =
      kind === 'INNER_PUFF'
        ? t > 0.64
          ? -0.11 * Math.pow((t - 0.64) / 0.36, 1.35)
          : 0
        : t > 0.78
          ? 0.034 * Math.pow((t - 0.78) / 0.22, 1.45)
          : 0;

    const vein = 0.018 * Math.cos(u * Math.PI * 5) * Math.sin(Math.PI * t);
    const shade = 0.68 + 0.32 * Math.pow(t, 0.68) + vein;
    return {x, y, z: belly + sideCup + waveZ + lipCurl, shade, warmth: 1 - t};
  });
}

/** Build deeply curved spherical-lune petal for plump closed peony buds. */
function buildBudPetal(THREE) {
  return buildParametricGrid(THREE, 8, 7, (u, t) => {
    const phi = t * Math.PI * 0.94;
    const y = 0.52 * (1 - Math.cos(phi)) + 0.012 * Math.sin(u * 4.5 + 0.3) * Math.pow(t, 2.2);
    const arcZ = 0.36 * Math.sin(phi);
    const width = 0.52 * Math.sin(phi * 0.88 + 0.18);
    const x = u * width;
    const sideCup = -0.18 * u * u * Math.sin(phi);
    const edgeRipple = 0.016 * Math.sin(u * 5.2 + 0.4) * Math.pow(t, 1.5);
    const shade = 0.8 + 0.2 * Math.pow(t, 0.62);
    return {x, y, z: arcZ + sideCup + edgeRipple, shade, warmth: 1 - t};
  });
}

/** Build curled ribbon petaloid for Japanese peony staminode cushions. */
function buildStaminodeRibbon(THREE) {
  return buildParametricGrid(THREE, 4, 7, (u, t) => {
    const width = 0.135 * Math.sin(Math.PI * (0.1 + 0.86 * t));
    const twist = 0.34 * t;
    const cosT = Math.cos(twist);
    const sinT = Math.sin(twist);
    const lx = u * width;
    const x = lx * cosT + 0.055 * Math.sin(t * 2.9);
    const y = t - 0.1 * Math.pow(t, 2.3);
    const archZ = 0.12 * Math.sin(Math.PI * t * 0.9) - 0.105 * Math.pow(Math.max(0, t - 0.58) / 0.42, 1.55);
    const z = archZ + lx * sinT - 0.025 * u * u;
    const shade = 0.82 + 0.18 * Math.pow(t, 0.6);
    return {x, y, z, shade, warmth: 1 - t};
  });
}

/**
 * Build a merged, vertex-colored 3D stamen ring + central carpels cluster
 * for Itoh hybrids (e.g. Bartzella) and stamen-centered peonies.
 */
function buildStamenCluster(THREE) {
  const positions = [];
  const colors = [];
  const indices = [];

  const pushBox = (cx, cy, cz, rx, ry, rz, yaw, tilt, col) => {
    const base = positions.length / 3;
    const cosY = Math.cos(yaw);
    const sinY = Math.sin(yaw);
    const cosT = Math.cos(tilt);
    const sinT = Math.sin(tilt);
    const verts = [
      [-rx, -ry, -rz],
      [rx, -ry, -rz],
      [rx, ry, -rz],
      [-rx, ry, -rz],
      [-rx, -ry, rz],
      [rx, -ry, rz],
      [rx, ry, rz],
      [-rx, ry, rz],
    ];
    for (const [vx, vy, vz] of verts) {
      const ty = vy * cosT - vz * sinT;
      const tz = vy * sinT + vz * cosT;
      const wx = vx * cosY + tz * sinY;
      const wz = -vx * sinY + tz * cosY;
      positions.push(cx + wx, cy + ty, cz + wz);
      colors.push(col[0], col[1], col[2]);
    }
    const faces = [
      [0, 2, 1], [0, 3, 2],
      [4, 5, 6], [4, 6, 7],
      [0, 1, 5], [0, 5, 4],
      [1, 2, 6], [1, 6, 5],
      [2, 3, 7], [2, 7, 6],
      [3, 0, 4], [3, 4, 7],
    ];
    for (const [a, b, c] of faces) indices.push(base + a, base + b, base + c);
  };

  const count = 64;
  for (let i = 0; i < count; i++) {
    const angle = i * GOLDEN_ANGLE;
    const frac = Math.sqrt((i + 0.5) / count);
    const r0 = 0.018 + frac * 0.046;
    const h = 0.052 + (1 - frac * 0.35) * 0.024 + signedNoise(i, 71) * 0.008;
    const tilt = 0.22 + frac * 0.56;
    const dirX = Math.sin(angle);
    const dirZ = Math.cos(angle);
    const rTip = r0 + Math.sin(tilt) * h * 0.72;
    const yTip = Math.cos(tilt) * h;

    pushBox(
      dirX * ((r0 + rTip) * 0.5),
      yTip * 0.5,
      dirZ * ((r0 + rTip) * 0.5),
      0.0022,
      h * 0.5,
      0.0022,
      angle,
      tilt,
      [0.72, 0.52, 0.1],
    );
    pushBox(
      dirX * rTip,
      yTip,
      dirZ * rTip,
      0.0044,
      0.0088,
      0.004,
      angle + 0.3,
      tilt + 0.45,
      [0.92, 0.66, 0.1],
    );
  }

  for (let i = 0; i < 5; i++) {
    const angle = (i / 5) * Math.PI * 2 + 0.2;
    const rx = Math.sin(angle) * 0.01;
    const rz = Math.cos(angle) * 0.01;
    pushBox(rx, 0.016, rz, 0.0072, 0.018, 0.0072, angle, 0.16, [0.54, 0.66, 0.32]);
    pushBox(rx * 1.32, 0.036, rz * 1.32, 0.0045, 0.0055, 0.0045, angle, 0.42, [0.64, 0.12, 0.22]);
  }

  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geometry.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3));
  geometry.setIndex(indices);
  geometry.computeVertexNormals();
  return geometry;
}

/** Build shared 3D geometry set for all peony cultivars and stages. */
export function buildPeonyGeometrySet(THREE, registerGeo) {
  return {
    rounded: registerGeo(buildOpenPetal(THREE, 'ROUNDED')),
    broad: registerGeo(buildOpenPetal(THREE, 'BROAD')),
    ruffled: registerGeo(buildOpenPetal(THREE, 'RUFFLED')),
    wavy: registerGeo(buildOpenPetal(THREE, 'WAVY')),
    innerPuff: registerGeo(buildOpenPetal(THREE, 'INNER_PUFF')),
    bud: registerGeo(buildBudPetal(THREE)),
    staminode: registerGeo(buildStaminodeRibbon(THREE)),
    stamenCluster: registerGeo(buildStamenCluster(THREE)),
    core: registerGeo(new THREE.SphereGeometry(0.056, 10, 7)),
  };
}

function createCanvas(size) {
  if (typeof document === 'undefined') return null;
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  return canvas;
}

/** Generate a shared silky petal-vein bump texture. */
function buildPetalBumpTexture(THREE, track) {
  const canvas = createCanvas(256);
  const ctx = canvas?.getContext('2d');
  if (!canvas || !ctx) return null;

  ctx.fillStyle = '#808080';
  ctx.fillRect(0, 0, 256, 256);

  for (let i = 0; i < 28; i++) {
    const t = (i / 27) * 2 - 1;
    const endX = 128 + t * 124;
    const ctrlX = 128 + t * 58;
    ctx.strokeStyle = i % 2 === 0 ? 'rgba(215,215,215,0.2)' : 'rgba(75,75,75,0.16)';
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    ctx.moveTo(128, 256);
    ctx.quadraticCurveTo(ctrlX, 130, endX, 12);
    ctx.stroke();
  }

  const tex = track(new THREE.CanvasTexture(canvas));
  tex.wrapS = THREE.ClampToEdgeWrapping;
  tex.wrapT = THREE.ClampToEdgeWrapping;
  return tex;
}

/**
 * Paint a 256x256 opaque botanical petal texture with silky radiating veins
 * and cultivar-specific markings (FLECKS, BASE_FLARES, BLUSH, PALE_EDGE).
 */
function buildPetalTexture(THREE, track, pattern, primaryHex, secondaryHex) {
  const size = 256;
  const canvas = createCanvas(size);
  const ctx = canvas?.getContext('2d');
  if (!canvas || !ctx) return null;

  const img = ctx.createImageData(size, size);
  const data = img.data;
  const baseHex = pattern === 'NEUTRAL' ? '#ffffff' : primaryHex;
  const base = parseInt(baseHex.slice(1), 16);
  const sec = parseInt(secondaryHex.slice(1), 16);
  const br = (base >> 16) & 255;
  const bg = (base >> 8) & 255;
  const bb = base & 255;
  const sr = (sec >> 16) & 255;
  const sg = (sec >> 8) & 255;
  const sb = sec & 255;

  for (let py = 0; py < size; py++) {
    const v = 1 - py / (size - 1);
    for (let px = 0; px < size; px++) {
      const u = (px / (size - 1)) * 2 - 1;
      const idx = (py * size + px) * 4;

      let r = br;
      let g = bg;
      let b = bb;

      if (pattern === 'NEUTRAL') {
        const k = v < 0.28 ? 0.92 + 0.08 * (v / 0.28) : 1;
        r = Math.round(255 * k);
        g = Math.round(253 * k);
        b = Math.round(252 * k);
      } else if (pattern === 'BLUSH') {
        const blend = Math.max(0, Math.min(1, (v - 0.24) / 0.7));
        const soft = blend * blend * (3 - 2 * blend);
        r = Math.round(br * (1 - soft) + sr * soft);
        g = Math.round(bg * (1 - soft) + sg * soft);
        b = Math.round(bb * (1 - soft) + sb * soft);
      } else if (pattern === 'PALE_EDGE') {
        const blend = Math.max(0, Math.min(1, (v - 0.72) / 0.26));
        const soft = blend * blend;
        const rimR = Math.round(sr * 0.72 + 255 * 0.28);
        const rimG = Math.round(sg * 0.72 + 255 * 0.28);
        const rimB = Math.round(sb * 0.72 + 255 * 0.28);
        r = Math.round(br * (1 - soft) + rimR * soft);
        g = Math.round(bg * (1 - soft) + rimG * soft);
        b = Math.round(bb * (1 - soft) + rimB * soft);
      } else if (pattern === 'BASE_FLARES') {
        const angle = Math.atan2(u * 0.85, Math.max(0.02, v));
        const ray = 0.5 + 0.5 * Math.sin(angle * 15 + 0.6) * Math.cos(angle * 7);
        const reach = 0.29 + ray * 0.15 - Math.abs(u) * 0.08;
        const flare = Math.max(0, Math.min(1, (reach - v) / 0.16));
        const sharp = Math.pow(flare, 1.3);
        r = Math.round(br * (1 - sharp) + sr * sharp);
        g = Math.round(bg * (1 - sharp) + sg * sharp);
        b = Math.round(bb * (1 - sharp) + sb * sharp);
      }

      const veinWave = Math.sin((u / Math.max(0.18, v + 0.22)) * 22);
      const veinShade = 1 + 0.024 * veinWave * Math.sin(Math.PI * v);
      data[idx] = Math.max(0, Math.min(255, Math.round(r * veinShade)));
      data[idx + 1] = Math.max(0, Math.min(255, Math.round(g * veinShade)));
      data[idx + 2] = Math.max(0, Math.min(255, Math.round(b * veinShade)));
      data[idx + 3] = 255;
    }
  }
  ctx.putImageData(img, 0, 0);

  if (pattern === 'FLECKS') {
    ctx.fillStyle = secondaryHex;
    const strokes = [
      [114, 34, 4.2, 20, -0.22],
      [124, 24, 3.0, 15, 0.12],
      [142, 46, 2.6, 12, 0.28],
      [98, 54, 2.1, 9, -0.35],
    ];
    for (const [cx, cy, rx, ry, rot] of strokes) {
      ctx.save();
      ctx.translate(cx, cy);
      ctx.rotate(rot);
      ctx.beginPath();
      ctx.ellipse(0, 0, rx, ry, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    }
  }

  const tex = track(new THREE.CanvasTexture(canvas));
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.wrapS = THREE.ClampToEdgeWrapping;
  tex.wrapT = THREE.ClampToEdgeWrapping;
  tex.anisotropy = 2;
  return tex;
}

/** Cache of Three.js materials & procedural textures for one bouquet render pass. */
export class PeonyMaterialLibrary {
  constructor(THREE, registerMat, track) {
    this.THREE = THREE;
    this.registerMat = registerMat;
    this.track = track;
    this.bumpMap = buildPetalBumpTexture(THREE, track);
    this.cache = new Map();
    this.vertexColoredMat = registerMat(
      new THREE.MeshStandardMaterial({
        color: '#ffffff',
        vertexColors: true,
        roughness: 0.58,
        metalness: 0.02,
      }),
    );
    // Core SphereGeometry has no vertex color attribute; keep vertexColors=false so instanceColor tints cleanly.
    this.coreMat = registerMat(
      new THREE.MeshStandardMaterial({
        color: '#ffffff',
        vertexColors: false,
        roughness: 0.66,
        metalness: 0.01,
      }),
    );
  }

  getPetalMaterial(pattern, primaryHex = '#ffffff', secondaryHex = '#ffffff') {
    const key = pattern === 'NEUTRAL' ? pattern : `${pattern}:${primaryHex}:${secondaryHex}`;
    const existing = this.cache.get(key);
    if (existing) return existing;

    const map = buildPetalTexture(this.THREE, this.track, pattern, primaryHex, secondaryHex);
    const mat = this.registerMat(
      new this.THREE.MeshStandardMaterial({
        color: '#ffffff',
        map,
        bumpMap: this.bumpMap,
        bumpScale: 0.011,
        transparent: false,
        vertexColors: true,
        roughness: 0.56,
        metalness: 0.01,
        side: this.THREE.DoubleSide,
      }),
    );
    this.cache.set(key, mat);
    return mat;
  }
}

/** Collects instanced petal/center placements and emits minimal InstancedMesh draw calls. */
export class PeonyPetalBatcher {
  constructor() {
    this.buckets = new Map();
    this.geoIds = new WeakMap();
    this.matIds = new WeakMap();
    this.nextId = 1;
  }

  idFor(obj, map) {
    let id = map.get(obj);
    if (!id) {
      id = this.nextId++;
      map.set(obj, id);
    }
    return id;
  }

  add(geometry, material, matrix, color) {
    const key = `${this.idFor(geometry, this.geoIds)}:${this.idFor(material, this.matIds)}`;
    let bucket = this.buckets.get(key);
    if (!bucket) {
      bucket = {geometry, material, matrices: [], colors: []};
      this.buckets.set(key, bucket);
    }
    bucket.matrices.push(matrix.clone());
    bucket.colors.push(color.clone());
  }

  flush(THREE, scene, track) {
    let totalInstances = 0;
    for (const bucket of this.buckets.values()) {
      const count = bucket.matrices.length;
      if (!count) continue;
      const mesh = track(new THREE.InstancedMesh(bucket.geometry, bucket.material, count));
      for (let i = 0; i < count; i++) {
        mesh.setMatrixAt(i, bucket.matrices[i]);
        mesh.setColorAt(i, bucket.colors[i]);
      }
      mesh.instanceMatrix.needsUpdate = true;
      if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
      scene.add(mesh);
      totalInstances += count;
    }
    return totalInstances;
  }
}

function resolveMorphology(variety, stage, occurrence, tokens) {
  const profile = variety?.visualProfile || {};
  const profileId = variety?.visualProfileId || profile.id || `unprofiled-${variety?.id ?? 0}`;
  const variation = flowerInstanceVariation(profileId, stage, occurrence);
  const fallbackColor = resolveFallbackColor(variety, tokens);

  const primaryHex = validHex(profile.primaryColor, fallbackColor);
  const secondaryHex = validHex(profile.secondaryColors?.[0], primaryHex);
  const centerHex = validHex(profile.centerColor, secondaryHex);
  const shape = profile.shape && typeof profile.shape === 'object' ? profile.shape : {};

  const form =
    profile.flowerForm === 'BOMB' ||
    profile.flowerForm === 'JAPANESE' ||
    profile.flowerForm === 'ITO' ||
    profile.flowerForm === 'DOUBLE'
      ? profile.flowerForm
      : 'DOUBLE';

  const petalShape =
    profile.petalShape === 'BROAD' ||
    profile.petalShape === 'RUFFLED' ||
    profile.petalShape === 'WAVY' ||
    profile.petalShape === 'ROUNDED'
      ? profile.petalShape
      : 'ROUNDED';

  const centerType =
    profile.centerType === 'DOMED' ||
    profile.centerType === 'LEMON' ||
    profile.centerType === 'STAMINODES' ||
    profile.centerType === 'STAMENS' ||
    profile.centerType === 'LAYERED' ||
    profile.centerType === 'CLOSED'
      ? profile.centerType
      : 'CLOSED';

  const pattern =
    profile.colorPattern === 'FLECKS' ||
    profile.colorPattern === 'BLUSH' ||
    profile.colorPattern === 'BASE_FLARES' ||
    profile.colorPattern === 'BANDED' ||
    profile.colorPattern === 'PALE_EDGE'
      ? profile.colorPattern
      : 'NONE';

  const rawDiameter = flowerDiameterScale(profile);
  const boundedDiameter = 0.85 + (rawDiameter - 0.8) * 0.68;

  return {
    primaryHex,
    secondaryHex,
    centerHex,
    form,
    petalShape,
    centerType,
    pattern,
    outerPetals: Math.round(clamp(shape.outerPetals, 6, 18, 11)),
    layers: Math.round(clamp(shape.layers, 2, 13, 8)),
    ruffle: clamp(shape.ruffle, 0, 1, 0.42),
    cup: clamp(shape.cup, 0.1, 1, 0.62),
    petalWidth: clamp(shape.petalWidth, 0.55, 1.35, 0.96),
    centerRadius: clamp(shape.centerRadius, 0.15, 0.6, 0.32),
    density: clamp(profile.petalDensity, 20, 220, 125),
    headScale: boundedDiameter * variation.scale,
    spinOffset: variation.rotation,
  };
}

function pickOuterGeometry(geos, shape) {
  if (shape === 'BROAD') return geos.broad;
  if (shape === 'RUFFLED') return geos.ruffled;
  if (shape === 'WAVY') return geos.wavy;
  return geos.rounded;
}

/** Populate one 3D peony flower head (OPEN or BUD) into the instanced batcher. */
export function populatePeonyHead(
  THREE,
  headPos,
  headDir,
  seed,
  stage,
  variety,
  occurrence,
  tokens,
  geos,
  mats,
  batcher,
) {
  const m = resolveMorphology(variety, stage, occurrence, tokens);
  const up = new THREE.Vector3(0, 1, 0);
  const xAxis = new THREE.Vector3(1, 0, 0);
  const zAxis = new THREE.Vector3(0, 0, 1);

  const headRot = new THREE.Quaternion()
    .setFromUnitVectors(up, headDir)
    .multiply(new THREE.Quaternion().setFromAxisAngle(up, m.spinOffset));
  const headMatrix = new THREE.Matrix4().compose(headPos, headRot, new THREE.Vector3(1, 1, 1));

  const dummy = new THREE.Object3D();
  const worldMat = new THREE.Matrix4();
  const white = new THREE.Color('#ffffff');

  const place = (geo, mat, px, py, pz, yaw, tilt, roll, sx, sy, sz, col) => {
    dummy.position.set(px, py, pz);
    dummy.quaternion
      .setFromAxisAngle(up, yaw)
      .multiply(new THREE.Quaternion().setFromAxisAngle(xAxis, tilt))
      .multiply(new THREE.Quaternion().setFromAxisAngle(zAxis, roll));
    dummy.scale.set(sx, sy, sz);
    dummy.updateMatrix();
    worldMat.multiplyMatrices(headMatrix, dummy.matrix);
    batcher.add(geo, mat, worldMat, col);
  };

  const neutralMat = mats.getPetalMaterial('NEUTRAL');

  if (stage === 'BUD') {
    const budScale = m.headScale * 0.64;
    const primaryCol = new THREE.Color(m.primaryHex);
    const outerCol =
      m.pattern === 'BLUSH' || m.pattern === 'PALE_EDGE'
        ? new THREE.Color(mixHex(m.primaryHex, m.secondaryHex, 0.25))
        : primaryCol;

    place(
      geos.core,
      mats.coreMat,
      0,
      0.068 * budScale,
      0,
      0,
      0,
      0,
      0.92 * budScale,
      1.1 * budScale,
      0.92 * budScale,
      primaryCol.clone().offsetHSL(0, 0.02, -0.05),
    );

    const budLayers = [
      {count: 6, r: 0.022, y: -0.008, tilt: 0.14, len: 0.195, w: 0.195},
      {count: 6, r: 0.016, y: 0.01, tilt: 0.03, len: 0.185, w: 0.18},
      {count: 5, r: 0.01, y: 0.026, tilt: -0.06, len: 0.155, w: 0.155},
    ];
    budLayers.forEach((layer, lIdx) => {
      for (let j = 0; j < layer.count; j++) {
        const angle = (2 * Math.PI * j) / layer.count + lIdx * 0.65 + seed * 0.29;
        const shingle = j % 2 === 0 ? 0.03 : -0.03;
        const len = layer.len * budScale * (1 + 0.04 * signedNoise(seed + j, lIdx));
        const wid = layer.w * budScale * (0.94 + 0.06 * (m.petalWidth / 1.1));
        const col = (lIdx === 0 ? outerCol : primaryCol).clone().offsetHSL(0, 0.02, (lIdx - 1) * 0.035);
        place(
          geos.bud,
          neutralMat,
          Math.sin(angle) * (layer.r + shingle * 0.06) * budScale,
          (layer.y + (j % 2) * 0.003) * budScale,
          Math.cos(angle) * (layer.r + shingle * 0.06) * budScale,
          angle,
          layer.tilt + shingle + 0.025 * signedNoise(seed + lIdx, j),
          0.11 + 0.05 * signedNoise(seed + j, lIdx + 5),
          wid,
          len,
          len,
          col,
        );
      }
    });
    return {headScale: budScale};
  }

  const outerGeo = pickOuterGeometry(geos, m.petalShape);
  const patternMat =
    m.pattern === 'BLUSH' || m.pattern === 'PALE_EDGE' || m.pattern === 'BASE_FLARES' || m.pattern === 'FLECKS'
      ? mats.getPetalMaterial(m.pattern, m.primaryHex, m.secondaryHex)
      : null;

  const hasPaintedAlbedo = m.pattern === 'BLUSH' || m.pattern === 'PALE_EDGE' || m.pattern === 'BASE_FLARES';
  const primaryCol = new THREE.Color(m.primaryHex);
  const secondaryCol = new THREE.Color(m.secondaryHex);
  const centerCol = new THREE.Color(m.centerHex);

  const pickPetalLook = (ringT, j, isCenter = false) => {
    const shadeShift = ringT * 0.04 - 0.025 + 0.015 * signedNoise(j, Math.round(ringT * 10));
    if (m.pattern === 'FLECKS' && patternMat && ringT > 0.3 && (j + seed) % 3 !== 0) {
      return {mat: patternMat, col: white.clone().offsetHSL(0, 0, shadeShift * 0.35)};
    }
    if (hasPaintedAlbedo && patternMat && !isCenter) {
      return {mat: patternMat, col: white.clone().offsetHSL(0, 0, shadeShift * 0.4)};
    }
    if (isCenter) {
      return {mat: neutralMat, col: centerCol.clone().offsetHSL(0, 0.02, shadeShift)};
    }
    if (m.pattern === 'BANDED') {
      const mixAmt = ringT > 0.44 ? Math.min(1, (ringT - 0.44) / 0.25) : 0;
      const col = primaryCol.clone().lerp(secondaryCol, mixAmt).offsetHSL(0, 0.02, shadeShift);
      return {mat: neutralMat, col};
    }
    return {mat: neutralMat, col: primaryCol.clone().offsetHSL(0, 0.02, shadeShift)};
  };

  const addStaminodeCushion = (radiusScale) => {
    place(
      geos.core,
      mats.coreMat,
      0,
      0.028 * m.headScale,
      0,
      0,
      0,
      0,
      1.05 * radiusScale * m.headScale,
      0.56 * m.headScale,
      1.05 * radiusScale * m.headScale,
      centerCol.clone().offsetHSL(0, 0.03, -0.06),
    );
    const count = 96;
    for (let j = 0; j < count; j++) {
      const angle = j * GOLDEN_ANGLE + seed * 0.17 + signedNoise(j, 33) * 0.14;
      const frac = Math.sqrt((j + 0.5) / count);
      const r = frac * 0.092 * radiusScale * m.headScale;
      const y = (0.024 + (1 - frac * frac) * 0.056) * m.headScale;
      const tilt = -0.08 + frac * 0.86 + signedNoise(seed + j, 41) * 0.12;
      const len = (0.088 + (1 - frac * 0.3) * 0.048) * m.headScale;
      const w = len * (0.98 + 0.18 * signedNoise(j, 53));
      const col = centerCol.clone().offsetHSL(0, 0.04 * frac - 0.02, 0.03 * (1 - frac) - 0.03);
      place(
        geos.staminode,
        neutralMat,
        Math.sin(angle) * r,
        y,
        Math.cos(angle) * r,
        angle,
        tilt,
        0.18 * signedNoise(j, 61),
        w,
        len,
        len,
        col,
      );
    }
  };

  const addStamenRing = () => {
    const s = 1.02 * m.headScale;
    place(geos.stamenCluster, mats.vertexColoredMat, 0, 0.022 * m.headScale, 0, seed * 0.4, 0, 0, s, s, s, white);
  };

  if (m.form === 'JAPANESE') {
    const guardRings = [
      {count: m.outerPetals, r: 0.056, y: -0.004, tilt: 1.12, len: 0.195},
      {count: Math.max(7, m.outerPetals - 1), r: 0.044, y: 0.01, tilt: 0.86, len: 0.175},
    ];
    guardRings.forEach((ring, rIdx) => {
      for (let j = 0; j < ring.count; j++) {
        const angle = (2 * Math.PI * j) / ring.count + rIdx * 0.34 + seed * 0.21;
        const shingle = j % 2 === 0 ? 0.032 : -0.032;
        const len = ring.len * m.headScale * (1 + 0.04 * signedNoise(seed + rIdx, j));
        const w = len * (0.9 + 0.2 * m.petalWidth);
        const looked = pickPetalLook(rIdx * 0.2, j);
        place(
          outerGeo,
          looked.mat,
          Math.sin(angle) * (ring.r + shingle * 0.04) * m.headScale,
          (ring.y + (j % 2) * 0.003) * m.headScale,
          Math.cos(angle) * (ring.r + shingle * 0.04) * m.headScale,
          angle,
          ring.tilt + shingle + 0.03 * signedNoise(seed + j, rIdx),
          0.05 * signedNoise(j, rIdx + 8),
          w,
          len,
          len,
          looked.col,
        );
      }
    });
    addStaminodeCushion(clamp(m.centerRadius / 0.45, 0.88, 1.25, 1.08));
    return {headScale: m.headScale};
  }

  if (m.form === 'ITO') {
    const tiers = [
      {count: m.outerPetals, r: 0.056, y: -0.004, tilt: 1.16, len: 0.195},
      {count: Math.max(7, m.outerPetals - 1), r: 0.044, y: 0.008, tilt: 0.86, len: 0.174},
      {count: Math.max(6, m.outerPetals - 2), r: 0.034, y: 0.018, tilt: 0.56, len: 0.148},
    ];
    tiers.forEach((tier, tIdx) => {
      for (let j = 0; j < tier.count; j++) {
        const angle = (2 * Math.PI * j) / tier.count + tIdx * 0.52 + seed * 0.23;
        const shingle = j % 2 === 0 ? 0.035 : -0.035;
        const len = tier.len * m.headScale * (1 + 0.05 * signedNoise(seed + tIdx, j));
        const w = len * (0.94 + 0.18 * m.petalWidth);
        const looked = pickPetalLook(tIdx * 0.25, j);
        place(
          outerGeo,
          looked.mat,
          Math.sin(angle) * (tier.r + shingle * 0.04) * m.headScale,
          (tier.y + (j % 2) * 0.003) * m.headScale,
          Math.cos(angle) * (tier.r + shingle * 0.04) * m.headScale,
          angle,
          tier.tilt + shingle + 0.04 * signedNoise(seed + j, tIdx),
          0.07 * signedNoise(j, tIdx + 12),
          w,
          len,
          len,
          looked.col,
        );
      }
    });
    addStamenRing();
    return {headScale: m.headScale};
  }

  if (m.form === 'BOMB') {
    const guardRings = [
      {count: m.outerPetals, r: 0.06, y: -0.006, tilt: 1.24, len: 0.185},
      {count: Math.max(8, m.outerPetals - 2), r: 0.05, y: 0.006, tilt: 1.0, len: 0.168},
    ];
    guardRings.forEach((ring, rIdx) => {
      for (let j = 0; j < ring.count; j++) {
        const angle = (2 * Math.PI * j) / ring.count + rIdx * 0.48 + seed * 0.25;
        const shingle = j % 2 === 0 ? 0.03 : -0.03;
        const len = ring.len * m.headScale * (1 + 0.04 * signedNoise(seed + rIdx, j));
        const w = len * (0.88 + 0.18 * m.petalWidth);
        const looked = pickPetalLook(rIdx * 0.15, j);
        place(
          outerGeo,
          looked.mat,
          Math.sin(angle) * ring.r * m.headScale,
          (ring.y + (j % 2) * 0.003) * m.headScale,
          Math.cos(angle) * ring.r * m.headScale,
          angle,
          ring.tilt + shingle + 0.03 * signedNoise(seed + j, rIdx),
          0.05 * signedNoise(j, rIdx + 4),
          w,
          len,
          len,
          looked.col,
        );
      }
    });

    const bombScale = clamp(m.centerRadius / 0.45, 0.92, 1.2, 1.05);
    place(
      geos.core,
      mats.coreMat,
      0,
      0.058 * m.headScale,
      0,
      0,
      0,
      0,
      0.78 * bombScale * m.headScale,
      0.74 * bombScale * m.headScale,
      0.78 * bombScale * m.headScale,
      primaryCol.clone().offsetHSL(0, 0.03, -0.08),
    );

    const bombCount = 52;
    for (let j = 0; j < bombCount; j++) {
      const frac = (j + 0.35) / bombCount;
      const angle = j * GOLDEN_ANGLE + seed * 0.37;
      const theta = Math.acos(1 - frac * 0.93);
      const r = Math.sin(theta) * 0.072 * bombScale * m.headScale;
      const y = (0.026 + Math.cos(theta) * 0.068 * bombScale) * m.headScale;
      const tilt = -0.14 + theta * 0.8 + 0.05 * signedNoise(seed + j, 29);
      const len = (0.124 + 0.028 * Math.sin(theta)) * m.headScale;
      const w = len * (0.98 + 0.12 * m.petalWidth);

      let col;
      let mat;
      if (m.pattern === 'BANDED') {
        const band = Math.sin(frac * Math.PI);
        col = primaryCol.clone().lerp(secondaryCol, band * 0.82).offsetHSL(0, 0.02, (1 - frac) * 0.04 - 0.025);
        mat = neutralMat;
      } else {
        const looked = pickPetalLook(0.42 + (1 - frac) * 0.58, j);
        col = looked.col;
        mat = looked.mat;
      }

      place(
        geos.innerPuff,
        mat,
        Math.sin(angle) * r,
        y,
        Math.cos(angle) * r,
        angle,
        tilt,
        0.1 * signedNoise(j, 31),
        w,
        len,
        len,
        col,
      );
    }
    return {headScale: m.headScale};
  }

  const coreCol = m.centerType === 'LEMON' ? centerCol : primaryCol;
  place(
    geos.core,
    mats.coreMat,
    0,
    0.042 * m.headScale,
    0,
    0,
    0,
    0,
    0.66 * m.headScale,
    0.58 * m.headScale,
    0.66 * m.headScale,
    coreCol.clone().offsetHSL(0, 0.03, -0.08),
  );

  const guardRings = [
    {count: m.outerPetals, r: 0.054, y: -0.005, tilt: 1.02 + (1 - m.cup) * 0.24, len: 0.185},
    {count: Math.max(7, m.outerPetals - 1), r: 0.044, y: 0.008, tilt: 0.78 + (1 - m.cup) * 0.2, len: 0.168},
  ];
  guardRings.forEach((ring, rIdx) => {
    for (let j = 0; j < ring.count; j++) {
      const angle = (2 * Math.PI * j) / ring.count + rIdx * 0.55 + seed * 0.37;
      const shingle = j % 2 === 0 ? 0.032 : -0.032;
      const len = ring.len * m.headScale * (1 + 0.04 * signedNoise(seed + rIdx, j));
      const w = len * (0.86 + 0.18 * m.petalWidth);
      const looked = pickPetalLook(rIdx * 0.18, j);
      place(
        outerGeo,
        looked.mat,
        Math.sin(angle) * (ring.r + shingle * 0.05) * m.headScale,
        (ring.y + (j % 2) * 0.003) * m.headScale,
        Math.cos(angle) * (ring.r + shingle * 0.05) * m.headScale,
        angle,
        ring.tilt + shingle + 0.03 * signedNoise(seed + j, rIdx),
        0.05 * signedNoise(j, rIdx + 3),
        w,
        len,
        len,
        looked.col,
      );
    }
  });

  if (m.centerType === 'STAMINODES') {
    addStaminodeCushion(0.84);
    return {headScale: m.headScale};
  }
  if (m.centerType === 'STAMENS') {
    addStamenRing();
    return {headScale: m.headScale};
  }

  const innerCount = Math.round(30 + (m.density / 200) * 14);
  const isDomed = m.centerType === 'DOMED';
  const isLemon = m.centerType === 'LEMON';
  const isLayered = m.centerType === 'LAYERED';

  for (let j = 0; j < innerCount; j++) {
    const frac = Math.sqrt((j + 0.25) / innerCount);
    const ringT = 1 - frac * 0.65;
    const angle = j * GOLDEN_ANGLE + seed * 0.43 + signedNoise(j, 17) * 0.12;
    const r = frac * 0.044 * m.headScale;
    const crownLift = isDomed ? 0.054 : isLemon ? 0.046 : 0.038;
    const y = (0.012 + (1 - frac * frac) * crownLift + signedNoise(seed + j, 19) * 0.004) * m.headScale;
    const tilt = -0.14 + frac * (0.8 + (1 - m.cup) * 0.14) + 0.045 * signedNoise(j, 23);
    const len = (0.118 + frac * 0.042) * m.headScale * (1 + 0.05 * signedNoise(seed + j, 29));
    const w = len * (0.94 + 0.14 * m.petalWidth);

    const isCenterTint = (isLemon && frac < 0.72) || (isLayered && frac < 0.55);
    const looked = pickPetalLook(ringT, j, isCenterTint);
    const geo = frac > 0.72 && m.petalShape === 'WAVY' ? geos.wavy : geos.innerPuff;

    place(
      geo,
      looked.mat,
      Math.sin(angle) * r,
      y,
      Math.cos(angle) * r,
      angle,
      tilt,
      0.09 * signedNoise(j, 31),
      w,
      len,
      len,
      looked.col,
    );
  }

  return {headScale: m.headScale};
}
