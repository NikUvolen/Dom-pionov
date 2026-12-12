declare module '*/api.mjs' { export function request(path:string, options?:RequestInit):Promise<any>; }
declare module '*/checkout.mjs' { export function validateBouquet(flowers:unknown[]):boolean; export function validateBudget(value:string):boolean; }

declare module '*/preview.mjs' {export function createPreview(create:(onDispose:(fn:()=>void)=>void)=>Promise<void>):Promise<{mode:string;dispose:()=>void}>;export function trackInstances(onDispose:(fn:()=>void)=>void):<T extends {dispose:()=>void}>(instance:T)=>T;export class PreviewLifecycle {run(create:()=>Promise<{mode:string;dispose:()=>void}>):Promise<{mode:string;dispose:()=>void}|null>;stop():void;}}

declare module '*/cart-storage.mjs' {export function safeStorage(host:Window|undefined):Storage|null;export function serializeBouquet(item:unknown):unknown;export function loadCart(storage:Storage):unknown[];export function saveCart(storage:Storage,items:unknown[]):void;}
declare module '*/favorites-storage.mjs' {export function normalizeFavoriteIds(values:unknown):number[];export function loadGuestFavorites(storage:Storage|null):number[];export function saveGuestFavorites(storage:Storage|null,ids:number[]):void;export function clearGuestFavorites(storage:Storage|null):void;}
declare module '*/recommendation.mjs' {export function recommendationBouquet(item:unknown,packaging?:number):unknown;export function recommendationDifferences(item:unknown):string[];}





declare module '*/russian-date.mjs' { export function russianDateToIso(value: string): string; }
