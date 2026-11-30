declare module '*/api.mjs' { export function request(path:string, options?:RequestInit):Promise<any>; }
declare module '*/checkout.mjs' { export class CheckoutSession {key:string;version:number;quote:any;canSubmit:boolean;update(payload:unknown):void;acceptQuote(quote:unknown,version?:number):void;orderPayload(payload:unknown):unknown;conflict():void;payload(items:unknown[],fulfillment:string,date:string):unknown;} export function validateBouquet(flowers:unknown[]):boolean; export function validateBudget(value:string):boolean; }

declare module '*/preview.mjs' {export function createPreview(create:(onDispose:(fn:()=>void)=>void)=>Promise<void>):Promise<{mode:string;dispose:()=>void}>;export function trackInstances(onDispose:(fn:()=>void)=>void):<T extends {dispose:()=>void}>(instance:T)=>T;export class PreviewLifecycle {run(create:()=>Promise<{mode:string;dispose:()=>void}>):Promise<{mode:string;dispose:()=>void}|null>;stop():void;}}

declare module '*/cart-storage.mjs' {export function safeStorage(host:Window|undefined):Storage|null;export function serializeBouquet(item:unknown):unknown;export function loadCart(storage:Storage):unknown[];export function saveCart(storage:Storage,items:unknown[]):void;}
declare module '*/recommendation.mjs' {export function recommendationBouquet(item:unknown,packaging?:number):unknown;}

declare module '*/admin-route.mjs' {export function initialAdminTab(section:string):string;}

declare module '*/editing.mjs' {export function customizeItem(item:any):any;export function editPayload(kind:string,row:Record<string,any>):Record<string,any>;export function recoveryPayload(mode:string,data:Record<string,string>):Record<string,string>;}
