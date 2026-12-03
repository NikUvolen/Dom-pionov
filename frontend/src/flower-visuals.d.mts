export function renderFlowerSvg(profile?: any, options?: {stage?: 'BUD'|'OPEN'; seed?:number}): string;
export function flowerSvgDataUri(profile?: any, options?: {stage?: 'BUD'|'OPEN'; seed?:number}): string;
export function flowerInstanceVariation(profileId: string | null | undefined, stage: string, occurrence: number): {seed:number;variant:number;rotation:number;scale:number;opening:number};
export function flowerDiameterScale(profile?: any): number;
export function flowerVisualSource(profile?: any, options?: {stage?: 'BUD'|'OPEN'; seed?:number}): string;
