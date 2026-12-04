import type * as ThreeNS from 'three';
import type {Variety} from './types';

type THREE = typeof ThreeNS;

export interface PeonyTokens {
  light: string;
  white: string;
  pink: string;
  red: string;
  coral: string;
}

export interface PeonyGeometrySet {
  rounded: ThreeNS.BufferGeometry;
  broad: ThreeNS.BufferGeometry;
  ruffled: ThreeNS.BufferGeometry;
  wavy: ThreeNS.BufferGeometry;
  innerPuff: ThreeNS.BufferGeometry;
  bud: ThreeNS.BufferGeometry;
  staminode: ThreeNS.BufferGeometry;
  stamenCluster: ThreeNS.BufferGeometry;
  core: ThreeNS.BufferGeometry;
}

export declare function resolveFallbackColor(variety: Variety | undefined, tokens: PeonyTokens): string;

export declare function buildPeonyGeometrySet(
  THREE: THREE,
  registerGeo: <T extends {dispose: () => void}>(g: T) => T,
): PeonyGeometrySet;

export declare class PeonyMaterialLibrary {
  readonly vertexColoredMat: ThreeNS.MeshStandardMaterial;
  readonly coreMat: ThreeNS.MeshStandardMaterial;
  constructor(
    THREE: THREE,
    registerMat: <T extends {dispose: () => void}>(m: T) => T,
    track: <T extends {dispose: () => void}>(instance: T) => T,
  );
  getPetalMaterial(
    pattern: 'NEUTRAL' | 'BLUSH' | 'PALE_EDGE' | 'BASE_FLARES' | 'FLECKS',
    primaryHex?: string,
    secondaryHex?: string,
  ): ThreeNS.MeshStandardMaterial;
}

export declare class PeonyPetalBatcher {
  add(
    geometry: ThreeNS.BufferGeometry,
    material: ThreeNS.MeshStandardMaterial,
    matrix: ThreeNS.Matrix4,
    color: ThreeNS.Color,
  ): void;
  flush(
    THREE: THREE,
    scene: ThreeNS.Scene,
    track: <T extends {dispose: () => void}>(instance: T) => T,
  ): number;
}

export declare function populatePeonyHead(
  THREE: THREE,
  headPos: ThreeNS.Vector3,
  headDir: ThreeNS.Vector3,
  seed: number,
  stage: 'BUD' | 'OPEN',
  variety: Variety | undefined,
  occurrence: number,
  tokens: PeonyTokens,
  geos: PeonyGeometrySet,
  mats: PeonyMaterialLibrary,
  batcher: PeonyPetalBatcher,
): {headScale: number};
