export interface Variety { id:number; name:string; color:string; price:string; description:string; photo_url:string|null; active:boolean; available:number; availability:{BUD:number;OPEN:number} }
export interface Flower { variety_id:number; stage:'BUD'|'OPEN'; quantity:number }
export interface Bouquet { kind:'STEMS'|'READY'|'CUSTOM'; source:'CATALOG'|'QUIZ'|'CONSTRUCTOR'|'MANUAL'; flowers:Flower[]; template_id?:number; packaging_id?:number; ribbon_id?:number; recommendation_id?:number }
export interface Material { id:number; name:string; kind:string; color:string; unit:string; sale_price:string; available:string }
export interface User { id:number; phone:string; name:string; role:'BUYER'|'SELLER'; phone_verified:boolean }
export interface Order { id:number; number:string; status:string; resource_status:string; total:string; goods_total:string; prepayment_required:string; paid_total:string; balance_due:string; desired_date:string; created_at:string; items:Bouquet[] }
export interface Checkout { items:Bouquet[]; fulfillment:'PICKUP'|'TAXI'; desired_date:string; recipient_name?:string; recipient_phone?:string; address?:string; comment?:string; recommendation_id?:number }
export interface Quote { quote_token:string; flower_total:string; discount_percent:string; discount_amount:string; decoration_total:string; goods_total:string; taxi_total:string; total:string; prepayment_required:string; items:Bouquet[] }
