export function validateBouquet(flowers){return flowers.length>0&&flowers.every(f=>Number.isInteger(f.quantity)&&f.quantity>0&&Number.isInteger(f.variety_id)&&f.variety_id>0&&['BUD','OPEN'].includes(f.stage));}
export function validateBudget(value){return Number.isFinite(Number(value))&&Number(value)>0;}
