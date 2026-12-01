import type * as ThreeNS from 'three';
import type {Flower, Material, Variety} from './types';

type THREE = typeof ThreeNS;

export interface BouquetSceneInput {
  flowers: Flower[];
  varieties: Variety[];
  packaging?: Material;
  ribbon?: Material;
}

export interface StemPlan {
  flower: Flower;
  headPos: ThreeNS.Vector3;
  headDir: ThreeNS.Vector3;
  curve: ThreeNS.CatmullRomCurve3;
  seed: number;
  tiltAngle: number;
}

export interface SceneTokens {
  light: string;
  ground: string;
  stem: string;
  white: string;
  pink: string;
  red: string;
  coral: string;
  wrap: string;
  ribbonWhite: string;
  ribbonPink: string;
}

const MAX_RENDERED_STEMS = 51;
const GOLDEN_ANGLE = 2.399963229728653;
const WAIST_Y = 0.64;

/** Deterministic pseudo-random value in [-1, 1] for stable layouts across renders. */
function signedNoise(index: number, salt: number): number {
  const x = Math.sin((index + 1) * 12.9898 + salt * 78.233) * 43758.5453;
  const frac = x - Math.floor(x);
  return frac * 2 - 1;
}

/** Hash composition parameters into a stable numeric seed. */
function compositionSeed(flowers: Flower[]): number {
  return flowers.reduce(
    (acc, f, idx) => acc + (f.variety_id * 31 + (f.stage === 'OPEN' ? 17 : 7)) * (idx + 1),
    0,
  );
}

/**
 * Expand stems up to `limit` and permute them deterministically across spiral slots
 * so mixed varieties/stages spread evenly without colliding into spiral wedges.
 */
export function expandInterleavedStems(flowers: Flower[], limit = MAX_RENDERED_STEMS): Flower[] {
  const expanded: Flower[] = [];
  for (const f of flowers) {
    if (f.quantity <= 0) continue;
    const take = Math.min(f.quantity, limit - expanded.length);
    for (let i = 0; i < take; i++) expanded.push(f);
    if (expanded.length >= limit) break;
  }
  const n = expanded.length;
  if (n <= 2) return expanded;

  const seed = compositionSeed(flowers);
  const order = Array.from({length: n}, (_, idx) => ({
    flower: expanded[idx]!,
    key: signedNoise(idx + seed, 91),
  }));
  order.sort((a, b) => a.key - b.key);
  return order.map((item) => item.flower);
}

/** Resolve variety color token with substring matching for Russian color names. */
function resolveVarietyColor(variety: Variety | undefined, tokens: SceneTokens): string {
  const raw = (variety?.color || '').toLowerCase();
  if (raw.includes('бел') || raw.includes('крем')) return tokens.white;
  if (raw.includes('красн') || raw.includes('борд')) return tokens.red;
  if (raw.includes('корал') || raw.includes('персик') || raw.includes('оранж')) return tokens.coral;
  return tokens.pink;
}

/**
 * Build a cupped, rounded obovate peony petal with vertex-color self-occlusion
 * (deeper tone at the base, luminous along the ruffled upper margin).
 */
function buildOpenPetalGeometry(THREE: THREE): ThreeNS.BufferGeometry {
  const segX = 3;
  const segY = 4;
  const positions: number[] = [];
  const colors: number[] = [];
  const indices: number[] = [];

  for (let iy = 0; iy <= segY; iy++) {
    const t = iy / segY;
    const width = 0.14 + 0.44 * Math.pow(Math.sin(Math.PI * (0.04 + 0.9 * t)), 0.62);
    const shade = 0.72 + 0.28 * Math.pow(t, 0.7);
    for (let ix = 0; ix <= segX; ix++) {
      const u = (ix / segX) * 2 - 1;
      const x = u * width;
      const y = t - 0.07 * u * u * t * t;
      const belly = 0.14 * Math.sin(Math.PI * Math.pow(t, 0.85));
      const sideCup = -0.17 * u * u * Math.sin(Math.PI * t);
      const ruffle = 0.025 * Math.sin(u * 4.4 + 0.5) * t * t;
      const lipCurl = t > 0.78 ? 0.028 * Math.pow((t - 0.78) / 0.22, 1.4) : 0;
      positions.push(x, y, belly + sideCup + ruffle + lipCurl);
      colors.push(shade, shade * 0.97, shade * 0.99);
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
  geometry.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3));
  geometry.setIndex(indices);
  geometry.computeVertexNormals();
  return geometry;
}

/** Build a deeply curved, spherical-lune petal for plump closed peony buds. */
function buildBudPetalGeometry(THREE: THREE): ThreeNS.BufferGeometry {
  const segX = 3;
  const segY = 4;
  const positions: number[] = [];
  const colors: number[] = [];
  const indices: number[] = [];

  for (let iy = 0; iy <= segY; iy++) {
    const t = iy / segY;
    const phi = t * Math.PI;
    const y = 0.5 * (1 - Math.cos(phi));
    const arcZ = 0.34 * Math.sin(phi);
    const width = 0.46 * Math.sin(phi * 0.88 + 0.18);
    const shade = 0.78 + 0.22 * Math.pow(t, 0.65);
    for (let ix = 0; ix <= segX; ix++) {
      const u = (ix / segX) * 2 - 1;
      const x = u * width;
      const z = arcZ - 0.15 * u * u * Math.sin(phi);
      positions.push(x, y, z);
      colors.push(shade, shade * 0.98, shade);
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
  geometry.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3));
  geometry.setIndex(indices);
  geometry.computeVertexNormals();
  return geometry;
}

/** Merge raw triangle buffers (positions + indices) into a single BufferGeometry. */
function createMergedBuffer(
  THREE: THREE,
  positions: number[],
  indices: number[],
): ThreeNS.BufferGeometry {
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geometry.setIndex(indices);
  geometry.computeVertexNormals();
  return geometry;
}

/** Append a pointed, midrib-folded leaflet to raw position/index arrays. */
function appendLeaflet(
  positions: number[],
  indices: number[],
  origin: [number, number, number],
  yaw: number,
  pitch: number,
  length: number,
  width: number,
): void {
  const base = positions.length / 3;
  const cosY = Math.cos(yaw);
  const sinY = Math.sin(yaw);
  const cosP = Math.cos(pitch);
  const sinP = Math.sin(pitch);

  const localPts: [number, number, number][] = [
    [0, 0, 0],
    [-width, 0.03 * length, 0.38 * length],
    [0, 0.06 * length, 0.42 * length],
    [width, 0.03 * length, 0.38 * length],
    [-width * 0.55, -0.02 * length, 0.72 * length],
    [0, 0.01 * length, 0.75 * length],
    [width * 0.55, -0.02 * length, 0.72 * length],
    [0, -0.09 * length, length],
  ];

  for (const [lx, ly, lz] of localPts) {
    const py = ly * cosP - lz * sinP;
    const pz = ly * sinP + lz * cosP;
    const rx = lx * cosY + pz * sinY;
    const rz = -lx * sinY + pz * cosY;
    positions.push(origin[0] + rx, origin[1] + py, origin[2] + rz);
  }

  const tris = [
    0, 2, 1, 0, 3, 2,
    1, 2, 4, 2, 5, 4,
    2, 3, 6, 2, 6, 5,
    4, 5, 7, 5, 6, 7,
  ];
  for (const idx of tris) indices.push(base + idx);
}

/** Build a compound 3-leaflet peony foliage geometry. */
function buildCompoundLeafGeometry(THREE: THREE): ThreeNS.BufferGeometry {
  const positions: number[] = [];
  const indices: number[] = [];
  appendLeaflet(positions, indices, [0, 0.02, 0.14], 0, 0.22, 0.85, 0.25);
  appendLeaflet(positions, indices, [0.02, 0.01, 0.08], 0.72, 0.28, 0.68, 0.21);
  appendLeaflet(positions, indices, [-0.02, 0.01, 0.08], -0.72, 0.28, 0.68, 0.21);
  return createMergedBuffer(THREE, positions, indices);
}

/** Build a 5-sepal calyx cup sitting at the base of every peony head. */
function buildCalyxGeometry(THREE: THREE): ThreeNS.BufferGeometry {
  const positions: number[] = [];
  const indices: number[] = [];
  const ringCount = 5;

  positions.push(0, -0.055, 0);
  for (let i = 0; i < ringCount; i++) {
    const a = (i / ringCount) * Math.PI * 2;
    positions.push(Math.sin(a) * 0.055, 0.01, Math.cos(a) * 0.055);
  }
  for (let i = 0; i < ringCount; i++) {
    const next = (i + 1) % ringCount;
    indices.push(0, 1 + i, 1 + next);
  }

  for (let i = 0; i < ringCount; i++) {
    const yaw = (i / ringCount) * Math.PI * 2 + 0.31;
    appendLeaflet(
      positions,
      indices,
      [Math.sin(yaw) * 0.038, 0.005, Math.cos(yaw) * 0.038],
      yaw,
      -0.36,
      0.13,
      0.044,
    );
  }
  return createMergedBuffer(THREE, positions, indices);
}

/** Build a smooth 3D ribbon strip along a CatmullRomCurve3. */
function buildRibbonStripGeometry(
  THREE: THREE,
  curve: ThreeNS.CatmullRomCurve3,
  halfWidth: number,
  segments: number,
): ThreeNS.BufferGeometry {
  const positions: number[] = [];
  const indices: number[] = [];
  const up = new THREE.Vector3(0, 1, 0);
  const fallbackUp = new THREE.Vector3(0, 0, 1);
  const side = new THREE.Vector3();

  for (let i = 0; i <= segments; i++) {
    const t = i / segments;
    const pt = curve.getPoint(t);
    const tangent = curve.getTangent(t).normalize();
    const ref = Math.abs(tangent.dot(up)) > 0.92 ? fallbackUp : up;
    side.crossVectors(tangent, ref).normalize();

    const w = halfWidth * (0.88 + 0.18 * Math.sin(Math.PI * t));
    positions.push(pt.x - side.x * w, pt.y - side.y * w, pt.z - side.z * w);
    positions.push(pt.x + side.x * w, pt.y + side.y * w, pt.z + side.z * w);
  }

  for (let i = 0; i < segments; i++) {
    const a = i * 2;
    const b = a + 2;
    indices.push(a, a + 1, b, a + 1, b + 1, b);
  }
  return createMergedBuffer(THREE, positions, indices);
}

/** Build a single curved florist wrapping paper sheet around the cinched waist. */
function buildWrapSheetGeometry(
  THREE: THREE,
  angleCenter: number,
  angularSpan: number,
  waistRadius: number,
  topRadius: number,
  topHeight: number,
  bottomRadius: number,
): ThreeNS.BufferGeometry {
  const segU = 4;
  const segV = 5;
  const positions: number[] = [];
  const indices: number[] = [];
  const bottomY = 0.16;

  for (let iv = 0; iv <= segV; iv++) {
    const v = iv / segV;
    let y: number;
    let baseR: number;
    if (v <= 0.3) {
      const k = v / 0.3;
      y = bottomY + (WAIST_Y - bottomY) * k;
      baseR = bottomRadius + (waistRadius - bottomRadius) * Math.pow(k, 0.85);
    } else {
      const k = (v - 0.3) / 0.7;
      y = WAIST_Y + (topHeight - WAIST_Y) * k;
      baseR = waistRadius + (topRadius - waistRadius) * Math.pow(k, 0.82);
    }

    for (let iu = 0; iu <= segU; iu++) {
      const u = (iu / segU) * 2 - 1;
      const theta = angleCenter + u * angularSpan * 0.5;
      const edgeDrop = v > 0.5 ? -0.13 * u * u * Math.pow((v - 0.5) * 2, 1.45) : 0;
      const pleat = 0.024 * Math.cos(u * Math.PI) * Math.sin(v * Math.PI);
      const r = baseR + pleat;
      positions.push(Math.sin(theta) * r, y + edgeDrop, Math.cos(theta) * r);
    }
  }

  for (let iv = 0; iv < segV; iv++) {
    for (let iu = 0; iu < segU; iu++) {
      const a = iv * (segU + 1) + iu;
      const b = a + (segU + 1);
      indices.push(a, a + 1, b, a + 1, b + 1, b);
    }
  }
  return createMergedBuffer(THREE, positions, indices);
}

/** Plan deterministic florist-spiral stem curves and flower head coordinates. */
export function planBouquetStems(
  THREE: THREE,
  flowers: Flower[],
): {plans: StemPlan[]; domeRadius: number; waistRadius: number} {
  const stems = expandInterleavedStems(flowers, MAX_RENDERED_STEMS);
  const count = stems.length;
  if (!count) return {plans: [], domeRadius: 0.2, waistRadius: 0.04};

  const baseSeed = compositionSeed(flowers);
  const domeRadius = count === 1 ? 0 : Math.min(0.88, 0.2 + Math.sqrt(count - 1) * 0.115);
  const waistRadius = count === 1 ? 0.014 : Math.min(0.095, 0.024 + Math.sqrt(count) * 0.011);

  const plans = stems.map((flower, i) => {
    const angle = i * GOLDEN_ANGLE + (baseSeed % 17) * 0.21;
    const radialFrac = count === 1 ? 0 : Math.sqrt((i + 0.35) / count);
    const radius = radialFrac * domeRadius;

    const jx = signedNoise(i + baseSeed, 1) * 0.018;
    const jz = signedNoise(i + baseSeed, 2) * 0.018;
    const jy = signedNoise(i + baseSeed, 3) * 0.036;

    const hx = (count === 1 ? 0.03 : Math.cos(angle) * radius) + jx;
    const hz = (count === 1 ? 0.02 : Math.sin(angle) * radius) + jz;
    const domeLift = 0.28 * (1 - Math.pow(radialFrac, 1.3));
    const stageLift = flower.stage === 'BUD' ? 0.035 : 0;
    const hy = 2.0 + domeLift + stageLift + jy;

    const headPos = new THREE.Vector3(hx, hy, hz);
    const headDir = new THREE.Vector3(
      count === 1 ? 0.06 : hx * 0.42,
      1,
      count === 1 ? 0.05 : hz * 0.42,
    ).normalize();

    const waistAngle = angle - 0.36;
    const baseAngle = angle - 0.72;
    const waistR = waistRadius * (0.35 + 0.65 * radialFrac);
    const baseR = waistRadius * 1.45 + radialFrac * 0.07;

    const pBase = new THREE.Vector3(
      Math.cos(baseAngle) * baseR,
      0.08 + Math.abs(signedNoise(i, 4)) * 0.025,
      Math.sin(baseAngle) * baseR,
    );
    const pWaist = new THREE.Vector3(
      Math.cos(waistAngle) * waistR,
      WAIST_Y,
      Math.sin(waistAngle) * waistR,
    );
    const pMid = new THREE.Vector3(
      hx * 0.48,
      1.36 + domeLift * 0.35,
      hz * 0.48,
    );
    const pTop = headPos.clone().addScaledVector(headDir, -0.05);

    const curve = new THREE.CatmullRomCurve3([pBase, pWaist, pMid, pTop]);
    return {
      flower,
      headPos,
      headDir,
      curve,
      seed: i * 13 + baseSeed,
      tiltAngle: angle,
    };
  });

  return {plans, domeRadius, waistRadius};
}

/** Populate a Three.js scene with the peony bouquet, wrapping, and 3D bow. */
export function renderBouquetScene(
  THREE: THREE,
  scene: ThreeNS.Scene,
  input: BouquetSceneInput,
  tokens: SceneTokens,
  track: <T extends {dispose: () => void}>(instance: T) => T,
  registerGeo: <T extends {dispose: () => void}>(g: T) => T,
  registerMat: <T extends {dispose: () => void}>(m: T) => T,
): {cameraDistance: number; targetY: number} {
  const warmGround = new THREE.Color(tokens.white).lerp(new THREE.Color(tokens.ground), 0.2);
  scene.add(new THREE.HemisphereLight(tokens.light, warmGround, 1.3));
  scene.add(new THREE.AmbientLight(tokens.light, 0.38));

  const addLamp = (x: number, y: number, z: number, intensity: number) => {
    const lamp = new THREE.DirectionalLight(tokens.light, intensity);
    lamp.position.set(x, y, z);
    scene.add(lamp);
  };
  addLamp(3.2, 5.5, 4.2, 1.5);
  addLamp(-4.0, 3.0, 2.6, 0.82);
  addLamp(0.0, 4.2, -4.5, 1.0);

  const {plans, domeRadius, waistRadius} = planBouquetStems(THREE, input.flowers);
  if (!plans.length) {
    return {cameraDistance: 3.9, targetY: 1.35};
  }

  const stemMat = registerMat(
    new THREE.MeshStandardMaterial({color: tokens.stem, roughness: 0.78, side: THREE.DoubleSide}),
  );
  const foliageMat = registerMat(
    new THREE.MeshStandardMaterial({color: tokens.light, roughness: 0.72, side: THREE.DoubleSide}),
  );
  const stemColorBase = new THREE.Color(tokens.stem);

  const leafGeo = registerGeo(buildCompoundLeafGeometry(THREE));
  const calyxGeo = registerGeo(buildCalyxGeometry(THREE));
  const leafMesh = track(new THREE.InstancedMesh(leafGeo, foliageMat, plans.length * 2));
  const calyxMesh = track(new THREE.InstancedMesh(calyxGeo, foliageMat, plans.length));
  scene.add(leafMesh, calyxMesh);

  const up = new THREE.Vector3(0, 1, 0);
  const dummy = new THREE.Object3D();

  plans.forEach((plan, i) => {
    const tube = registerGeo(new THREE.TubeGeometry(plan.curve, 5, 0.0115, 5, false));
    scene.add(new THREE.Mesh(tube, stemMat));

    dummy.position.copy(plan.headPos).addScaledVector(plan.headDir, -0.022);
    dummy.quaternion.setFromUnitVectors(up, plan.headDir);
    const calyxScale = plan.flower.stage === 'BUD' ? 0.92 : 1.04;
    dummy.scale.set(calyxScale, calyxScale, calyxScale);
    dummy.updateMatrix();
    calyxMesh.setMatrixAt(i, dummy.matrix);
    calyxMesh.setColorAt(i, stemColorBase.clone().offsetHSL(0, 0.02, -0.04));

    // Place compound foliage right below the dome collar and along mid-upper stems.
    for (let j = 0; j < 2; j++) {
      const t = 0.6 + j * 0.19 + (i % 3) * 0.018;
      const point = plan.curve.getPoint(t);
      const leafYaw = plan.tiltAngle + (j === 0 ? 0.85 : -1.05) + signedNoise(i, 10 + j) * 0.25;
      dummy.position.copy(point);
      dummy.rotation.set(0.18, leafYaw, 0);
      const leafScale = 0.27 + (i % 3) * 0.025;
      dummy.scale.set(leafScale, leafScale, leafScale);
      dummy.updateMatrix();
      const idx = i * 2 + j;
      leafMesh.setMatrixAt(idx, dummy.matrix);
      leafMesh.setColorAt(
        idx,
        stemColorBase.clone().offsetHSL(0.01 * signedNoise(i, 20 + j), 0.03, -0.05 + j * 0.02),
      );
    }
  });

  const openPlans = plans.filter((p) => p.flower.stage === 'OPEN');
  const budPlans = plans.filter((p) => p.flower.stage === 'BUD');

  const petalMat = registerMat(
    new THREE.MeshStandardMaterial({
      color: tokens.light,
      vertexColors: true,
      roughness: 0.62,
      metalness: 0.0,
      side: THREE.DoubleSide,
    }),
  );

  const headMatrix = new THREE.Matrix4();
  const localMatrix = new THREE.Matrix4();
  const xAxis = new THREE.Vector3(1, 0, 0);

  if (openPlans.length) {
    const layerCounts = [6, 7, 6, 6, 5];
    const petalsPerHead = 30;
    const openGeo = registerGeo(buildOpenPetalGeometry(THREE));
    const openMesh = track(
      new THREE.InstancedMesh(openGeo, petalMat, openPlans.length * petalsPerHead),
    );
    scene.add(openMesh);

    const stamenGeo = registerGeo(new THREE.SphereGeometry(0.04, 6, 4));
    const stamenMat = registerMat(
      new THREE.MeshStandardMaterial({color: '#ecd07a', roughness: 0.72}),
    );
    const stamenMesh = track(new THREE.InstancedMesh(stamenGeo, stamenMat, openPlans.length));
    scene.add(stamenMesh);

    let inst = 0;
    openPlans.forEach((plan, pIdx) => {
      const variety = input.varieties.find((v) => v.id === plan.flower.variety_id);
      const base = new THREE.Color(resolveVarietyColor(variety, tokens));
      const headRot = new THREE.Quaternion().setFromUnitVectors(up, plan.headDir);
      headMatrix.compose(plan.headPos, headRot, new THREE.Vector3(1, 1, 1));

      dummy.position.set(0, 0.048, 0);
      dummy.quaternion.identity();
      dummy.scale.set(1, 0.62, 1);
      dummy.updateMatrix();
      localMatrix.multiplyMatrices(headMatrix, dummy.matrix);
      stamenMesh.setMatrixAt(pIdx, localMatrix);

      for (let layer = 0; layer < layerCounts.length; layer++) {
        const count = layerCounts[layer]!;
        const outer = 1 - layer / (layerCounts.length - 1);
        for (let j = 0; j < count; j++) {
          const angle = (2 * Math.PI * j) / count + layer * 1.17 + plan.seed * 0.37;
          const tilt = 0.12 + outer * 0.9 + 0.035 * signedNoise(plan.seed + j, layer);
          const radius = 0.012 + outer * 0.062;
          const length = (0.145 + outer * 0.068) * (1 + 0.04 * signedNoise(plan.seed + layer, j));
          const widthScale = length * (0.94 + outer * 0.14);

          dummy.position.set(
            Math.sin(angle) * radius,
            -0.008 + layer * 0.014,
            Math.cos(angle) * radius,
          );
          dummy.quaternion
            .setFromAxisAngle(up, angle)
            .multiply(new THREE.Quaternion().setFromAxisAngle(xAxis, tilt));
          dummy.scale.set(widthScale, length, length);
          dummy.updateMatrix();
          localMatrix.multiplyMatrices(headMatrix, dummy.matrix);
          openMesh.setMatrixAt(inst, localMatrix);

          const lightnessShift = (1 - outer) * 0.06 - 0.03 + 0.015 * signedNoise(j, layer);
          const shade = base.clone().offsetHSL(0, outer * 0.04, lightnessShift);
          openMesh.setColorAt(inst, shade);
          inst++;
        }
      }
    });
  }

  if (budPlans.length) {
    const budCounts = [5, 6, 5, 4];
    const petalsPerBud = 20;
    const budGeo = registerGeo(buildBudPetalGeometry(THREE));
    const budMesh = track(
      new THREE.InstancedMesh(budGeo, petalMat, budPlans.length * petalsPerBud),
    );
    const coreGeo = registerGeo(new THREE.SphereGeometry(0.068, 8, 6));
    const coreMat = registerMat(
      new THREE.MeshStandardMaterial({color: tokens.light, roughness: 0.64}),
    );
    const coreMesh = track(new THREE.InstancedMesh(coreGeo, coreMat, budPlans.length));
    scene.add(budMesh, coreMesh);

    let inst = 0;
    budPlans.forEach((plan, bIdx) => {
      const variety = input.varieties.find((v) => v.id === plan.flower.variety_id);
      const base = new THREE.Color(resolveVarietyColor(variety, tokens));
      const headRot = new THREE.Quaternion().setFromUnitVectors(up, plan.headDir);
      headMatrix.compose(plan.headPos, headRot, new THREE.Vector3(1, 1, 1));

      // Solid inner core prevents hollow top gap when viewing buds from above.
      dummy.position.set(0, 0.098, 0);
      dummy.quaternion.identity();
      dummy.scale.set(0.95, 1.08, 0.95);
      dummy.updateMatrix();
      localMatrix.multiplyMatrices(headMatrix, dummy.matrix);
      coreMesh.setMatrixAt(bIdx, localMatrix);
      coreMesh.setColorAt(bIdx, base.clone().offsetHSL(0, 0.02, 0.05));

      for (let layer = 0; layer < budCounts.length; layer++) {
        const count = budCounts[layer]!;
        const outer = 1 - layer / (budCounts.length - 1);
        for (let j = 0; j < count; j++) {
          const angle = (2 * Math.PI * j) / count + layer * 1.05 + plan.seed * 0.41;
          const tilt = -0.04 + outer * 0.16;
          const radius = 0.008 + outer * 0.022;
          const size = (0.155 + outer * 0.028) * (1 + 0.03 * signedNoise(plan.seed, j + layer));

          dummy.position.set(
            Math.sin(angle) * radius,
            -0.008 + layer * 0.007,
            Math.cos(angle) * radius,
          );
          dummy.quaternion
            .setFromAxisAngle(up, angle)
            .multiply(new THREE.Quaternion().setFromAxisAngle(xAxis, tilt));
          dummy.scale.set(size * 0.92, size, size);
          dummy.updateMatrix();
          localMatrix.multiplyMatrices(headMatrix, dummy.matrix);
          budMesh.setMatrixAt(inst, localMatrix);

          const shade = base
            .clone()
            .offsetHSL(0, 0.02, -0.025 + (1 - outer) * 0.045 + 0.012 * signedNoise(j, layer));
          budMesh.setColorAt(inst, shade);
          inst++;
        }
      }
    });
  }

  // Optional wrapping paper / film cradling the flower dome and cinched at waist.
  const wrapWaistR = Math.max(waistRadius + 0.04, 0.13);
  if (input.packaging) {
    const isFilm = input.packaging.kind === 'FILM';
    const wrapMat = registerMat(
      new THREE.MeshStandardMaterial({
        color: tokens.wrap,
        roughness: isFilm ? 0.34 : 0.88,
        metalness: isFilm ? 0.05 : 0.0,
        transparent: isFilm,
        opacity: isFilm ? 0.72 : 1.0,
        side: THREE.DoubleSide,
      }),
    );

    const sheetCount = 8;
    const baseTopR = Math.max(domeRadius + 0.22, 0.42);
    for (let i = 0; i < sheetCount; i++) {
      const a = (i / sheetCount) * Math.PI * 2 + 0.2;
      const layerOffset = (i % 2) * 0.026;
      // Slightly higher collar in the back so front flowers peek naturally over the rim.
      const backLift = Math.cos(a) < 0 ? 0.16 : 0.02;
      const sheetGeo = registerGeo(
        buildWrapSheetGeometry(
          THREE,
          a,
          1.05,
          wrapWaistR + layerOffset,
          baseTopR + layerOffset * 1.3,
          1.92 + backLift + (i % 2) * 0.06,
          wrapWaistR * 1.45 + layerOffset,
        ),
      );
      scene.add(new THREE.Mesh(sheetGeo, wrapMat));
    }
  }

  // Optional 3D satin ribbon collar, knot, bow loops, and flowing tails.
  if (input.ribbon) {
    const ribbonColor = String(input.ribbon.color || '').toLowerCase().includes('бел')
      ? tokens.ribbonWhite
      : tokens.ribbonPink;
    const satinMat = registerMat(
      new THREE.MeshStandardMaterial({
        color: ribbonColor,
        roughness: 0.32,
        metalness: 0.06,
        side: THREE.DoubleSide,
      }),
    );

    const tieRadius = input.packaging ? wrapWaistR + 0.032 : waistRadius + 0.018;

    const bandGeo = registerGeo(
      new THREE.CylinderGeometry(tieRadius + 0.004, tieRadius, 0.085, 22, 1, true),
    );
    const bandMesh = new THREE.Mesh(bandGeo, satinMat);
    bandMesh.position.set(0, WAIST_Y, 0);
    scene.add(bandMesh);

    const knotGeo = registerGeo(new THREE.SphereGeometry(0.048, 10, 8));
    const knotMesh = new THREE.Mesh(knotGeo, satinMat);
    knotMesh.position.set(0, WAIST_Y, tieRadius + 0.016);
    knotMesh.scale.set(1.18, 0.9, 0.86);
    scene.add(knotMesh);

    for (const side of [-1, 1]) {
      const loopCurve = new THREE.CatmullRomCurve3([
        new THREE.Vector3(side * 0.02, WAIST_Y + 0.008, tieRadius + 0.02),
        new THREE.Vector3(side * 0.14, WAIST_Y + 0.14, tieRadius + 0.105),
        new THREE.Vector3(side * 0.28, WAIST_Y + 0.08, tieRadius + 0.115),
        new THREE.Vector3(side * 0.26, WAIST_Y - 0.04, tieRadius + 0.075),
        new THREE.Vector3(side * 0.12, WAIST_Y - 0.045, tieRadius + 0.045),
        new THREE.Vector3(side * 0.02, WAIST_Y - 0.01, tieRadius + 0.015),
      ]);
      const loopGeo = registerGeo(buildRibbonStripGeometry(THREE, loopCurve, 0.052, 16));
      scene.add(new THREE.Mesh(loopGeo, satinMat));

      const tailCurve = new THREE.CatmullRomCurve3([
        new THREE.Vector3(side * 0.025, WAIST_Y - 0.015, tieRadius + 0.024),
        new THREE.Vector3(side * 0.08, WAIST_Y - 0.14, tieRadius + 0.08),
        new THREE.Vector3(side * 0.13, WAIST_Y - 0.26, tieRadius + 0.068),
        new THREE.Vector3(side * 0.16, WAIST_Y - 0.37, tieRadius + 0.035),
      ]);
      const tailGeo = registerGeo(buildRibbonStripGeometry(THREE, tailCurve, 0.042, 10));
      scene.add(new THREE.Mesh(tailGeo, satinMat));
    }
  }

  const cameraDistance = plans.length <= 3 ? 3.55 : 3.7 + domeRadius * 1.15;
  return {cameraDistance, targetY: 1.4};
}
