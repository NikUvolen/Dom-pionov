export class CheckoutSession {
  constructor(){this.fingerprint='';this.key=crypto.randomUUID();this.quote=null;this.version=0;}
  payload(items,fulfillment,desired_date){return {items:structuredClone(items),fulfillment,desired_date};}
  update(payload){const fingerprint=JSON.stringify(payload);if(fingerprint!==this.fingerprint){this.fingerprint=fingerprint;this.key=crypto.randomUUID();this.quote=null;this.version++;}}
  acceptQuote(quote,version=this.version){if(version===this.version)this.quote=quote;}
  orderPayload(payload){if(!this.quote?.quote_token)throw Error("Повторно проверьте стоимость");return {...payload,quote_token:this.quote.quote_token};}
  conflict(){this.quote=null;this.key=crypto.randomUUID();}
  get canSubmit(){return this.quote!==null;}
}
export function validateBouquet(flowers){return flowers.length>0&&flowers.every(f=>Number.isInteger(f.quantity)&&f.quantity>0&&Number.isInteger(f.variety_id)&&f.variety_id>0&&['BUD','OPEN'].includes(f.stage));}
export function validateBudget(value){return Number.isFinite(Number(value))&&Number(value)>0;}
