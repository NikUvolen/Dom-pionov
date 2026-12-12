export interface VisualProfile { id:string; latinName:string; primaryColor:string; secondaryColors:string[]; flowerForm:string; petalShape:string; petalDensity:number; centerType:string; centerColor:string; diameterCm:number; bloomStage:string; colorPattern:string; category:string; preliminary:boolean; visualAsset:string|null; visualAssetBud?:string|null; renderMode?:'ASSET'|'PARAMETRIC'; visualVariants:{id:string;seed:number}[]; shape:Record<string,number> }
export interface StageAvailability { stock:number; preorder:number; status:'IN_STOCK'|'PREORDER'|'UNAVAILABLE' }
export interface Variety {
  originalName?:string|null;
  nameRu?:string|null;
  visualProfileId?:string|null;
  visualProfile?:VisualProfile|null;
  id:number;
  name:string;
  color:string;
  price:string;
  description:string;
  photo_url:string|null;
  active:boolean;
  available:number;
  availability:{BUD:number;OPEN:number};
  stage_availability?:{BUD:StageAvailability;OPEN:StageAvailability};
  shade?:string|null;
  flower_form?:string|null;
  fragrance_intensity?:string|null;
  fragrance_description?:string|null;
  bud_diameter_min_cm?:string|number|null;
  bud_diameter_max_cm?:string|number|null;
  bloom_diameter_min_cm?:string|number|null;
  bloom_diameter_max_cm?:string|number|null;
  stem_length_min_cm?:string|number|null;
  stem_length_max_cm?:string|number|null;
}
export interface Flower { variety_id:number; stage:'BUD'|'OPEN'; quantity:number }
export interface Bouquet { kind:'STEMS'|'READY'|'CUSTOM'; source:'CATALOG'|'QUIZ'|'CONSTRUCTOR'|'MANUAL'; flowers:Flower[]; template_id?:number; packaging_id?:number; ribbon_id?:number; recommendation_id?:number }
export interface Material { id:number; name:string; kind:string; color:string; unit:string; sale_price:string; per_bouquet?:number; available:string; kind_code?:string|null; color_ref?:{id:number; name:string; hex_code:string}|null }
export interface User { id:number; phone:string; name:string; role:'BUYER'|'SELLER'; telegram_linked:boolean; telegram_url?:string|null }
export interface Order { id:number; number:string; status:string; resource_status:string; total:string; goods_total:string; prepayment_required:string; paid_total:string; balance_due:string; desired_date:string; created_at:string; items:Bouquet[] }
export interface Checkout { items:Bouquet[]; fulfillment:'PICKUP'|'TAXI'; desired_date:string; recipient_name?:string; recipient_phone?:string; address?:string; comment?:string; recommendation_id?:number }
export interface Quote { quote_token:string; flower_total:string; discount_percent:string; discount_amount:string; decoration_total:string; goods_total:string; taxi_total:string; total:string; prepayment_required:string; items:Bouquet[] }
