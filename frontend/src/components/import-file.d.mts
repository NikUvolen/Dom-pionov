export type ImportRow={source_id:string;variety:string;quantity:number;sold_on:string|null;amount:string|null};
export function parseImportFile(text:string,format:'json'|'csv'):ImportRow[];
